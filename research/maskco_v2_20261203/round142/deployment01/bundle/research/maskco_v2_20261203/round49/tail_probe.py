"""Compare directed tail exchanges with matched, strictly audited candidate budgets."""

import argparse
import ctypes
import json
import os
from pathlib import Path
import sys
from time import perf_counter

for variable in ('OPENBLAS_NUM_THREADS','OMP_NUM_THREADS','MKL_NUM_THREADS'):
    os.environ[variable]='1'

HERE=Path(__file__).resolve().parent
V2=HERE.parent
sys.path.insert(0,str(V2/'round47'))
from sized_split import F64,I32,I64,ExposedP10,MOTHERS,evaluate,np,psutil
from jit_sized import JitOptions
from jit_alns import _route_value
from numba import njit

K=256
EPS=1e-6


@njit(cache=False)
def local_scores(nodes, dist, params, buffer, cuts, order, references):
    distance=np.empty(len(cuts),dtype=np.float64)
    economic=np.empty(len(cuts),dtype=np.float64)
    routes=np.empty((2,buffer.size),dtype=np.int32)
    for p in range(len(cuts)):
        i,j,k,l=cuts[p]
        a,b,c,d=order[i],order[i+1],order[j],order[j+1]
        left,right=buffer[a:a+k],buffer[c:c+l]
        tail_left,tail_right=buffer[a+k:b],buffer[c+l:d]
        distance[p]=dist[left[-1],tail_left[0]]+dist[right[-1],tail_right[0]]-dist[left[-1],tail_right[0]]-dist[right[-1],tail_left[0]]
        routes[0,:k]=left;routes[0,k:k+len(tail_right)]=tail_right
        routes[1,:l]=right;routes[1,l:l+len(tail_left)]=tail_left
        v1=_route_value(nodes,dist,params,routes[0],k+len(tail_right))
        v2=_route_value(nodes,dist,params,routes[1],l+len(tail_left))
        economic[p]=v1+v2-references[i]-references[j]
    return distance,economic


def main(output,cpu):
    psutil.Process().cpu_affinity([cpu]);output.mkdir(parents=True,exist_ok=False)
    panel=ExposedP10()
    library=ctypes.CDLL(str(V2/'round47/size01/sized_split.dll'))
    fn=library.split_order_sized
    fn.argtypes=[F64,F64,F64,I32,ctypes.c_int,ctypes.c_int,ctypes.c_int,I32,I64]
    fn.restype=ctypes.c_double
    start=perf_counter();rows=[]
    for index,case in enumerate(MOTHERS):
        parent_path=V2/'round48/online01'/f'{case}_N500'/'fast_bound.json'
        parent=json.loads(parent_path.read_text(encoding='utf-8'))
        task,_,_=panel.task(case,500);routes=tuple(map(tuple,parent['routes']))
        exact=task.evaluate(routes,audit=True)['net_benefit_U']
        if abs(exact-parent['U'])>EPS or parent['selected_s']>60:
            raise ValueError('Parent identity or strict value differs')
        options=JitOptions(task)
        args=(options.nodes,options.distances,options.params)
        offsets=np.asarray([0,*np.cumsum([len(r) for r in routes])],dtype=np.int32)
        order=np.asarray([x for r in routes for x in r],dtype=np.int32)
        cuts=np.asarray([(i,j,k,l) for i,r in enumerate(routes) for j,s in enumerate(routes) if i<j
                         for k in range(1,len(r)) for l in range(1,len(s))],dtype=np.int32)
        y=np.asarray([task.route(r).net_benefit for r in routes])
        before=perf_counter();distance,economic=local_scores(*args,order,cuts,offsets,y);screen_s=perf_counter()-before
        rng=np.random.default_rng([72376,index]); shortlist=dict(distance=np.argsort(-distance,kind='stable')[:K],
                   economic=np.argsort(-economic,kind='stable')[:K],random=rng.choice(len(cuts),size=K,replace=False))
        reference=evaluate(fn,args,tuple(map(int,order)),1)
        base=task.evaluate(reference['routes'],audit=True)['net_benefit_U']
        if abs(base-reference['U'])>EPS or base<exact-EPS:
            raise ValueError('The unchanged sequence differs under strict audit')
        values={}
        for p in np.unique(np.concatenate(list(shortlist.values()))):
            i,j,k,l=map(int,cuts[p]);mutated=list(routes)
            mutated[i]=routes[i][:k]+routes[j][l:];mutated[j]=routes[j][:l]+routes[i][k:]
            seq=tuple(x for r in mutated for x in r)
            result=evaluate(fn,args,seq,1)
            audit=task.evaluate(result['routes'],audit=True)['net_benefit_U']
            if abs(audit-result['U'])>EPS or (np.isfinite(economic[p]) and audit+EPS<exact+economic[p]):
                raise ValueError('Independent Split audit or local lower bound differs')
            values[int(p)]=dict(U=audit,routes=result['routes'],move=[i,j,k,l],
                distance_gain_km=float(distance[p]),local_gain_U=float(economic[p]) if np.isfinite(economic[p]) else None)
        summary={a:dict(best_U=max(base,max(values[int(p)]['U'] for p in pool)),
            positives=sum(values[int(p)]['U']>base+EPS for p in pool),shortlist=pool.tolist()) for a,pool in shortlist.items()}
        rows.append(dict(case=case,parent_U=exact,unedited_U=base,universe=len(cuts),screen_s=screen_s,
                         audited_candidates=len(values),methods=summary,labels=values))
        print(case,len(cuts),{a:r['best_U']-base for a,r in summary.items()},flush=True)
    results=dict(status='PASS',cpu=cpu,wall_s=perf_counter()-start,rows=rows)
    (output/'summary.json').write_text(json.dumps(results,indent=2,allow_nan=False)+'\n',encoding='utf-8')


if __name__=='__main__':
    parser=argparse.ArgumentParser(description=__doc__)
    parser.add_argument('output',type=Path);parser.add_argument('--cpu',required=True,type=int)
    args=parser.parse_args();main(args.output.resolve(),args.cpu)
