"""Replay complete charged search suffixes with matched exact Split and rankers."""

import argparse
from concurrent.futures import ThreadPoolExecutor
import ctypes
import os
from pathlib import Path
from statistics import fmean
import subprocess
import sys
from time import perf_counter
from unittest.mock import patch

for name in ('OPENBLAS_NUM_THREADS','OMP_NUM_THREADS','MKL_NUM_THREADS'):
    os.environ[name] = '1'

HERE=Path(__file__).resolve().parent
V2=HERE.parent
sys.path.insert(0,str(V2/'round47'))
from sized_split import F64,I32,I64,evaluate
sys.path.insert(0,str(V2/'round17'))
import common_size as core

ARMS={'old_bound':'local_bound','fast_bound':'local_bound','fast_neural':'old_neural','fast_distance':'distance_random'}


def new_exact():
    dll=ctypes.CDLL(str(V2/'round47/size01/sized_split.dll'))
    fn=dll.split_order_sized
    fn.argtypes=[F64,F64,F64,I32,ctypes.c_int,ctypes.c_int,ctypes.c_int,I32,I64]
    fn.restype=ctypes.c_double
    cache={}

    def exact(task,order):
        if task not in cache:
            jit=core.JitOptions(task)
            cache[task]=(jit.nodes,jit.distances,jit.params)
        result=evaluate(fn,cache[task],tuple(order),1)
        values=task.evaluate(result['routes'],audit=True)
        error=abs(values['net_benefit_U']-result['U'])
        if error>1e-6 or not values['independently_audited']:
            raise ValueError('New exact candidate differs from its original strict audit')
        return dict(strict_U=values['net_benefit_U'],routes=result['routes'],audit_error_U=error)
    return exact


def block(job,output,smoke):
    core.psutil.Process().cpu_affinity([job[2]])
    panel=core.ExposedP10()
    parent=core.common_parent(panel,job)
    model=core.Ensemble(core.MODELS)
    task,_,_=panel.task(job[0],job[1]);jit=core.JitOptions(task)
    core.local_split_value(jit.nodes,jit.distances,jit.params,core.np.asarray([1,2],dtype=core.np.int32))
    del task,jit
    core.staged.SEED=core.SEED
    order=core.np.random.default_rng(72375+core.schedule().index(job)).permutation(list(ARMS)).tolist()
    output.mkdir(parents=True,exist_ok=False)
    core.write(output/'plan.json',dict(job=job,order=order,common=parent,smoke=smoke))
    native=core.staged.exact
    for arm in order:
        with patch.object(core.staged,'exact',native if arm=='old_bound' else new_exact()):
            row=core.branch(panel,job,parent,ARMS[arm],model,2.0 if smoke else None)
        row['arm']=arm
        check,_,_=panel.task(job[0],job[1]);accepted=0
        for event in row['refinement']['history']:
            value=check.evaluate(event['routes'],audit=True)['net_benefit_U']
            if abs(value-event['U'])>1e-6 or event['global_elapsed_s']>row['charged_limit_s']:
                raise ValueError('Independent accepted-history audit failed')
            accepted+=1
        row['source_accepted_audits']=accepted
        core.write(output/f'{arm}.json',row)
        print(job[0],job[1],arm,row['gain_over_handoff_U'],row['refinement']['calls']['candidate_calls'],flush=True)
    core.write(output/'complete.json',dict(status='COMPLETE',count=len(order)))


def orchestrate(output):
    jobs=core.schedule();resources=core.resources(output)
    output.mkdir(parents=True,exist_ok=False)
    core.write(output/'plan.json',dict(jobs=jobs,arms=list(ARMS),resources=resources,pid=os.getpid(),charged_limit_s=60))
    start=perf_counter()

    def lane(cpu):
        for case,size,selected in jobs:
            if selected!=cpu:continue
            key=core.key(case,size)
            with (output/f'{key}.log').open('x',encoding='utf-8') as stream:
                subprocess.run([sys.executable,'-B','-X','utf8',str(Path(__file__).resolve()),'--block',case,str(size),
                               '--output',str(output/key)],stdout=stream,stderr=subprocess.STDOUT,check=True)
    with ThreadPoolExecutor(max_workers=2) as lanes:
        list(lanes.map(lane,sorted({job[2] for job in jobs})))
    rows=[]
    for case,size,cpu in jobs:
        for arm in ARMS:
            row=core.read(output/core.key(case,size)/f'{arm}.json')
            if (row['case'],row['N'],row['logical_cpus'],row['arm'],row['charged_limit_s'])!=(case,size,[cpu],arm,60.0):
                raise ValueError('Scale endpoint or clock mismatch')
            rows.append(dict(case=case,N=size,arm=arm,U=row['U'],gain_U=row['gain_over_handoff_U'],
                             candidate_calls=row['refinement']['calls']['candidate_calls'],
                             exact_audit_s=row['refinement']['timing']['exact_and_audit_s'],
                             accepted_audits=row['source_accepted_audits']))
    metrics={n:{a:{k:fmean(r[k] for r in rows if r['N']==n and r['arm']==a) for k in ('U','gain_U','candidate_calls','exact_audit_s')}
                       for a in ARMS} for n in (200,500)}
    core.write(output/'summary.json',dict(status='PASS',endpoints=len(rows),wall_s=perf_counter()-start,
                                         source_audits=sum(1+r['accepted_audits'] for r in rows),metrics=metrics,rows=rows))
    print(metrics,flush=True)


if __name__=='__main__':
    parser=argparse.ArgumentParser(description=__doc__)
    parser.add_argument('--output',required=True,type=Path)
    group=parser.add_mutually_exclusive_group();group.add_argument('--smoke',action='store_true');group.add_argument('--block',nargs=2)
    args=parser.parse_args()
    if args.smoke:
        block(next(job for job in core.schedule() if job[1:]==(500,7)),args.output.resolve(),True)
    elif args.block:
        case,size=args.block;block(next(job for job in core.schedule() if job[:2]==(case,int(size))),args.output.resolve(),False)
    else:
        orchestrate(args.output.resolve())
