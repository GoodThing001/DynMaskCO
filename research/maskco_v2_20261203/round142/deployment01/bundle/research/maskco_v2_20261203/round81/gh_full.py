"""Rerun pair- and cycle-tail search under the actual 60-second GH500 budget."""

import argparse
from concurrent.futures import ThreadPoolExecutor
import os
from pathlib import Path
from statistics import fmean
import subprocess
import sys
from time import perf_counter
from unittest.mock import patch

HERE=Path(__file__).resolve().parent
V2=HERE.parent
sys.path[:0]=[str(V2/folder) for folder in ('round68','round79')]
from actual_cycles import call_tail, core, cycles, load_pinned_alns, np, proposals, run_arm
import actual_online
from gh_sizes import create, enrollment

ARMS=('alns60','pair','cycle')
SEED=72319


class GHPanel:
    def __init__(self, registration):
        self.registration=registration

    def task(self, case, size):
        task=create(case,size)
        source=core.read(self.registration/f'{task.ins["name"]}.json')
        if source['status']!='ADMITTED' or source['identity']!=task.identity():
            raise ValueError('GH task is outside the admitted original sizes')
        initial=tuple(map(tuple,source['initial']))
        independent=task.evaluate(initial,audit=True)
        if not independent['independently_audited'] or abs(independent['net_benefit_U']-source['initial_audit']['net_benefit_U'])>1e-6:
            raise ValueError('Strict registered initializer differs')
        return task,initial,independent


def block(panel,case,cpu,output,smoke,warm):
    task,initial,audit=panel.task(case,500)
    seconds,first,cut,cycle_span=(4.,2.,2.75,.5) if smoke else (60.,45.,56.,2.)
    order=np.random.default_rng([72413,enrollment().index(case)]).permutation(ARMS).tolist()
    output.mkdir(parents=True,exist_ok=False)
    core.write(output/'plan.json',dict(case=case,cpu=cpu,seed=SEED,order=order,
                                      seconds=seconds,cut=cut,cycle_span=cycle_span,warm_s=warm))
    for mode in order:
        extra={}

        def tail(task,parent,method,exact,start,end):
            handoff,history,calls,late=call_tail(task,parent,exact,start,end-cycle_span if mode=='cycle' else end,proposals)
            extra.update(pair_gain_U=handoff['U']-parent['U'],pair_calls=calls,pair_late=late)
            if mode=='pair':
                return handoff,history,calls,late
            best,second,num,later=call_tail(task,handoff,exact,start,end,cycles)
            extra.update(cycle_gain_U=best['U']-handoff['U'],cycle_calls=num,cycle_late=later)
            return best,history+second,calls+num,late+later

        with patch.object(actual_online,'tail',tail):
            result=run_arm(panel,(case,500,cpu),'alns60' if mode=='alns60' else 'alns45_bound_tail',
                           initial,audit['net_benefit_U'],seconds,first,cut)
        result.update(mode=mode,tail_telemetry=extra)
        core.write(output/f'{mode}.json',result)
        print(case,mode,result['U'],extra,flush=True)
    core.write(output/'complete.json',dict(status='COMPLETE',endpoints=len(ARMS)))


def lane(args,jobs):
    core.psutil.Process().cpu_affinity([args.lane])
    core.SEED=core.staged.SEED=SEED
    panel=GHPanel(args.registration)
    started=perf_counter()
    load_pinned_alns()
    task,initial,_=panel.task(jobs[0],500)
    with core.operation_scope(task):
        option=core.JitOptions(task)
        option(task,((2,),),1)
        core.local_split_value(option.nodes,option.distances,option.params,np.asarray([1,2],dtype=np.int32))
        for generator in (proposals,cycles):
            next(generator(task,initial,'tail_economic'),None)
    warm=perf_counter()-started
    for index,case in enumerate(jobs):
        block(panel,case,args.lane,args.output/case,args.smoke,warm if index==0 else 0.)


