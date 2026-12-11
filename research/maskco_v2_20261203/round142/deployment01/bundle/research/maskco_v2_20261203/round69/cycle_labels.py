"""Build geometry-grouped strict economic labels for directed three-tail rotations."""

import argparse
from collections import defaultdict
import json
from pathlib import Path
from statistics import fmean
import sys
from time import perf_counter

HERE = Path(__file__).resolve().parent
V2 = HERE.parent
sys.path.insert(0,str(V2/'round66'))
from tail_cycles import arc_values, core, new_exact, np, pack, read, rotations, top_cycles, write
from collect_actions import records,registry

K=32
EPS=1e-6


def features(args, route_ids, cuts, edges, vertices):
    _,distance,_,order,offsets,_=args
    rs=[int(route_ids[v]) for v in vertices]
    ks=[int(cuts[v]) for v in vertices]
    n=[int(offsets[r+1]-offsets[r]) for r in rs]
    tails=[int(offsets[r+1]-k) for r,k in zip(rs,ks)]
    arc=[float(edges[vertices[i],vertices[(i+1)%3]]) for i in range(3)]
    old=float(sum(distance[order[k-1],order[k]] for k in ks))
    new=float(sum(distance[order[ks[i]-1],order[ks[(i+1)%3]]] for i in range(3)))
    end_lengths=[n[i]-tails[i]+tails[(i+1)%3] for i in range(3)]
    return dict(arc_gain_U=arc,bridge_distance_gain=old-new,tail_lengths=tails,
                original_lengths=n,new_lengths=end_lengths)


def label(task,routes,parent_U,exact):
    strict=task.evaluate(routes,audit=True)
    if not strict['independently_audited'] or abs(strict['net_benefit_U']-parent_U)>EPS:
        raise ValueError('Registered early double-tail terminal differs under source audit')
    order=tuple(node for r in routes for node in r)
    base=exact(task,order)['strict_U']
    args=pack(task,routes)
    route,cuts,edges=arc_values(*args)
    scores,vertices,viable,count=top_cycles(route,edges)
    applicable=vertices[np.isfinite(scores)]
    candidates=rotations(routes,route,cuts,args[4],scores,vertices)
    seen={order}
    rows=[]
    for rank,((edited,move),vertices_row) in enumerate(zip(candidates,applicable)):
        if edited in seen:
            continue
        seen.add(edited)
        audited=exact(task,edited)
        U=audited['strict_U']
        if U+EPS<parent_U+move['economic_gain']:
            raise ValueError('Exact Split violates a feasible economic cycle bound')
        rows.append(dict(rank=rank,local_gain_U=move['economic_gain'],strict_gain_U=U-base,
                         U=U,order=edited,cut=move['cut'],
                         features=features(args,route,cuts,edges,vertices_row)))
        if len(rows)==K:
            break
    gains={k:max([0.,*(r['strict_gain_U'] for r in rows[:k])]) for k in (1,4,8,K)}
    return dict(reference_U=base,feasible_arcs=int(count),feasible_cycles=int(viable),candidates=rows,
                gains_U=gains,oracle_margin4_U=gains[K]-gains[4])


def run(labels, output, cpu):
    core.psutil.Process().cpu_affinity([cpu])
    output.mkdir(parents=True,exist_ok=False)
    receipt=read(labels/'summary.json')
    if receipt['status']!='COMPLETE' or receipt['parents']!=86:
        raise ValueError('Only the completed source-paired collector is admitted')
    with (labels/'labels.jsonl').open(encoding='utf-8') as stream:
        records_by_id={r['parent_id']:r for r in map(json.loads,stream) if r['budget_s']==.3}
    start=perf_counter()
    panel=core.ExposedP10()
    results=[]
    for kind,case,size in registry():
        task,scope,source,geometry,_,parents=records(kind,case,size,panel)
        exact=new_exact()
        with scope:
            for phase,*_ in parents:
                parent_id=f'{case}_N{size}_{phase}'
                prior=records_by_id[parent_id]
                if prior['geometry']!=geometry or prior['source']!=source:
                    raise ValueError('Mother or data role changed')
                terminal=prior['macro']
                routes=tuple(map(tuple,terminal['routes']))
                result=label(task,routes,terminal['U'],exact)
                result.update(case=case,size=size,geometry=geometry,source=source,phase=phase,
                              parent_U=terminal['U'],parent_routes=routes,parent_id=parent_id)
                write(output/f'{parent_id}.json',result)
                result['candidates']=len(result['candidates'])
                results.append(result)
    mothers=defaultdict(list)
    for result in results:
        mothers[(result['source'],result['geometry'])].append(result)
    by_source=defaultdict(list)
    for (source,_),group in mothers.items():
        by_source[source].append(fmean(r['oracle_margin4_U'] for r in group))
    gain=fmean(d for group in by_source.values() for d in group)
    gains={k:fmean(fmean(r['gains_U'][k] for r in group) for group in mothers.values()) for k in (1,4,8,K)}
    source_receipts={s:dict(mothers=len(g),positive=sum(x>EPS for x in g),margin4_U=fmean(g))
                     for s,g in by_source.items()}
    gate=gain>=.2 and sum(r['positive']>=2 for r in source_receipts.values())>=2
    report=dict(status='COMPLETE',gate=gate,cpu=cpu,parents=len(results),mother_groups=len(mothers),
                source=source_receipts,gains_U=gains,mean_margin4_U=gain,
                n_candidates=sum(r['candidates'] for r in results),wall_s=perf_counter()-start,
                rows=[{k:v for k,v in r.items() if k!='parent_routes'} for r in results])
    write(output/'summary.json',report)
    print(gate,gain,source_receipts,flush=True)


if __name__=='__main__':
    parser=argparse.ArgumentParser(description=__doc__)
    parser.add_argument('--labels',type=Path,required=True)
    parser.add_argument('--output',type=Path,required=True)
    parser.add_argument('--cpu',type=int,required=True)
    args=parser.parse_args()
    run(args.labels,args.output,args.cpu)
