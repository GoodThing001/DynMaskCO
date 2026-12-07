"""Learn low-cost boundary ranking from exact two-route economic Split labels."""

import argparse
from collections import defaultdict
from pathlib import Path
from statistics import fmean
import sys
from time import perf_counter

HERE=Path(__file__).resolve().parent
V2=HERE.parent
sys.path[:0]=[str(V2/p) for p in ('round103','round98','round97')]
from boundary_screen import _route_value, core, local_split_value, njit, optimal_order, pack, registered_states, screen_edges
from destroy_labels import bank
from destroy_ranker import fit, np, predict

EPS=1e-6
CONTROL=('distance','savings','pair_cost','linear')


@njit
def encoding(nodes,distances,params,order,offsets,arcs):
    length=np.diff(offsets)
    route_count=len(length)
    load=np.empty(route_count)
    service=np.empty(route_count)
    for k in range(route_count):
        group=order[offsets[k]:offsets[k+1]]
        load[k]=nodes[group,3].sum()
        service[k]=nodes[group,6].sum()
    out=np.empty((len(arcs),12))
    pair=np.empty(2,dtype=np.int32)
    for k in range(len(arcs)):
        i,j=arcs[k]
        tail,head=order[offsets[i+1]-1],order[offsets[j]]
        pair[0],pair[1]=tail,head
        cost=params[3]*(nodes[tail,3]+nodes[head,3])-_route_value(nodes,distances,params,pair,2)
        edge=distances[tail,head]
        out[k,0]=edge
        out[k,1]=distances[tail,0]+distances[0,head]-edge
        out[k,2]=cost
        out[k,3]=length[i]
        out[k,4]=length[j]
        out[k,5]=load[i]/params[6]
        out[k,6]=load[j]/params[6]
        out[k,7]=service[i]
        out[k,8]=service[j]
        out[k,9]=nodes[head,4]-nodes[tail,4]
        out[k,10]=nodes[head,5]-nodes[tail,5]
        out[k,11]=nodes[head,5]-nodes[tail,4]-nodes[tail,6]-edge/params[0]
    return out


def make_row(task,case,source,seed,routes,stage):
    with core.operation_scope(task):
        args=pack(task,routes)
        economic,_,mask=screen_edges(*args)
        nodes,distance,params,order,offsets,reference=args
        solo=np.array([local_split_value(nodes,distance,params,order[a:b]) for a,b in zip(offsets,offsets[1:])])-reference
        economic=np.maximum(0.,economic-solo[:,None]-solo[None,:])
        edges=np.argwhere(mask).astype(np.int32)
        if np.any(economic[(~mask)&(~np.eye(len(routes),dtype=bool))]>EPS):
            raise ValueError('Individual block improves by itself: screened zero is not applicable')
        features=encoding(*args[:-1],edges)
        _,oracle,*_=optimal_order(economic)
    return dict(case=case,source=source,seed=seed,stage=stage,N=len(args[3]),size=len(routes),edges=edges,
                features=features,labels=economic[mask],oracle_U=oracle)


def data():
    for donor in registered_states():
        if donor['size']==500:
            case,source,seed=(donor[k] for k in ('case','source','seed'))
            task,_,_=donor['panel'].task(case,500)
            yield make_row(task,case,source,seed,donor['state']['routes'],'terminal')
    for source,case,seed,size,parent,panel,_ in bank():
        if size==500:
            task,_,_=panel.task(case,500)
            yield make_row(task,case,source,seed,tuple(map(tuple,parent['routes'])),'handoff')


def training(rows):
    out=[]
    for k,row in enumerate(rows):
        y=row['labels']
        rng=np.random.default_rng([72461,k])
        top=np.argsort(-y,kind='stable')
        savings=np.argsort(-row['features'][:,1],kind='stable')
        for first in np.flatnonzero(y>EPS):
            indices=[int(first)]
            for pool,count in ((top,3),(savings,4),(rng.permutation(len(y)),4)):
                used=0
                for i in pool:
                    if int(i) not in indices:
                        indices.append(int(i))
                        used+=1
                    if used==count:
                        break
            if len(indices)!=12:
                raise ValueError('Need exactly twelve directed candidate comparisons')
            out.append(dict(case=row['case'],N=row['N'],candidates=[
                dict(features=row['features'][i].tolist(),delta_U=float(y[i])) for i in indices]))
    return out


