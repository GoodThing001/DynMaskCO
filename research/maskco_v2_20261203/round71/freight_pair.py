"""Check directed pair and triple tail search on ten admitted real freight projections."""

import argparse
from pathlib import Path
from statistics import fmean
import sys
from time import perf_counter
from unittest.mock import patch

HERE=Path(__file__).resolve().parent
V2=HERE.parent
sys.path[:0]=[str(V2/folder) for folder in ('round70','round68')]
from freight200 import SIZE, create, development_entries
from actual_cycles import call_tail, core, cycles, load_pinned_alns, np, proposals
from actual_online import search_for_size
from tail_cycles import new_exact

SEED=72319
PREFIX=3.
SECONDS=1.2
EPS=1e-6


def run(registration,output,cpu):
    core.psutil.Process().cpu_affinity([cpu])
    output.mkdir(parents=True,exist_ok=False)
    enrolled=core.read(registration/'summary.json')
    if enrolled['admitted']!=10 or enrolled['size']!=SIZE:
        raise ValueError('Complete freight200 qualification is required')
    core.staged.SEED=SEED
    started=perf_counter()
    load_pinned_alns()
    rows=[]
    for index,(case,entry) in enumerate(sorted(development_entries().items())):
        task,_=create(case,SIZE)
        ins=core.JitOptions(task)
        name=task.ins['name']
        source=core.read(registration/f'{name}.json')
        if source['identity']!=task.identity():
            raise ValueError('Registered development task identity differs')
        initial=tuple(map(tuple,source['initial']))
        with core.operation_scope(task):
            if index==0:
                ins(task,((2,),),1)
                for frontier in (proposals,cycles):
                    next(frontier(task,initial,'tail_economic'),None)
                warm_s=perf_counter()-started
            before=perf_counter()
            with patch.object(core.staged.jit_alns,'search_scope',lambda _:core.operation_scope(task)):
                alns=core.staged.alns_phase(task,initial,ins,search_for_size(SIZE),before+PREFIX,before)
            if alns['failure'] or not alns['selected_incumbent_in_budget'] or not alns['iterations']:
                raise ValueError('Actual 200-customer ALNS parent did not qualify')
            event=alns['history'][-1]
            parent=dict(U=event['score']['net_benefit_U'],routes=tuple(map(tuple,event['routes'])),global_elapsed_s=0.)
            independent,_=create(case,SIZE)
            parent_audit=independent.evaluate(parent['routes'],audit=True)
            if not parent_audit['independently_audited'] or abs(parent_audit['net_benefit_U']-parent['U'])>EPS:
                raise ValueError('Freight handoff differs from original strict evaluation')
            order=np.random.default_rng([72399,index]).permutation(['pair','cycle']).tolist()
            results={}
            for mode in order:
                exact=new_exact()
                task.route.cache_clear()
                clock=perf_counter()
                best,history,calls,late=call_tail(task,parent,exact,clock,clock+SECONDS,proposals if mode=='pair' else cycles)
                wall_s=perf_counter()-clock
                audited={**best,'history':history,'calls':calls,'late':late,'wall_s':wall_s,
                         'gain_U':best['U']-parent['U'],'strict_audits':len(history)+1}
                for event in [*history,best]:
                    check=independent.evaluate(event['routes'],audit=True)
                    if (not check['independently_audited'] or abs(check['net_benefit_U']-event['U'])>EPS
                        or not 0.<=event['global_elapsed_s']<=SECONDS):
                        raise ValueError('Freight tail trajectory misses strict value or cutoff')
                results[mode]=audited
            row=dict(case=case,country=entry['country'],seed=SEED,seconds=SECONDS,prefix_s=PREFIX,order=order,
                     parent=parent,alns=alns,arms=results)
            core.write(output/f'{name}.json',row)
            rows.append(dict(case=case,country=entry['country'],pair=results['pair']['gain_U'],cycle=results['cycle']['gain_U'],
                             strict_audits=1+sum(r['strict_audits'] for r in results.values())))
    groups={'ALL':rows,**{country:[r for r in rows if r['country']==country] for country in ('BE','NL')}}
    means={}
    for country,group in groups.items():
        pair,cycle=(fmean(r[m] for r in group) for m in ('pair','cycle'))
        major='pair' if pair>=cycle else 'cycle'
        oracle=fmean(max(r['pair'],r['cycle']) for r in group)
        means[country]=dict(pair_U=pair,cycle_U=cycle,oracle_U=oracle,oracle_margin_U=oracle-max(pair,cycle),
            days_over_fixed=sum(max(r['pair'],r['cycle'])>r[major]+EPS for r in group))
    gate=means['ALL']['oracle_margin_U']>=1. and all(means[c]['days_over_fixed']>=2 for c in ('BE','NL'))
    summary=dict(status='COMPLETE',gate=gate,cpu=cpu,days=len(rows),endpoints=len(rows)*2,
                 warm_s=warm_s,wall_s=perf_counter()-started,strict_audits=sum(r['strict_audits'] for r in rows),
                 means=means,rows=rows)
    core.write(output/'summary.json',summary)
    print(gate,means,flush=True)


if __name__=='__main__':
    parser=argparse.ArgumentParser(description=__doc__)
    parser.add_argument('--registration',type=Path,required=True)
    parser.add_argument('--output',type=Path,required=True)
    parser.add_argument('--cpu',type=int,required=True)
    args=parser.parse_args()
    run(args.registration,args.output,args.cpu)
