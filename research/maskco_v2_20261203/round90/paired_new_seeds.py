"""Run same-parent suffix comparisons on the ten new GH500 full-budget cells."""

import argparse
from concurrent.futures import ThreadPoolExecutor
from pathlib import Path
from statistics import fmean
import subprocess
import sys
from time import perf_counter

HERE=Path(__file__).resolve().parent
V2=HERE.parent
sys.path[:0]=[str(V2/p) for p in ('round87','round88')]
from gh_paired_cycles import ARMS, GHPanel, arm, core, cycles, np, proposals, read, write
from gh_seeds import SEEDS, schedule

CONTROL=('pair4','pair2_pair')
EPS=1e-6


def work(parent_bank,output,cpu):
    core.psutil.Process().cpu_affinity([cpu])
    panel=GHPanel(V2/'round79/admission01')
    started=perf_counter()
    for index,(case,seed,_) in enumerate(schedule(False)):
        if (3,5)[index%2]!=cpu:
            continue
        key=f'{case}_{seed}'
        old=read(parent_bank/key/'pair.json')
        if old['case']!=case or old['seed']!=seed or old['seconds']!=60. or old['mode']!='pair':
            raise ValueError('Same-parent input differs from the matched full-clock case')
        parent=old['single_terminal']
        task,_,_=panel.task(case,500)
        with core.operation_scope(task):
            routes=tuple(map(tuple,parent['routes']))
            if index in (0,1):
                next(proposals(task,routes,'tail_economic'),None)
                next(cycles(task,routes,'tail_economic'),None)
                warm=perf_counter()-started
            score=task.evaluate(routes,audit=True)
            if not score['independently_audited'] or abs(score['net_benefit_U']-parent['U'])>EPS:
                raise ValueError('Saved parent failed independent source evaluation')
        order=np.random.default_rng([72433,index]).permutation(ARMS).tolist()
        values={mode:arm(panel,case,500,parent,mode) for mode in order}
        write(output/f'{key}.json',dict(case=case,seed=seed,cpu=cpu,parent=parent,order=order,arms=values,
                                       warm_s=warm if index in (0,1) else 0.))


def aggregate(output):
    rows=[]
    for index,(case,seed,_) in enumerate(schedule(False)):
        r=read(output/f'{case}_{seed}.json')
        if (r['case'],r['seed'],r['cpu'],set(r['arms']))!=(case,seed,(3,5)[index%2],set(ARMS)):
            raise ValueError('Paired suffix results differ from the registered arrangement')
        values={mode:x['gain_U'] for mode,x in r['arms'].items()}
        rows.append(dict(case=case,seed=seed,values=values,
                         contrasts={m:values['pair2_cycle']-values[m] for m in CONTROL},
                         audits=sum(x['audits'] for x in r['arms'].values())))
    mean={m:fmean(r['contrasts'][m] for r in rows) for m in CONTROL}
    seeds={s:{m:fmean(r['contrasts'][m] for r in rows if r['seed']==s) for m in CONTROL} for s in SEEDS}
    mothers={c:{m:fmean(r['contrasts'][m] for r in rows if r['case']==c) for m in CONTROL}
             for c in sorted({r['case'] for r in rows})}
    wins=sum(all(x>EPS for x in m.values()) for m in mothers.values())
    gate=min(mean.values())>EPS and all(min(x.values())>EPS for x in seeds.values()) and wins>=3
    return dict(status='PASS',gate=gate,means=mean,by_seed=seeds,by_mother=mothers,rows=rows,winning_mothers=wins,
                audits=sum(x['audits'] for x in rows),endpoints=3*len(rows))


def main(args):
    if read(args.parent_bank/'complete.json')['endpoints']!=20:
        raise ValueError('Complete 20-endpoint source matrix required')
    if args.lane is not None:
        work(args.parent_bank,args.output,args.lane)
        return
    load=core.psutil.cpu_percent(.7,percpu=True)
    available=core.psutil.virtual_memory().available
    if available<900*2**20 or any(load[c]>=80 for c in (3,5)):
        raise RuntimeError('The registered paired lanes are not available')
    args.output.mkdir(parents=True,exist_ok=False)
    write(args.output/'plan.json',dict(parent_bank=str(args.parent_bank),seeds=SEEDS,lanes=[3,5],cpu_load=load,
                                      available_memory=available,arms=ARMS))
    started=perf_counter()

    def launch(cpu):
        command=[sys.executable,'-B','-X','utf8',__file__,'--parent-bank',str(args.parent_bank),
                 '--output',str(args.output),'--lane',str(cpu)]
        with (args.output/f'cpu{cpu}.log').open('x',encoding='utf-8') as log:
            code=subprocess.run(command,stdout=log,stderr=subprocess.STDOUT).returncode
        (args.output/f'cpu{cpu}.exit').write_text(f'{code}\n',encoding='utf-8')
        if code:
            raise RuntimeError(f'Paired lane {cpu} exited {code}')

    with ThreadPoolExecutor(max_workers=2) as pool:
        list(pool.map(launch,(3,5)))
    summary=aggregate(args.output)
    summary['wall_s']=perf_counter()-started
    write(args.output/'summary.json',summary)
    print(summary['gate'],summary['means'],summary['by_seed'],flush=True)


if __name__=='__main__':
    p=argparse.ArgumentParser(description=__doc__)
    p.add_argument('--output',type=Path,required=True)
    p.add_argument('--parent-bank',type=Path,default=V2/'round88/actual01')
    p.add_argument('--lane',type=int)
    main(p.parse_args())
