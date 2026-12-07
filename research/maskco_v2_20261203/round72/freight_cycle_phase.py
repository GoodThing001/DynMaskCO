"""Test transfer of a timed pair-to-cycle suffix to ten real freight days."""

import argparse
from pathlib import Path
from statistics import fmean
import sys
from time import perf_counter

HERE=Path(__file__).resolve().parent
V2=HERE.parent
sys.path[:0]=[str(V2/folder) for folder in ('round67','round70')]
from paired_cycles import ARMS, arm, core, cycles, np, proposals, read, write
from freight200 import SIZE, create, development_entries


class FreightDevelopmentPanel:
    def task(self, case, size):
        task,_=create(case,size)
        return task,None,None


def run(source,output,cpu):
    core.psutil.Process().cpu_affinity([cpu])
    if read(source/'summary.json')['endpoints']!=20:
        raise ValueError('Expected the completed 200-customer paired source')
    output.mkdir(parents=True,exist_ok=False)
    start=perf_counter()
    panel=FreightDevelopmentPanel()
    rows=[]
    for index,(case,entry) in enumerate(sorted(development_entries().items())):
        name=case.removesuffix('p100')+'p200'
        row=read(source/f'{name}.json')
        parent=row['parent']
        if row['case']!=case or row['seed']!=72319:
            raise ValueError('Source ALNS handoff identity differs')
        if index==0:
            task,_,_=panel.task(case,SIZE)
            with core.operation_scope(task):
                routes=tuple(map(tuple,parent['routes']))
                next(proposals(task,routes,'tail_economic'),None)
                next(cycles(task,routes,'tail_economic'),None)
            warm_s=perf_counter()-start
        order=np.random.default_rng([72401,index]).permutation(ARMS).tolist()
        results={mode:arm(panel,case,SIZE,parent,mode) for mode in order}
        write(output/f'{name}.json',dict(case=case,country=entry['country'],parent_U=parent['U'],order=order,arms=results))
        rows.append(dict(case=case,country=entry['country'],gain_U={mode:r['gain_U'] for mode,r in results.items()},
                         audits=sum(r['audits'] for r in results.values())))
    groups={'ALL':rows,**{c:[r for r in rows if r['country']==c] for c in ('BE','NL')}}
    means={}
    for name,group in groups.items():
        gains={a:fmean(r['gain_U'][a] for r in group) for a in ARMS}
        contrasts=[r['gain_U']['pair2_cycle']-r['gain_U']['pair4'] for r in group]
        means[name]=dict(gain_U=gains,over_full_pair_U=fmean(contrasts),positive_days=sum(d>1e-6 for d in contrasts))
    gate=(means['ALL']['positive_days']>=5 and means['ALL']['over_full_pair_U']>1e-6
          and all(means[c]['over_full_pair_U']>=-1e-6 for c in ('BE','NL')))
    result=dict(status='COMPLETE',gate=gate,cpu=cpu,endpoints=len(rows)*len(ARMS),conditions=means,
                rows=rows,strict_audits=sum(r['audits'] for r in rows),wall_s=perf_counter()-start,warm_s=warm_s)
    write(output/'summary.json',result)
    print(gate,means,flush=True)


if __name__=='__main__':
    parser=argparse.ArgumentParser(description=__doc__)
    parser.add_argument('--source',type=Path,required=True)
    parser.add_argument('--output',type=Path,required=True)
    parser.add_argument('--cpu',type=int,required=True)
    args=parser.parse_args()
    run(args.source,args.output,args.cpu)
