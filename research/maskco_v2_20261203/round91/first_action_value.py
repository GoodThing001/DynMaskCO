"""Measure continuation credit for different strict first cycle moves."""

import argparse
from collections import defaultdict
from itertools import islice
from pathlib import Path
from statistics import fmean
import sys
from time import perf_counter

HERE=Path(__file__).resolve().parent
V2=HERE.parent
sys.path.insert(0,str(V2/'round89'))
from switch_certificate import audit, base, call_tail, core, cycles, donor_archive, graph, new_exact, np

EPS=1e-6
HORIZON=.4


def candidate_pool(task,state,exact):
    t=perf_counter()
    _,source=graph(task,state['routes'])
    improvement={}
    for rank,(order,move) in enumerate(islice(source,16)):
        result=exact(task,order)
        U=result['strict_U']
        if U+EPS<state['U']+move['economic_gain']:
            raise ValueError('Local certificate exceeded the strict Split result')
        routes=tuple(map(tuple,result['routes']))
        if U>state['U']+EPS and routes not in improvement:
            improvement[routes]=dict(rank=rank,local_U=move['economic_gain'],first_U=U-state['U'],
                                     cut=move['cut'],state=base(dict(U=U,routes=routes)))
    eligible=list(improvement.values())
    immediate=max(eligible,key=lambda x:x['first_U']) if eligible else None
    retained=eligible[:3]
    if immediate is not None and immediate not in retained:
        retained.append(immediate)
    return immediate,retained,len(eligible),perf_counter()-t


def run(output,cpu):
    core.psutil.Process().cpu_affinity([cpu])
    output.mkdir(parents=True,exist_ok=False)
    started=perf_counter()
    cohort=[d for d in donor_archive() if any(o['round']!=87 for o in d['origins'])]
    if len(cohort)!=14:
        raise ValueError('Expected all fourteen actual switch parents')
    raw=[]
    for i,d in enumerate(cohort):
        panel,case,state=d['panel'],d['case'],d['base']
        task,_,_=panel.task(case,500)
        with core.operation_scope(task):
            if i==0:
                t=perf_counter()
                graph(task,state['routes'])
                warm_s=perf_counter()-t
            task.route.cache_clear()
            immediate,retained,n_positive,setup_s=candidate_pool(task,state,new_exact())
        verifier,_,_=panel.task(case,500)
        audits=audit(verifier,[state])
        order=np.random.default_rng([72435,i]).permutation(len(retained)).tolist()
        out={}
        for index in order:
            cand=retained[index]
            parent=cand['state']
            task.route.cache_clear()
            with core.operation_scope(task):
                exact=new_exact()
                start=perf_counter()
                terminal,history,calls,late=call_tail(task,parent,exact,start,start+HORIZON,cycles)
                duration=perf_counter()-start
            audits+=audit(verifier,[parent,*history,terminal],HORIZON)
            out[cand['rank']]=dict(**cand,total_U=terminal['U']-state['U'],
                followup_U=terminal['U']-parent['U'],wall_s=duration,history=history,calls=calls,late=late)
        greedy=out[immediate['rank']]['total_U'] if immediate else 0.
        oracle=max([0.,*(r['total_U'] for r in out.values())])
        row=dict(case=case,projection=d['source'],seed=d['seed'],n_positive=n_positive,retained=len(out),
                 margin_U=oracle-greedy,greedy_U=greedy,oracle_U=oracle,pool_s=setup_s,audits=audits)
        core.write(output/f'{case}_{d["seed"]}.json',dict(**row,parent=state,followups=out))
        raw.append(row)
    grouping=defaultdict(list)
    for row in raw:
        grouping[row['projection'],row['case']].append(row)
    by_source={}
    mothers=[]
    for source in ('XTW','GH'):
        group=[r for (s,_),r in grouping.items() if s==source]
        margins=[fmean(r['margin_U'] for r in cell) for cell in group]
        mothers.extend(margins)
        by_source[source]=dict(mothers=len(group),margin_U=fmean(margins),winning_mothers=sum(x>EPS for x in margins))
    margin=fmean(mothers)
    gate=margin>=1. and all(r['winning_mothers']>=2 for r in by_source.values())
    summary=dict(status='COMPLETE',gate=gate,mean_margin_U=margin,sources=by_source,parents=len(raw),
        branches=sum(r['retained'] for r in raw),multi_action_parents=sum(r['retained']>=2 for r in raw),
        audits=sum(r['audits'] for r in raw),warm_s=warm_s,wall_s=perf_counter()-started,cpu=cpu,rows=raw)
    core.write(output/'summary.json',summary)
    print(summary['gate'],summary['mean_margin_U'],by_source,flush=True)


if __name__=='__main__':
    p=argparse.ArgumentParser(description=__doc__)
    p.add_argument('--output',type=Path,required=True)
    p.add_argument('--cpu',type=int,default=1)
    args=p.parse_args()
    run(args.output,args.cpu)
