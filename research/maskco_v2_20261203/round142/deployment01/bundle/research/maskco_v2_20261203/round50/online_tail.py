"""Evaluate directed tail exchanges in the matched 500-customer time budget."""

import argparse
from concurrent.futures import ThreadPoolExecutor
from pathlib import Path
from statistics import fmean
import subprocess
import sys
from time import perf_counter
from unittest.mock import patch

HERE=Path(__file__).resolve().parent
V2=HERE.parent
sys.path[:0]=[str(V2/'round48'),str(V2/'round49')]
from scale_search import core,new_exact
from tail_probe import EPS,local_scores,np

ARMS=('full_distance','full_bound','tail_distance','tail_economic')


def proposals(task,routes,method):
    options=core.JitOptions(task)
    offsets=np.asarray([0,*np.cumsum([len(r) for r in routes])],dtype=np.int32)
    order=np.asarray([x for r in routes for x in r],dtype=np.int32)
    moves=np.asarray([(i,j,k,l) for i,r in enumerate(routes) for j,s in enumerate(routes) if i<j
                      for k in range(1,len(r)) for l in range(1,len(s))],dtype=np.int32)
    if len(moves)==0:
        return
    values=np.asarray([task.route(r).net_benefit for r in routes])
    distance,economic=local_scores(options.nodes,options.distances,options.params,order,moves,offsets,values)
    for action in np.argsort(-(distance if method=='tail_distance' else economic),kind='stable'):
        i,j,k,l=map(int,moves[action]);new=list(routes)
        new[i]=routes[i][:k]+routes[j][l:];new[j]=routes[j][:l]+routes[i][k:]
        yield tuple(x for route in new for x in route)


def tail(task,selected,method,exact,started,deadline):
    history=[];calls=0;late=0
    while perf_counter()<deadline:
        order_source=proposals(task,tuple(map(tuple,selected['routes'])),method)
        while perf_counter()<deadline:
            best=None
            for _ in range(16):
                order=next(order_source,None)
                if order is None or perf_counter()>=deadline:
                    break
                row=exact(task,order);calls+=1
                moment=perf_counter()
                if moment>deadline:
                    late+=1
                    break
                if row['strict_U']>selected['U']+EPS and (best is None or row['strict_U']>best['U']+EPS):
                    best=dict(U=row['strict_U'],routes=row['routes'],global_elapsed_s=moment-started,origin=method)
            if best is not None:
                selected=best;history.append(best)
                break
            if order is None:
                return selected,history,calls,late
    return selected,history,calls,late


def block(job,output,smoke):
    case,size,cpu=job;core.psutil.Process().cpu_affinity([cpu]);panel=core.ExposedP10()
    parent=core.common_parent(panel,job);template,_,_=panel.task(case,size);warm=core.JitOptions(template)
    core.local_split_value(warm.nodes,warm.distances,warm.params,np.asarray([1,2],dtype=np.int32))
    local_scores(warm.nodes,warm.distances,warm.params,np.asarray([1,2,3,4],dtype=np.int32),
        np.asarray([[0,1,1,1]],dtype=np.int32),np.asarray([0,2,4],dtype=np.int32),np.zeros(2))
    order=np.random.default_rng(72377+core.schedule().index(job)).permutation(ARMS).tolist()
    output.mkdir(parents=True,exist_ok=False)
    core.write(output/'plan.json',dict(job=job,order=order,smoke=smoke,common=parent))
    core.staged.SEED=core.SEED
    charged=parent['charged_prefix_s'];common=parent['handoff']
    for arm in order:
        task,_,_=panel.task(case,size)
        generator=core.SparseNeighborhood(task,core.SEED);exact=new_exact()
        provider=core.ORIGINAL_CANDIDATES if arm=='full_distance' else core.PartitionCandidates
        policy='distance_random' if arm=='full_distance' else 'hybrid'
        total=charged+2.0 if smoke else 60.
        cut=total-1.1 if smoke else 56.
        with core.operation_scope(task), patch.object(core.state_search,'neighborhood',generator), \
             patch.object(core.staged,'StateCandidates',provider),patch.object(core.staged,'exact',exact):
            began=perf_counter()-charged
            stop=began+(cut if arm.startswith('tail') else total)
            sub=core.staged.refine(task,tuple(map(tuple,common['routes'])),common['U'],None,policy,began,stop)
            selected=sub['history'][-1] if sub['history'] else common
            tail_hist=[];calls=0;late=0
            if arm.startswith('tail'):
                selected,tail_hist,calls,late=tail(task,selected,arm,exact,began,began+total)
            wall=perf_counter()-began
        fresh,_,_=panel.task(case,size)
        for item in [*sub['history'],*tail_hist,selected]:
            U=fresh.evaluate(item['routes'],audit=True)['net_benefit_U']
            if abs(U-item['U'])>EPS or not 0<=item['global_elapsed_s']<=total:
                raise ValueError('Independent audited state missed the original charged clock')
        row=dict(case=case,N=size,arm=arm,U=selected['U'],selected_s=selected['global_elapsed_s'],
                 gain_U=selected['U']-common['U'],charged_wall_s=wall,routes=selected['routes'],suffix=sub,
                 tail_history=tail_hist,tail_calls=calls,late_tail_calls=late)
        core.write(output/f'{arm}.json',row)
        print(case,arm,row['gain_U'],calls,flush=True)
    core.write(output/'complete.json',dict(status='COMPLETE',endpoints=4))


def orchestrate(output):
    jobs=[job for job in core.schedule() if job[1]==500];resource=core.resources(output)
    output.mkdir(parents=True,exist_ok=False)
    core.write(output/'plan.json',dict(jobs=jobs,resource=resource,arms=ARMS,seconds=60))
    started=perf_counter()

    def lane(cpu):
        for case,size,selected in jobs:
            if selected!=cpu:continue
            with (output/f'{case}.log').open('x',encoding='utf-8') as stream:
                subprocess.run([sys.executable,'-B','-X','utf8',__file__,'--block',case,'--output',str(output/case)],
                               stdout=stream,stderr=subprocess.STDOUT,check=True)
    with ThreadPoolExecutor(max_workers=2) as lanes:
        list(lanes.map(lane,sorted({job[2] for job in jobs})))
    records={case:{arm:core.read(output/case/f'{arm}.json') for arm in ARMS} for case,_,_ in jobs}
    gaps={a:{case:rows[a]['U']-rows['full_bound']['U'] for case,rows in records.items()} for a in ARMS}
    audits=sum(1+len(r['suffix']['history'])+len(r['tail_history']) for rows in records.values() for r in rows.values())
    report=dict(status='PASS',endpoints=12,source_audits=audits,wall_s=perf_counter()-started,
                vs_full_bound_by_case=gaps,vs_full_bound_avg={a:fmean(v.values()) for a,v in gaps.items()},
                tail_calls={case:{a:r[a]['tail_calls'] for a in ARMS if a.startswith('tail')} for case,r in records.items()})
    core.write(output/'summary.json',report);print(report,flush=True)


if __name__=='__main__':
    parser=argparse.ArgumentParser(description=__doc__)
    parser.add_argument('--output',required=True,type=Path)
    group=parser.add_mutually_exclusive_group();group.add_argument('--block');group.add_argument('--smoke',action='store_true')
    args=parser.parse_args()
    if args.smoke:
        block(next(job for job in core.schedule() if job[1:]==(500,7)),args.output.resolve(),True)
    elif args.block:
        block(next(job for job in core.schedule() if job[:2]==(args.block,500)),args.output.resolve(),False)
    else:
        orchestrate(args.output.resolve())
