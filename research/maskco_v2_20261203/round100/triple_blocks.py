"""Measure exact three-block synergy beyond the two incident boundary gains."""

import argparse
from collections import defaultdict
from pathlib import Path
from statistics import fmean
import sys
from time import perf_counter

HERE=Path(__file__).resolve().parent
V2=HERE.parent
sys.path.insert(0,str(V2/'round96'))
from route_order import core,directed_edges,local_split_value,new_exact,njit,np,pack,registered_states

EPS=1e-6


def successors(economic,distance):
    result=[]
    for i in range(len(economic)):
        by_economy=np.argsort(-economic[i],kind='stable')[:3]
        by_distance=np.argsort(-distance[i],kind='stable')[:3]
        edges=sorted({int(v) for v in (*by_economy,*by_distance) if int(v)!=i})
        result.append([*edges,*([-1]*(6-len(edges)))])
    return np.asarray(result,dtype=np.int32)


@njit
def price_triples(nodes,distances,params,order,offsets,references,economic,neighbors):
    size=len(references)
    triples=np.empty((size*36,3),dtype=np.int32)
    gains=np.empty(size*36)
    synergy=np.empty(size*36)
    count=0
    for a in range(size):
        for b in neighbors[a]:
            if b<0:
                break
            for c in neighbors[b]:
                if c<0:
                    break
                if c==a:
                    continue
                first=order[offsets[a]:offsets[a+1]]
                second=order[offsets[b]:offsets[b+1]]
                third=order[offsets[c]:offsets[c+1]]
                combined=np.concatenate((first,second,third))
                benefit=local_split_value(nodes,distances,params,combined)-references[a]-references[b]-references[c]
                triples[count,0],triples[count,1],triples[count,2]=a,b,c
                gains[count]=benefit
                synergy[count]=benefit-max(economic[a,b],economic[b,c])
                count+=1
    return triples[:count],gains[:count],synergy[:count]


def qualify(task,routes):
    args=pack(task,routes)
    economy,distance=directed_edges(*args)
    links=successors(economy,distance)
    return economy,*price_triples(*args,economy,links)


def run(output,cpu):
    core.psutil.Process().cpu_affinity([cpu])
    output.mkdir(parents=True,exist_ok=False)
    started=perf_counter()
    rows=[]
    for i,donor in enumerate(registered_states()):
        source,case,seed,size=(donor[k] for k in ('source','case','seed','size'))
        task,_,_=donor['panel'].task(case,size)
        if task.identity()!=donor['identity']:
            raise ValueError('Declared terminal differs from admitted original task')
        parent=donor['state']
        routes=tuple(map(tuple,parent['routes']))
        exact=new_exact()
        with core.operation_scope(task):
            check=task.evaluate(routes,audit=True)
            if not check['independently_audited'] or abs(check['net_benefit_U']-parent['U'])>EPS:
                raise ValueError('Strict terminal differs from the original audit')
            if i==0:
                t=perf_counter()
                qualify(task,routes)
                warm_s=perf_counter()-t
            task.route.cache_clear()
            t=perf_counter()
            economy,triples,gains,synergy=qualify(task,routes)
            graph_s=perf_counter()-t
            ranked=np.argsort(-synergy,kind='stable')
            tested=[]
            for k in ranked[:4]:
                if synergy[k]<=EPS:
                    break
                ids=tuple(map(int,triples[k]))
                reorder=(*ids,*(r for r in range(len(routes)) if r not in ids))
                full=exact(task,tuple(u for j in reorder for u in routes[j]))
                global_gain=full['strict_U']-parent['U']
                if global_gain+EPS<gains[k]:
                    raise ValueError('Three-block feasible lower bound exceeds the original global Split')
                strongest_pair=max(float(economy[a,b]) for a in ids for b in ids if a!=b)
                tested.append(dict(blocks=ids,local_U=float(gains[k]),global_U=global_gain,
                                   synergy_U=float(synergy[k]),any_pair_margin_U=float(gains[k])-strongest_pair,
                                   routes=full['routes']))
        row=dict(source=source,case=case,seed=seed,N=size,graph_s=graph_s,trials=len(triples),
                 positive=int(np.sum(synergy>EPS)),audits=1+len(tested),max_synergy_U=float(np.max(synergy,initial=0.)),
                 tested=tested)
        core.write(output/f'{source}_{case}_{seed}.json',row)
        rows.append(row)
    groups=defaultdict(list)
    for r in rows:
        groups[r['source'],r['case']].append(r['max_synergy_U'])
    source_groups=defaultdict(list)
    for (s,_),g in groups.items():
        source_groups[s].append(fmean(g))
    by_source={s:dict(mean_U=fmean(v),positive_mothers=sum(x>EPS for x in v),mothers=len(v))
               for s,v in source_groups.items()}
    overall=fmean(fmean(v) for v in groups.values())
    report=dict(status='COMPLETE',gate=overall>=1. and sum(v['positive_mothers']>=2 for v in by_source.values())>=2,
        parents=len(rows),audits=sum(r['audits'] for r in rows),trials=sum(r['trials'] for r in rows),
        mean_U=overall,by_source=by_source,rows=rows,cpu=cpu,wall_s=perf_counter()-started,warm_s=warm_s)
    core.write(output/'summary.json',report)
    print(report['gate'],overall,by_source,flush=True)


if __name__=='__main__':
    p=argparse.ArgumentParser(description=__doc__)
    p.add_argument('--output',type=Path,required=True)
    p.add_argument('--cpu',type=int,default=5)
    a=p.parse_args()
    run(a.output,a.cpu)
