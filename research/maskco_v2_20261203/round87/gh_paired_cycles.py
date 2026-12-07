"""Isolate the GH500 triple-tail effect using identical audited ALNS-refined parents."""

import argparse
from pathlib import Path
from statistics import fmean
import sys
from time import perf_counter

HERE=Path(__file__).resolve().parent
V2=HERE.parent
sys.path[:0]=[str(V2/p) for p in ('round81','round67')]
from gh_full import GHPanel,enrollment
from paired_cycles import ARMS,arm,core,cycles,np,proposals,read,write


def run(output,cpu):
    original=V2/'round81/actual01'
    if read(original/'complete.json')['endpoints']!=15:
        raise ValueError('Complete actual GH matrix is required')
    core.psutil.Process().cpu_affinity([cpu])
    panel=GHPanel(V2/'round79/admission01')
    output.mkdir(parents=True,exist_ok=False)
    start=perf_counter()
    rows=[]
    for index,case in enumerate(enrollment()):
        parent=read(original/case/'pair.json')['single_terminal']
        if index==0:
            task,_,_=panel.task(case,500)
            with core.operation_scope(task):
                routes=tuple(map(tuple,parent['routes']))
                next(proposals(task,routes,'tail_economic'),None)
                next(cycles(task,routes,'tail_economic'),None)
            warm_s=perf_counter()-start
        order=np.random.default_rng([72427,index]).permutation(ARMS).tolist()
        result={mode:arm(panel,case,500,parent,mode) for mode in order}
        gains={mode:r['gain_U'] for mode,r in result.items()}
        row=dict(case=case,gain_U=gains,order=order,audits=sum(r['audits'] for r in result.values()))
        write(output/f'{case}.json',dict(**row,parent=parent,arms=result))
        rows.append(row)
    values={a:fmean(r['gain_U'][a] for r in rows) for a in ARMS}
    control=('pair4','pair2_pair')
    wins=sum(r['gain_U']['pair2_cycle']>max(r['gain_U'][a] for a in control)+1e-6 for r in rows)
    margin=values['pair2_cycle']-max(values[a] for a in control)
    report=dict(status='COMPLETE',gate=margin>1e-6 and wins>=3,cpu=cpu,endpoints=3*len(rows),
                warm_s=warm_s,wall_s=perf_counter()-start,margin_U=margin,wins=wins,
                values=values,rows=rows,audits=sum(r['audits'] for r in rows))
    write(output/'summary.json',report)
    print(report,flush=True)


if __name__=='__main__':
    parser=argparse.ArgumentParser(description=__doc__)
    parser.add_argument('--output',type=Path,required=True)
    parser.add_argument('--cpu',type=int,default=5)
    args=parser.parse_args()
    run(args.output,args.cpu)
