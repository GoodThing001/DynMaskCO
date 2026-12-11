"""Benchmark the exact native Split on the registered 200/500-customer cases."""

import argparse
import ctypes
import json
from pathlib import Path
from statistics import fmean
import subprocess
import sys
from time import perf_counter

HERE = Path(__file__).resolve().parent
V2 = HERE.parent
SOURCE = V2/'round15/bundle02/frozen_solver'
sys.path[:0] = [str(V2/name) for name in ('round07','round33','round02')]
from collect_native import F64,I32,I64,np,psutil
from incremental_split import split as incremental
from jit_sized import ExposedP10, MOTHERS


def build(output, compiler):
    header=(SOURCE/'masked_repair.cpp').read_text(encoding='utf-8').split('Solution unpack(',1)[0]
    header=header.replace('long long calls = 0;', 'long long calls = 0;\n    int stride = 101;')
    header=header.replace('dist[101 * i + j]', 'dist[stride * i + j]')
    order=(SOURCE/'split_order.cpp').read_text(encoding='utf-8').split('\n',1)[1]
    order=order.replace('EXPORTED double split_order(', 'extern "C" __declspec(dllexport) double split_order_sized(')
    order=order.replace('int n, int* previous, long long* calls)', 'int n, int stride, int prune, int* previous, long long* calls)')
    order=order.replace('Economy economy{nodes, dist, p};','Economy economy{nodes, dist, p};\n    economy.stride = stride;')
    order=order.replace('std::array<double,customers+1> best{};\n    best.fill(bad);','std::vector<double> best(n+1, bad);')
    order=order.replace('double value=best[start]+economy.value(segment);',
        'double utility = economy.value(segment);\n            if (prune && !std::isfinite(utility)) break;\n            double value = best[start] + utility;')
    cpp=output/'sized_split.cpp'
    cpp.write_text(header+'}\n'+order,encoding='utf-8')
    dll=output/'sized_split.dll'
    subprocess.run([compiler,'-O3','-std=c++17','-static','-shared',str(cpp),'-o',str(dll)],check=True)
    handle=ctypes.CDLL(str(dll))
    fn=handle.split_order_sized
    fn.argtypes=[F64,F64,F64,I32,ctypes.c_int,ctypes.c_int,ctypes.c_int,I32,I64]
    fn.restype=ctypes.c_double
    return fn


def evaluate(function, args, route_order, prune):
    order=np.asarray(route_order,dtype=np.int32)
    calls=np.zeros(1,dtype=np.int64);previous=np.full(len(order)+1,-1,dtype=np.int32)
    start=perf_counter()
    value=function(*args,order,len(order),len(args[0]),prune,previous,calls)
    routes=[];end=len(order)
    while end:
        begin=int(previous[end])
        if not 0<=begin<end:
            raise ValueError('The native solver did not produce a full partition')
        routes.append(route_order[begin:end]);end=begin
    return dict(U=value,routes=tuple(reversed(routes)),calls=int(calls[0]),seconds=perf_counter()-start)


def main(output, compiler, cpu):
    psutil.Process().cpu_affinity([cpu]);output.mkdir(parents=True,exist_ok=False)
    start=perf_counter();fn=build(output,compiler);build_s=perf_counter()-start
    panel=ExposedP10();records=[];maximum=0.
    for size in (200,500):
        for index,case in enumerate(MOTHERS):
            task,initial,_=panel.task(case,size)
            cfg,model=task.c,task.model
            args=(np.ascontiguousarray(task.ins['nodes'],dtype=float),np.ascontiguousarray(task.ins['distance'],dtype=float),
                np.asarray([cfg['routing']['speed_km_per_min'],model.rate,model.minimum,model.price,
                            cfg['money']['distance_U_per_km'],model.cold,cfg['routing']['capacity_kg']],dtype=float))
            indexes=np.random.default_rng([72374,index,size]).permutation(len(initial)-1)[:6]
            variants=[initial]
            for i in indexes:
                blocks=list(initial);blocks[i],blocks[i+1]=blocks[i+1],blocks[i];variants.append(blocks)
            for sample,blocks in enumerate(variants):
                sequence=tuple(i for r in blocks for i in r)
                arms={}
                for prune in ((0,1) if sample%2 else (1,0)):
                    arms['pruned' if prune else 'original']=evaluate(fn,args,sequence,prune)
                if (arms['original']['U'],arms['original']['routes']) != (arms['pruned']['U'],arms['pruned']['routes']):
                    raise ValueError('Pruning changed exact native Split')
                before=perf_counter();pv,proutes=incremental(task,sequence);python_s=perf_counter()-before
                cv=task.evaluate(arms['pruned']['routes'],audit=True)['net_benefit_U']
                py=task.evaluate(proutes,audit=True)['net_benefit_U']
                maximum=max(maximum,abs(cv-pv),abs(cv-py),abs(cv-arms['pruned']['U']))
                if maximum>1e-6:
                    raise ValueError('Independent large-instance route or value mismatch')
                arms['incremental']=dict(U=pv,routes=proutes,seconds=python_s)
                records.append(dict(N=size,case=case,sample=sample,order=sequence,arms=arms))
    if len(records)!=42:
        raise ValueError('Expected all 42 fixed orders')
    metrics={}
    for size in (200,500):
        selected=[row['arms'] for row in records if row['N']==size]
        metrics[size]={arm:{key:fmean(row[arm][key] for row in selected) for key in selected[0][arm] if key in ('seconds','calls')}
                       for arm in ('original','pruned','incremental')}
    summary=dict(status='PASS',n=len(records),source_full_audits=2*len(records),max_error_U=maximum,
                 compile_s=build_s,wall_s=perf_counter()-start,cpu=cpu,metrics=metrics)
    for name,data in [('summary',summary),('orders',records)]:
        (output/f'{name}.json').write_text(json.dumps(data,indent=2,allow_nan=False)+'\n',encoding='utf-8')
    print(json.dumps(summary))


if __name__=='__main__':
    parser=argparse.ArgumentParser(description=__doc__)
    parser.add_argument('output',type=Path);parser.add_argument('--compiler',required=True);parser.add_argument('--cpu',type=int,required=True)
    args=parser.parse_args();main(args.output.resolve(),args.compiler,args.cpu)
