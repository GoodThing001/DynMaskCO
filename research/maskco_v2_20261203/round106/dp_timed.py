"""Compare original and incremental graph evaluation in the same real suffix budgets."""

import argparse
from collections import defaultdict
from pathlib import Path
from statistics import fmean
import sys
from time import perf_counter
from unittest.mock import patch

HERE=Path(__file__).resolve().parent
V2=HERE.parent
sys.path[:0]=[str(V2/p) for p in ('round105','round99')]
import match_continue as match
from boundary_dp import dp_edges
from match_continue import EPS, core, directed_edges, np, pack, registered_states

BUDGETS=(.15,.8)


def accelerated(*args):
    return dp_edges(*args)[:2]


def run(output,cpu):
    core.psutil.Process().cpu_affinity([cpu])
    output.mkdir(parents=True,exist_ok=False)
    started=perf_counter()
    records=[]
    for index,donor in enumerate(registered_states()):
        source,case,seed,N=(donor[k] for k in ('source','case','seed','size'))
        task,_,_=donor['panel'].task(case,N)
        parent={**donor['state'],'global_elapsed_s':0.}
        if index==0:
            t=perf_counter()
            with core.operation_scope(task):
                args=pack(task,parent['routes'])
                directed_edges(*args)
                dp_edges(*args)
                next(match.proposals(task,parent['routes'],'tail_economic'),None)
            warm_s=perf_counter()-t
        results={}
        audits=0
        for span in BUDGETS:
            choices=np.random.default_rng([72463,index,round(100*span)]).permutation(['full','reuse']).tolist()
            arms={}
            with patch.object(match,'BUDGET',span):
                for mode in choices:
                    with patch.object(match,'directed_edges',directed_edges if mode=='full' else accelerated):
                        outcome=match.run_arm(task,parent,'matching_pair',index)
                    audits+=match.audit(task,parent,outcome)
                    arms[mode]=outcome
            results[str(span)]=arms
        row=dict(source=source,case=case,seed=seed,N=N,results=results,audits=audits)
        core.write(output/f'{source}_{case}_{seed}.json',row)
        records.append(row)
    stats={}
    for N in (200,500):
        group=[r for r in records if r['N']==N]
        stats[N]={}
        for span in BUDGETS:
            cases=defaultdict(list)
            for r in group:
                a=r['results'][str(span)]
                cases[r['case']].append(a['reuse']['gain_U']-a['full']['gain_U'])
            means={c:fmean(v) for c,v in cases.items()}
            stats[N][str(span)]=dict(gain_U=fmean(means.values()),by_mother=means,
                graph_ms={m:1e3*fmean(r['results'][str(span)][m]['graph_s'] for r in group) for m in ('full','reuse')},
                extra_tail_calls=fmean(r['results'][str(span)]['reuse']['tail_calls']-r['results'][str(span)]['full']['tail_calls'] for r in group),
                wins=sum(x>EPS for x in means.values()),losses=sum(x< -EPS for x in means.values()))
    result=dict(status='COMPLETE',endpoints=len(records)*len(BUDGETS)*2,audits=sum(r['audits'] for r in records),
                parents=len(records),stats=stats,wall_s=perf_counter()-started,warm_s=warm_s,cpu=cpu)
    core.write(output/'summary.json',result)
    print(result,flush=True)


if __name__=='__main__':
    p=argparse.ArgumentParser(description=__doc__)
    p.add_argument('--output',type=Path,required=True)
    p.add_argument('--cpu',type=int,default=1)
    a=p.parse_args()
    run(a.output,a.cpu)
