"""Measure complete strictly priced tail-exchange support across exposed geometries."""

import argparse
from collections import defaultdict
import ctypes
import json
from pathlib import Path
from statistics import fmean
import sys
from time import perf_counter

HERE=Path(__file__).resolve().parent
V2=HERE.parent
sys.path[:0]=[str(V2/'round49'),str(V2/'data')]
from tail_probe import F64,I32,I64,JitOptions,local_scores,evaluate,np,psutil
from exposed_external import ExposedExternalTask,exposed_cases

EPS=1e-6


def read(path):
    return json.loads(path.read_text(encoding='utf-8'))


def main(output,cpu):
    process=psutil.Process();process.cpu_affinity([cpu]);output.mkdir(parents=True,exist_ok=False)
    dll=ctypes.CDLL(str(V2/'round47/size01/sized_split.dll'));fn=dll.split_order_sized
    fn.argtypes=[F64,F64,F64,I32,ctypes.c_int,ctypes.c_int,ctypes.c_int,I32,I64];fn.restype=ctypes.c_double
    started=perf_counter();cases=[];max_error=0.
    for case,info in sorted(exposed_cases().items()):
        parent=read(V2/'round19/external_staged_online01'/case/'bound_only.json')
        task=ExposedExternalTask(case);routes=tuple(map(tuple,parent['routes']))
        U=task.evaluate(routes,audit=True)['net_benefit_U']
        if parent['identity']!=task.identity() or parent['arm']!='bound_only' or parent['selected_s']>60 or abs(U-parent['U'])>EPS:
            raise ValueError(f'Invalid exposed parent {case}')
        opt=JitOptions(task);args=(opt.nodes,opt.distances,opt.params)
        offsets=np.asarray([0,*np.cumsum([len(r) for r in routes])],dtype=np.int32)
        order=tuple(x for r in routes for x in r)
        moves=np.array([(i,j,k,l) for i,r in enumerate(routes) for j,s in enumerate(routes) if i<j
                        for k in range(1,len(r)) for l in range(1,len(s))],dtype=np.int32).reshape(-1,4)
        reference=np.asarray([task.route(r).net_benefit for r in routes])
        source=perf_counter()
        distance,local=local_scores(*args,np.asarray(order,dtype=np.int32),moves,offsets,reference)
        dist_s=perf_counter()-source
        nominal=evaluate(fn,args,order,1)
        baseline=task.evaluate(nominal['routes'],audit=True)['net_benefit_U']
        if abs(baseline-nominal['U'])>EPS or U>baseline+EPS:
            raise ValueError('Unchanged strict order differs')
        labels=np.empty(len(moves),dtype=float)
        best=nominal['routes'];bestU=baseline
        for index,(i,j,k,l) in enumerate(moves.tolist()):
            new=list(routes)
            new[i]=routes[i][:k]+routes[j][l:];new[j]=routes[j][:l]+routes[i][k:]
            result=evaluate(fn,args,tuple(x for r in new for x in r),1)
            value=task.evaluate(result['routes'],audit=True)['net_benefit_U']
            max_error=max(max_error,abs(value-result['U']))
            if max_error>EPS or (np.isfinite(local[index]) and value+EPS < U+local[index]):
                raise ValueError(f'Independent strict label or lower bound differs at {case}/{index}')
            labels[index]=value-baseline
            if value>bestU+EPS:
                bestU,best=value,result['routes']
        arms={key:{k:max(0.,float(labels[np.argsort(-score,kind='stable')[:k]].max(initial=0.))) for k in (8,16,32)}
              for key,score in [('distance',distance),('economic',local)]}
        np.savez_compressed(output/f'{case}.npz',moves=moves,distance_gain_km=distance,local_gain_U=local,strict_gain_U=labels)
        cases.append(dict(case=case,source=info['dataset'],geometry=info['geometry'],parent_U=U,reference_U=baseline,
                          full_actions=len(moves),positive_actions=int((labels>EPS).sum()),arms=arms,
                          oracle=bestU-baseline,oracle_routes=best,screen_s=dist_s,parent_routes=routes))
        print(case,len(moves),bestU-baseline,flush=True)
    sources=defaultdict(lambda:defaultdict(list))
    for row in cases: sources[row['source']][row['geometry']].append(row)
    result={}
    for src,geometries in sources.items():
        rows=list(geometries.values())
        result[src]=dict(geometries=len(rows),source_oracle_U=fmean(fmean(c['oracle'] for c in group) for group in rows),
            source_eco_top16_U=fmean(fmean(c['arms']['economic'][16] for c in group) for group in rows),
            positive_geometries=sum(any(c['oracle']>EPS for c in group) for group in rows),
            missed_geometries=sum(any(c['oracle']>c['arms']['economic'][16]+EPS for c in group) for group in rows))
    gate=sum(r['missed_geometries']>0 for r in result.values())>=2 and sum(r['missed_geometries'] for r in result.values())>=4
    report=dict(status='PASS',cases=len(cases),labels=sum(r['full_actions'] for r in cases),cpu=cpu,wall_s=perf_counter()-started,
                max_error_U=max_error,sources=result,gate=gate,detail=cases)
    (output/'summary.json').write_text(json.dumps(report,indent=2,allow_nan=False)+'\n',encoding='utf-8')
    print(json.dumps(dict(sources=result,gate=gate,labels=report['labels'])))


if __name__=='__main__':
    parser=argparse.ArgumentParser(description=__doc__)
    parser.add_argument('output',type=Path);parser.add_argument('--cpu',required=True,type=int)
    args=parser.parse_args();main(args.output.resolve(),args.cpu)