def assess(row,models):
    feature=row['features']
    limit=min(len(feature),max(2*row['size'],int(np.ceil(.05*len(feature)))))
    cheap={'distance':-feature[:,0], 'savings':feature[:,1], 'pair_cost':-feature[:,2]}
    costs={}
    for name,model in models.items():
        start=perf_counter()
        x=np.column_stack((feature,np.full(len(feature),row['N'])))
        cheap[name]=predict(model,np.sign(x)*np.log1p(np.abs(x)))
        costs[name]=perf_counter()-start
    values={}
    for mode,scores in cheap.items():
        top=np.argsort(-scores,kind='stable')[:limit]
        endpoints=row['edges'][top]
        economic=np.zeros((row['size'],row['size']))
        economic[endpoints[:,0],endpoints[:,1]]=row['labels'][top]
        _,values[mode],*_=optimal_order(economic)
    return dict(case=row['case'],source=row['source'],seed=row['seed'],oracle_U=row['oracle_U'],
        values=values,positive=int(np.count_nonzero(row['labels']>EPS)),budget=limit,
        feasible=len(feature),scoring_s=costs)


def evaluate(rows,axis,output):
    observed=[]
    for i,group in enumerate(sorted({r[axis] for r in rows})):
        train=[r for r in rows if r[axis]!=group]
        test=[r for r in rows if r[axis]==group and r['stage']=='terminal']
        if set(r['case'] for r in train)&set(r['case'] for r in test):
            raise ValueError('A mother crosses the declared outer fold')
        examples=training(train)
        if not examples:
            raise ValueError('There are no positive training boundaries')
        models={m:fit(examples,m=='neural') for m in ('linear','neural')}
        for m,model in models.items():
            np.savez(output/f'{axis}_{i:02d}_{m}.npz',**model)
        observed.extend(assess(r,models) for r in test)
    meters={}
    for source in ('ALL','GH','XTW'):
        grouped=defaultdict(list)
        for r in observed:
            if source=='ALL' or r['source']==source:
                grouped[r['case']].append(r)
        m={a:fmean(fmean(r['values'][a] for r in g) for g in grouped.values()) for a in (*CONTROL,'neural')}
        m['oracle']=fmean(fmean(r['oracle_U'] for r in g) for g in grouped.values())
        meters[source]=dict(values=m,delta_U=m['neural']-max(m[a] for a in CONTROL))
    core.write(output/f'{axis}_decisions.json',observed)
    return meters


def main(output,cpu):
    core.psutil.Process().cpu_affinity([cpu])
    output.mkdir(parents=True,exist_ok=False)
    started=perf_counter()
    rows=list(data())
    if len(rows)!=48 or len({r['case'] for r in rows})!=8:
        raise ValueError('Expected two 500-customer sources, three seeds at two stages')
    for r in rows:
        np.savez_compressed(output/f'{r["case"]}_{r["seed"]}_{r["stage"]}.npz',
                            edges=r['edges'],features=r['features'],labels=r['labels'])
    result={axis:evaluate(rows,axis,output) for axis in ('case','source')}
    gate=(all(result['case'][s]['delta_U']>EPS for s in ('GH','XTW'))
          and result['source']['ALL']['delta_U']>EPS)
    report=dict(status='COMPLETE',gate=gate,states=len(rows),mother_count=8,
        label_edges=sum(len(r['labels']) for r in rows),positive_edges=sum(int(np.count_nonzero(r['labels']>EPS)) for r in rows),
        wall_s=perf_counter()-started,cpu=cpu,**result)
    core.write(output/'summary.json',report)
    print(report,flush=True)


if __name__=='__main__':
    p=argparse.ArgumentParser(description=__doc__)
    p.add_argument('--output',type=Path,required=True)
    p.add_argument('--cpu',type=int,default=1)
    a=p.parse_args()
    main(a.output,a.cpu)
