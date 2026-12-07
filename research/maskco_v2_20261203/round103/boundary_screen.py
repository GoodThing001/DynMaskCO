"""Avoid full two-block pricing when no feasible route can cross the boundary."""

import argparse
from pathlib import Path
from statistics import fmean,median
import sys
from time import perf_counter

HERE=Path(__file__).resolve().parent
V2=HERE.parent
sys.path[:0]=[str(V2/p) for p in ('round99','round96')]
from route_order import core,directed_edges,local_split_value,new_exact,njit,np,pack,registered_states
from match_continue import optimal_order
from jit_alns import _route_value

EPS=1e-6


@njit
def screen_edges(nodes,distances,params,order,offsets,references):
    count=len(references)
    solo=np.empty(count)
    for i in range(count):
        solo[i]=local_split_value(nodes,distances,params,order[offsets[i]:offsets[i+1]])
    utility=np.full((count,count),-np.inf)
    distance=np.full((count,count),-np.inf)
    success=np.zeros((count,count),dtype=np.bool_)
    boundary=np.empty(2,dtype=np.int32)
    for a in range(count):
        first,last=offsets[a],offsets[a+1]
        tail=order[last-1]
        for b in range(count):
            if a==b:
                continue
            other,stop=offsets[b],offsets[b+1]
            head=order[other]
            boundary[0],boundary[1]=tail,head
            joined=_route_value(nodes,distances,params,boundary,2)
            if np.isfinite(joined):
                giant=np.concatenate((order[first:last],order[other:stop]))
                value=local_split_value(nodes,distances,params,giant)
                success[a,b]=True
            else:
                value=solo[a]+solo[b]
            utility[a,b]=max(0.,value-references[a]-references[b])
            distance[a,b]=distances[tail,0]+distances[0,head]-distances[tail,head]
    return utility,distance,success


def run(output,cpu):
    core.psutil.Process().cpu_affinity([cpu])
    output.mkdir(parents=True,exist_ok=False)
    started=perf_counter()
    rows=[]
    for index,donor in enumerate(registered_states()):
        case,source,seed,size=(donor[k] for k in ('case','source','seed','size'))
        task,_,_=donor['panel'].task(case,size)
        if task.identity()!=donor['identity']:
            raise ValueError('Archived case differs from original admission')
        route=tuple(map(tuple,donor['state']['routes']))
        strict=task.evaluate(route,audit=True)
        if not strict['independently_audited'] or abs(strict['net_benefit_U']-donor['state']['U'])>EPS:
            raise ValueError('Archived state fails independent original audit')
        with core.operation_scope(task):
            if index==0:
                t=perf_counter()
                args=pack(task,route)
                directed_edges(*args)
                screen_edges(*args)
                warm_s=perf_counter()-t
            elapsed=[[],[]]
            out={}
            for trial in range(3):
                order=(0,1) if (index+trial)%2==0 else (1,0)
                for i in order:
                    task.route.cache_clear()
                    t=perf_counter()
                    out[i]=(directed_edges if i==0 else screen_edges)(*pack(task,route))
                    elapsed[i].append(perf_counter()-t)
            a,d=out[0]
            b,e,active=out[1]
            finite=~np.eye(len(route),dtype=bool)
            error=float(np.max(np.abs(a[finite]-b[finite]),initial=0.))
            if error>EPS or not np.array_equal(d,e):
                raise ValueError('Boundary feasibility changed a strict graph value')
            old_order,old_bound,*_=optimal_order(a)
            new_order,new_bound,*_=optimal_order(b)
            if abs(old_bound-new_bound)>EPS:
                raise ValueError('The boundary screen changed the maximal feasible matching bound')
            exact=new_exact()
            values=[exact(task,tuple(x for r in sequence for x in route[r]))['strict_U']
                    for sequence in (old_order,new_order)]
            if min(values)<strict['net_benefit_U']+old_bound-EPS or abs(values[0]-values[1])>EPS:
                raise ValueError('Matched graph outputs do not agree under original strict Split')
        row=dict(case=case,source=source,seed=seed,N=size,edge_count=int(finite.sum()),
            priced=int(active.sum()),edge_error_U=error,matching_bound_U=old_bound,strict_U=values,
            graph_s=dict(full=median(elapsed[0]),screen=median(elapsed[1])))
        core.write(output/f'{source}_{case}_{seed}.json',row)
        rows.append(row)
    reports={}
    for size in (200,500):
        group=[r for r in rows if r['N']==size]
        before,after=(fmean(r['graph_s'][m] for r in group) for m in ('full','screen'))
        reports[size]=dict(states=len(group),edges=sum(r['edge_count'] for r in group),priced=sum(r['priced'] for r in group),
           max_error_U=max(r['edge_error_U'] for r in group),full_s=before,screen_s=after,gain=1-after/before)
    report=dict(status='COMPLETE',gate=reports[500]['gain']>=.20,parents=len(rows),strict_audits=3*len(rows),
                sizes=reports,wall_s=perf_counter()-started,warm_s=warm_s,cpu=cpu)
    core.write(output/'summary.json',report)
    print(report,flush=True)


if __name__=='__main__':
    p=argparse.ArgumentParser(description=__doc__)
    p.add_argument('--output',type=Path,required=True)
    p.add_argument('--cpu',type=int,default=1)
    a=p.parse_args()
    run(a.output,a.cpu)
