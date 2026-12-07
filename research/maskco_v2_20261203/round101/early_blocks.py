"""Test if the same direction-sensitive route-block action has earlier opportunities."""

import argparse
from pathlib import Path
import sys
from time import perf_counter

HERE=Path(__file__).resolve().parent
V2=HERE.parent
sys.path[:0]=[str(V2/p) for p in ('round96','round97')]
from route_order import block,core,group
from destroy_labels import bank


def run(output,cpu):
    core.psutil.Process().cpu_affinity([cpu])
    output.mkdir(parents=True,exist_ok=False)
    started=perf_counter()
    rows=[]
    for index,(source,case,seed,size,parent,panel,path) in enumerate(bank()):
        identity=core.read(V2/path)['identity']
        state=dict(U=parent['U'],routes=tuple(map(tuple,parent['routes'])))
        donor=dict(case=case,seed=seed,source=source,size=size,panel=panel,identity=identity,state=state,history_file=path)
        row=block(donor,index)
        core.write(output/f'{source}_{case}_{seed}.json',row)
        rows.append(row)
    if len(rows)!=34:
        raise ValueError('Expected all strict early donor states')
    parts={s:group([r for r in rows if r['source']==s]) for s in ('VRPPDL','XTW','GH')}
    source=parts['VRPPDL']
    delta=[r['arms']['economic']['gain_U']-max(r['arms'][a]['gain_U'] for a in ('distance','random'))
           for r in rows if r['source']=='VRPPDL']
    net={a:sum(r['arms']['economic']['gain_U']-r['arms'][a]['gain_U'] for r in rows if r['source']=='VRPPDL')/10
         for a in ('distance','random')}
    gate=min(net.values())>=1. and sum(x>1e-6 for x in delta)>=3
    report=dict(status='COMPLETE',gate=gate,cpu=cpu,parents=len(rows),by_source=parts,
                all=group(rows),VRPPDL_margins=net,VRPPDL_positive_days=sum(x>1e-6 for x in delta),
                strict_audits=sum(r['strict_audits'] for r in rows),wall_s=perf_counter()-started)
    core.write(output/'summary.json',report)
    print(gate,net,source,flush=True)


if __name__=='__main__':
    p=argparse.ArgumentParser(description=__doc__)
    p.add_argument('--output',type=Path,required=True)
    p.add_argument('--cpu',type=int,default=7)
    a=p.parse_args()
    run(a.output,a.cpu)
