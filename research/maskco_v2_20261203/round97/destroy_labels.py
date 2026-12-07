"""Label distinct removal centers by full economic repair and strict global Split."""

import argparse
from collections import defaultdict
from math import comb
from pathlib import Path
from statistics import fmean
import sys
from time import perf_counter
from unittest.mock import patch

HERE=Path(__file__).resolve().parent
V2=HERE.parent
sys.path[:0]=[str(V2/p) for p in ('round89','round95')]
from switch_certificate import EPS, core, new_exact, np
from full_audit_gate import panel_for
from actual_online import load_pinned_alns

K=12
REMOVE=10


def bank():
    sources=(('VRPPDL','round73/actual01','alns45_bound_tail'),('XTW','round68/actual01','pair'),
             ('GH','round81/actual01','pair'),('GH','round88/actual01','pair'))
    for source,folder,mode in sources:
        root=V2/folder
        panel=panel_for(source)
        if core.read(root/'complete.json')['status']!='COMPLETE':
            raise ValueError('A bank of source ALNS starts is incomplete')
        for path in sorted(root.glob(f'*/{mode}.json')):
            r=core.read(path)
            yield source,r['case'],r['seed'],r['N'],r['handoff'],panel,path.relative_to(V2).as_posix()


def candidate_bags(task,routes):
    geometry=np.asarray(task.ins['distance'])
    nodes=np.asarray(task.ins['nodes'])
    n=len(nodes)-1
    nominal=task.model.price*nodes[:,3]
    owner={}
    marginal=np.zeros(n+1)
    length=np.zeros(n+1)
    gains=np.asarray([task.route(route).net_benefit for route in routes])
    for rid,route in enumerate(routes):
        for customer in route:
            owner[customer]=rid
            length[customer]=len(route)
            remaining=tuple(i for i in route if i!=customer)
            after=task.route(remaining) if remaining else None
            if after is not None and not after.feasible:
                raise ValueError('Removed customer made a retained route infeasible')
            marginal[customer]=nominal[customer]-gains[rid]+(after.net_benefit if after else 0.)
    selected=[]
    seen=set()
    dist=np.full(n+1,np.inf)
    dist[0]=-np.inf
    points=range(1,n+1)
    for step in range(n):
        center=max(points,key=lambda i:(marginal[i] if step==0 else dist[i],-i))
        dist=np.minimum(dist,geometry[center])
        dist[center]=-np.inf
        chosen=tuple(sorted((np.argsort(geometry[center,1:],kind='stable')[:REMOVE]+1).tolist()))
        if chosen in seen:
            continue
        seen.add(chosen)
        ix=np.asarray(chosen)
        indices=sorted({owner[i] for i in chosen})
        removed=set(chosen)
        retained=[tuple(i for i in routes[rid] if i not in removed) for rid in indices]
        saved=float(nominal[ix].sum()-gains[indices].sum()+sum(task.route(r).net_benefit for r in retained if r))
        spatial=geometry[center,ix]
        selected.append(dict(center=center,removed=chosen,economic_U=saved,compactness=float(spatial.mean()),
            features=[saved,float(marginal[ix].mean()),float(marginal[ix].std()),len(indices),
                      float(spatial.mean()),float(spatial.max()),float(nodes[ix,3].sum()),
                      float(nodes[ix,6].sum()),float(np.mean(length[ix])),
                      float(np.std(nodes[ix,4])), float(np.std(nodes[ix,5]))]))
        if len(selected)==K:
            return selected
    raise ValueError('Expected twelve distinct related removal pools')


def choice_metrics(candidates):
    values=[max(0.,r['delta_U']) for r in candidates]
    ranked=sorted(values)
    return dict(oracle=max(ranked),
        economic=max(values[i] for i in sorted(range(K),key=lambda i:-candidates[i]['economic_U'])[:3]),
        compact=max(values[i] for i in sorted(range(K),key=lambda i:candidates[i]['compactness'])[:3]),
        random3=sum(comb(i,2)*x for i,x in enumerate(ranked) if i>=2)/comb(K,3))