def summarize(panel,output,jobs,smoke):
    rows=[]
    audits=0
    for case,cpu in jobs:
        folder=output/case
        if core.read(folder/'complete.json')!=dict(status='COMPLETE',endpoints=len(ARMS)):
            raise ValueError('GH matched block incomplete')
        result={m:core.read(folder/f'{m}.json') for m in ARMS}
        for m,r in result.items():
            if (r['case'],r['logical_cpus'],r['seed'],r['mode'],r['seconds'])!=(case,[cpu],SEED,m,4. if smoke else 60.):
                raise ValueError('GH block fell outside the matched wall-clock design')
            audits+=3+actual_online.audit_record(panel,r)['accepted_states']
        alns,pair,cycle=(result[m] for m in ARMS)
        rows.append(dict(case=case,U={m:r['U'] for m,r in result.items()},
            pair_over_alns_U=pair['U']-alns['U'],cycle_over_pair_U=cycle['U']-pair['U'],
            handoff_delta_U=cycle['handoff']['U']-pair['handoff']['U'],
            cycle_own_U=cycle['tail_telemetry']['cycle_gain_U'],
            last_selected_s=max(r['selected_s'] for r in result.values()),
            last_return_s=max(r['search_finished_s'] for r in result.values())))
    metrics=('pair_over_alns_U','cycle_over_pair_U','handoff_delta_U','cycle_own_U')
    means={k:fmean(r[k] for r in rows) for k in metrics}
    wins={k:sum(r[k]>1e-6 for r in rows) for k in metrics[:2]}
    report=dict(status='PASS',endpoints=len(rows)*len(ARMS),means=means,wins=wins,
                gate={k:len(rows)==5 and means[k]>1e-6 and wins[k]>=3 for k in wins},
                source_audits=audits,rows=rows)
    core.write(output/'summary.json',report)
    return report


def main(args):
    cases=enrollment()
    jobs=[(cases[0],3)] if args.smoke else [(case,(5,7)[i%2]) for i,case in enumerate(cases)]
    if args.lane is not None:
        lane(args,[c for c,cpu in jobs if cpu==args.lane])
        return
    if args.smoke:
        load=core.psutil.cpu_percent(.75,percpu=True)
        snapshot=dict(cpu=3,load=load[3],available_memory_bytes=core.psutil.virtual_memory().available)
        if load[3]>=85 or snapshot['available_memory_bytes']<700*2**20:
            raise RuntimeError('Current resources do not permit the GH functional block')
    else:
        snapshot=core.resources(args.output)
    args.output.mkdir(parents=True,exist_ok=False)
    started=perf_counter()
    core.write(args.output/'plan.json',dict(jobs=jobs,pid=os.getpid(),arms=ARMS,resources=snapshot,seed=SEED,smoke=args.smoke))

    def launch(cpu):
        command=[sys.executable,'-B','-X','utf8',__file__,'--lane',str(cpu),'--registration',str(args.registration),
                 '--output',str(args.output)]
        if args.smoke:
            command.append('--smoke')
        with (args.output/f'cpu{cpu}.log').open('x',encoding='utf-8') as log:
            code=subprocess.run(command,stdout=log,stderr=subprocess.STDOUT).returncode
        (args.output/f'cpu{cpu}.exit').write_text(f'{code}\n',encoding='utf-8')
        if code:
            raise RuntimeError(f'GH lane {cpu} exited {code}')

    with ThreadPoolExecutor(max_workers=2) as pool:
        list(pool.map(launch,sorted({cpu for _,cpu in jobs})))
    report=summarize(GHPanel(args.registration),args.output,jobs,args.smoke)
    core.write(args.output/'complete.json',dict(status='COMPLETE',endpoints=report['endpoints'],wall_s=perf_counter()-started))
    print(report['means'],report['gate'],flush=True)


if __name__=='__main__':
    parser=argparse.ArgumentParser(description=__doc__)
    parser.add_argument('--registration',type=Path,default=V2/'round79/admission01')
    parser.add_argument('--output',type=Path,required=True)
    parser.add_argument('--smoke',action='store_true')
    parser.add_argument('--lane',type=int)
    main(parser.parse_args())
