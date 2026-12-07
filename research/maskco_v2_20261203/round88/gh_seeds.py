"""Repeat the GH500 full-clock pair/triple comparison on two frozen new seeds."""

import argparse
from concurrent.futures import ThreadPoolExecutor
import os
from pathlib import Path
from statistics import fmean
import subprocess
import sys
from time import perf_counter
from unittest.mock import patch

HERE=Path(__file__).resolve().parent
V2=HERE.parent
sys.path.insert(0,str(V2/'round81'))
import gh_full as source
from gh_full import GHPanel, actual_online, core, cycles, enrollment, load_pinned_alns, np, proposals

SEEDS=(72318,72320)
CPUS=(3,5,7)
ARMS=('pair','cycle')
EPS=1e-6


def schedule(smoke):
    cells=[(case,seed) for seed in SEEDS for case in enrollment()]
    return [(case,seed,CPUS[i%len(CPUS)]) for i,(case,seed) in enumerate(cells)][:1 if smoke else len(cells)]


def lane(output,cpu,smoke):
    core.psutil.Process().cpu_affinity([cpu])
    jobs=[(c,s) for c,s,p in schedule(smoke) if p==cpu]
    panel=GHPanel(V2/'round79/admission01')
    started=perf_counter()
    load_pinned_alns()
    task,initial,_=panel.task(jobs[0][0],500)
    with core.operation_scope(task):
        option=core.JitOptions(task)
        option(task,((2,),),1)
        core.local_split_value(option.nodes,option.distances,option.params,np.asarray([1,2],dtype=np.int32))
        for generator in (proposals,cycles):
            next(generator(task,initial,'tail_economic'),None)
    warm=perf_counter()-started
    with patch.object(source,'ARMS',ARMS):
        for index,(case,seed) in enumerate(jobs):
            core.SEED=core.staged.SEED=seed
            with patch.object(source,'SEED',seed):
                source.block(panel,case,cpu,output/f'{case}_{seed}',smoke,warm if index==0 else 0.)


def summarize(output,jobs,smoke):
    panel=GHPanel(V2/'round79/admission01')
    rows=[]
    audits=0
    for case,seed,cpu in jobs:
        folder=output/f'{case}_{seed}'
        block=core.read(folder/'complete.json')
        if block!=dict(status='COMPLETE',endpoints=2):
            raise ValueError('Missing completed matched block')
        pair,cycle=(core.read(folder/f'{m}.json') for m in ARMS)
        for mode,arm in zip(ARMS,(pair,cycle)):
            if (arm['case'],arm['seed'],arm['logical_cpus'],arm['mode'],arm['seconds'])!=(case,seed,[cpu],mode,4. if smoke else 60.):
                raise ValueError('Matched block differs from the preregistered source, seed, CPU or cutoff')
            audits+=3+actual_online.audit_record(panel,arm)['accepted_states']
        rows.append(dict(case=case,seed=seed,delta_U=cycle['U']-pair['U'],
            handoff_delta_U=cycle['handoff']['U']-pair['handoff']['U'],
            single_delta_U=cycle['single_terminal']['U']-pair['single_terminal']['U'],
            same_single_routes=cycle['single_terminal']['routes']==pair['single_terminal']['routes'],
            cycle_own_U=cycle['tail_telemetry']['cycle_gain_U'],
            last_selected_s=max(pair['selected_s'],cycle['selected_s']),
            last_return_s=max(pair['search_finished_s'],cycle['search_finished_s'])))
    mothers={c:fmean(r['delta_U'] for r in rows if r['case']==c) for c in sorted({r['case'] for r in rows})}
    by_seed={s:fmean(r['delta_U'] for r in rows if r['seed']==s) for s in sorted({r['seed'] for r in rows})}
    mean=fmean(mothers.values())
    same=[r['delta_U'] for r in rows if r['same_single_routes']]
    gate=not smoke and mean>EPS and all(d>EPS for d in by_seed.values()) and sum(d>EPS for d in mothers.values())>=3
    return dict(status='PASS',gate=gate,endpoints=2*len(rows),audits=audits,mean_U=mean,
                by_seed=by_seed,by_mother=mothers,rows=rows,
                wins=sum(r['delta_U']>EPS for r in rows),ties=sum(abs(r['delta_U'])<=EPS for r in rows),
                same_parent_count=len(same),same_parent_mean_U=fmean(same) if same else None)


def run(output,smoke):
    jobs=schedule(smoke)
    selected=sorted({cpu for _,_,cpu in jobs})
    load=core.psutil.cpu_percent(.8,percpu=True)
    available=core.psutil.virtual_memory().available
    allowed=core.psutil.Process().cpu_affinity()
    if available<1400*2**20 or any(cpu not in allowed or load[cpu]>=75 for cpu in selected):
        raise RuntimeError('Live CPU or memory does not admit the registered lanes')
    output.mkdir(parents=True,exist_ok=False)
    started=perf_counter()
    core.write(output/'plan.json',dict(jobs=jobs,pid=os.getpid(),arms=ARMS,
        memory_bytes=available,load=load,smoke=smoke))

    def launch(cpu):
        command=[sys.executable,'-B','-X','utf8',__file__,'--output',str(output),'--lane',str(cpu)]
        if smoke:
            command.append('--smoke')
        with (output/f'cpu{cpu}.log').open('x',encoding='utf-8') as log:
            code=subprocess.run(command,stdout=log,stderr=subprocess.STDOUT).returncode
        (output/f'cpu{cpu}.exit').write_text(f'{code}\n',encoding='utf-8')
        if code:
            raise RuntimeError(f'Lane CPU {cpu} exited {code}')

    with ThreadPoolExecutor(max_workers=len(selected)) as pool:
        list(pool.map(launch,selected))
    report=summarize(output,jobs,smoke)
    core.write(output/'summary.json',report)
    core.write(output/'complete.json',dict(status='COMPLETE',endpoints=report['endpoints'],wall_s=perf_counter()-started))
    print(report['gate'], report['mean_U'], report['by_seed'], flush=True)


if __name__=='__main__':
    parser=argparse.ArgumentParser(description=__doc__)
    parser.add_argument('--output',type=Path,required=True)
    parser.add_argument('--lane',type=int)
    parser.add_argument('--smoke',action='store_true')
    args=parser.parse_args()
    if args.lane is None:
        run(args.output,args.smoke)
    else:
        lane(args.output,args.lane,args.smoke)