def aggregate(rows):
    groups=defaultdict(list)
    for row in rows:
        groups[row['source'],row['case']].append(row['metrics'])
    modes=('oracle','economic','compact','random3')
    by_mother={g:{m:fmean(r[m] for r in cell) for m in modes} for g,cell in groups.items()}
    summary={}
    for source in ('ALL',*sorted({r['source'] for r in rows})):
        mothers=[r for (s,_),r in by_mother.items() if source=='ALL' or source==s]
        values={m:fmean(r[m] for r in mothers) for m in modes}
        best=max(modes[1:],key=values.get)
        summary[source]=dict(values=values,oracle_margin_U=values['oracle']-values[best],
            best_fixed=best,mothers=len(mothers),positive_mothers=sum(r['oracle']>r[best]+EPS for r in mothers))
    gate=summary['ALL']['oracle_margin_U']>=1. and sum(r['positive_mothers']>=2 for s,r in summary.items() if s!='ALL')>=2
    return summary,gate


def run(output,cpu,smoke):
    core.psutil.Process().cpu_affinity([cpu])
    output.mkdir(parents=True,exist_ok=False)
    started=perf_counter()
    load_pinned_alns()
    algorithms=core.staged.jit_alns.profit_search
    rows=[]
    for index,(source,case,seed,size,parent,panel,path) in enumerate(bank()):
        task,_,_=panel.task(case,size)
        routes=tuple(map(tuple,parent['routes']))
        exact=new_exact()
        with core.operation_scope(task):
            proof=task.evaluate(routes,audit=True)
            if not proof['independently_audited'] or abs(proof['net_benefit_U']-parent['U'])>EPS:
                raise ValueError('Actual ALNS handoff failed the original task audit')
            if index==0:
                t=perf_counter()
                core.JitOptions(task)(task,((2,),),1)
                warm_s=perf_counter()-t
            task.route.cache_clear()
            parent_split=exact(task,tuple(i for route in routes for i in route))
            t=perf_counter()
            candidates=candidate_bags(task,routes)
            feature_s=perf_counter()-t
            order=np.random.default_rng([72451,index]).permutation(K).tolist()
            for k in order:
                opt=core.JitOptions(task)
                candidate=candidates[k]
                removed=candidate['removed']
                partial=algorithms.remove_customers(routes,removed)
                task.route.cache_clear()
                t=perf_counter()
                with patch.object(algorithms,'insertion_options',opt):
                    repaired=algorithms.repair(task,partial,removed,regret=True)
                original=task.evaluate(repaired,audit=True)
                if not original['independently_audited']:
                    raise ValueError('JIT reconstruction is not original-model audited')
                result=exact(task,tuple(i for route in repaired for i in route))
                candidate.update(delta_U=result['strict_U']-parent_split['strict_U'],
                    repair_U=original['net_benefit_U'],U=result['strict_U'],routes=result['routes'],
                    wall_s=perf_counter()-t,priced_locations=opt.route_requests)
        metrics=choice_metrics(candidates)
        row=dict(source=source,case=case,N=size,seed=seed,parent_U=parent['U'],control_U=parent_split['strict_U'],
                 candidates=candidates,feature_s=feature_s,metrics=metrics,donor=path,order=order)
        core.write(output/f'{source}_{case}_{seed}.json',row)
        rows.append(row)
        if smoke:
            break
    if not smoke and len(rows)!=34:
        raise ValueError('Expected 34 actual ALNS switch states')
    summary,gate=aggregate(rows)
    report=dict(status='COMPLETE',gate=gate,parents=len(rows),strict_audits=len(rows)*(2+2*K),
        by_source=summary,wall_s=perf_counter()-started,warm_s=warm_s,cpu=cpu)
    core.write(output/'summary.json',report)
    print(report,flush=True)


if __name__=='__main__':
    p=argparse.ArgumentParser(description=__doc__)
    p.add_argument('--output',type=Path,required=True)
    p.add_argument('--cpu',type=int,default=1)
    p.add_argument('--smoke',action='store_true')
    a=p.parse_args()
    run(a.output,a.cpu,a.smoke)
