"""Validate monotone-prefix pruning inside frozen native economic Split."""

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
FROZEN = V2/'round15/bundle02/frozen_solver'
sys.path[:0] = [str(V2/'round33'),str(V2/'data'),str(FROZEN)]
from collect_native import F64,I32,I64,np,psutil
from admission_dev import FreightDevTask
from block_split import bundle,proposals,split


def read(path):
    return json.loads(path.read_text(encoding='utf-8'))


def wrapper(path):
    dll=ctypes.CDLL(str(path))
    fn=dll.split_order
    fn.argtypes=[F64,F64,F64,I32,ctypes.c_int,I32,I64]
    fn.restype=ctypes.c_double
    return dll,fn


def compile_kernel(output,compiler):
    source=(FROZEN/'split_order.cpp').read_text(encoding='utf-8')
    statement='double value=best[start]+economy.value(segment);'
    if source.count(statement)!=1:
        raise ValueError('Expected the native strict route evaluation')
    replacement='double utility=economy.value(segment);\n            if (!std::isfinite(utility)) break;\n            double value=best[start]+utility;'
    modified=output/'split_pruned.cpp'
    modified.write_text(source.replace(statement,replacement),encoding='utf-8')
    path=output/'split_pruned.dll'
    subprocess.run([compiler,'-O3','-std=c++17','-shared','-static','-I',str(FROZEN),str(modified),'-o',str(path)],check=True)
    return wrapper(path)


def main(output,compiler,cpu):
    psutil.Process().cpu_affinity([cpu])
    output.mkdir(parents=True,exist_ok=False)
    old_handle,old=wrapper(V2/'round35/pilot01/native/split.dll')
    train_s=perf_counter()
    new_handle,new=compile_kernel(output,compiler)
    compile_s=perf_counter()-train_s
    source=V2/'round33/collect_data01'
    pools=read(source/'manifest.json')['pools']
    cases={case:tuple(np.ascontiguousarray(record[k],dtype=np.float64) for k in ('nodes','distance','params'))
           for case,record in read(source/'inputs.json').items()}
    tasks={c:FreightDevTask(c) for c in cases}
    records=[]
    for r in read(V2/'round39/labels01/labels.json'):
        for proposal in r['labels'].values():
            seq=tuple(i for route in proposal['routes'] for i in route)
            records.append(('full',r['case'],seq,proposal['split_U']))
    with np.load(V2/'round33/heat_bank01/heatmaps.npz',allow_pickle=False) as bank:
        for index,(key,pool) in enumerate(pools.items()):
            case=pool['case'];routes=tuple(map(tuple,pool['parent_routes']))
            rng=np.random.default_rng([72373,index])
            mask=bundle(routes,cases[case][1],int(rng.integers(len(routes))))
            if not mask:
                raise ValueError(f'Empty native bundle in registered {key}')
            parts=tuple(routes[i] for i in mask)
            for seq in proposals(parts,bank[key],72373+index,24):
                records.append(('bundle',case,tuple(seq),None))
    results=[]
    started=perf_counter()
    for index,(group,case,order,expected) in enumerate(records):
        arms={}
        comparisons=(('original',old),('pruned',new))
        for arm,method in (comparisons if index%2 else tuple(reversed(comparisons))):
            start=perf_counter();value,routes,calls=split(method,cases[case],order);elapsed=perf_counter()-start
            arms[arm]=dict(value=value,routes=routes,calls=calls,seconds=elapsed)
        initial,pruned=arms['original'],arms['pruned']
        if initial['value']!=pruned['value'] or initial['routes']!=pruned['routes'] or pruned['calls']>initial['calls']:
            raise ValueError(f'Exact search equivalence failed at {case}/{group}/{index}')
        if expected is not None:
            fresh=tasks[case].evaluate(pruned['routes'],audit=True)['net_benefit_U']
            if abs(fresh-expected)>1e-6 or abs(pruned['value']-fresh)>1e-6:
                raise ValueError(f'Independent original-source split audit failed at {index}')
        results.append(dict(scope=group,case=case,n=len(order),order=order,arms=arms))
    panel={}
    for scope in ('full','bundle'):
        group=[r for r in results if r['scope']==scope]
        panel[scope]=dict(orders=len(group),mean_customers=fmean(r['n'] for r in group),
            mean={arm:{k:fmean(r['arms'][arm][k] for r in group) for k in ('calls','seconds')}
                  for arm in ('original','pruned')})
    report=dict(status='PASS',equivalent_partitions=len(results),strict_source_audits=panel['full']['orders'],
                cpu=cpu,compile_s=compile_s,wall_s=perf_counter()-started,panel=panel)
    for name,value in [('summary',report),('orders',results)]:
        (output/f'{name}.json').write_text(json.dumps(value,indent=2,allow_nan=False)+'\n',encoding='utf-8')
    print(json.dumps(report))


if __name__=='__main__':
    parser=argparse.ArgumentParser(description=__doc__)
    parser.add_argument('output',type=Path)
    parser.add_argument('--compiler',required=True)
    parser.add_argument('--cpu',type=int,required=True)
    args=parser.parse_args()
    main(args.output.resolve(),args.compiler,args.cpu)
