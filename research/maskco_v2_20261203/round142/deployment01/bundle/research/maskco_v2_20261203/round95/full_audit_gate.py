"""Compare exact tail acceptance with full and selective independent auditing."""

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
sys.path[:0]=[str(V2/p) for p in ('round94','round73','round81')]
from accept_audit import SplitEvaluator,core,cycles,np,search
from freight_full import FreightPanel, development_entries
from gh_full import GHPanel, actual_online, load_pinned_alns, proposals, run_arm

ARMS=('all_audit','selective')
SEED=72319
LANES=(3,5,7)
EPS=1e-6


def jobs(smoke):
    freight=[case for country in ('BE','NL') for case in sorted(
        k for k,v in development_entries().items() if v['country']==country)[:2]]
    xtw=[case for case,size,_ in core.schedule() if size==500]
    gh=[f'gh_{family}_6_1_p100' for family in ('c1','r1','rc1')]
    panel=[('VRPPDL',case,200) for case in freight]+[('XTW',case,500) for case in xtw]+[('GH',case,500) for case in gh]
    selected=[panel[0],panel[4]] if smoke else panel
    return [(*cell,LANES[i%len(LANES)]) for i,cell in enumerate(selected)]


def panel_for(source):
    if source=='VRPPDL':
        return FreightPanel(V2/'round70/admission01')
    if source=='GH':
        return GHPanel(V2/'round79/admission01')
    return core.ExposedP10()


def block(output,job,smoke,warm):
    source,case,size,cpu=job
    panel=panel_for(source)
    task,initial,check=panel.task(case,size)
    if warm:
        t=perf_counter()
        load_pinned_alns()
        with core.operation_scope(task):
            kernel=core.JitOptions(task)
            kernel(task,((2,),),1)
            core.local_split_value(kernel.nodes,kernel.distances,kernel.params,np.asarray([1,2],dtype=np.int32))
            for frontier in (proposals,cycles):
                next(frontier(task,initial,'tail_economic'),None)
        warm_s=perf_counter()-t
    else:
        warm_s=0.
    seconds,first,cut,final=(4.,2.,2.75,.5) if smoke else (60.,45.,56.,2.)
    index=[entry[:3] for entry in jobs(False)].index(job[:3])
    order=np.random.default_rng([72447,index]).permutation(ARMS).tolist()
    target=output/f'{source}_{case}'
    target.mkdir(parents=True,exist_ok=False)
    core.write(target/'plan.json',dict(source=source,case=case,cpu=cpu,seed=SEED,order=order,warm_s=warm_s))
    for mode in order:
        stages=[]

        def tail(task,parent,method,exact,started,deadline):
            inner=SplitEvaluator(task)
            frontiers=((proposals,deadline-final),(cycles,deadline)) if size==500 else ((proposals,deadline),)
            state=parent
            history=[]
            for frontier,cutoff in frontiers:
                last_calls,last_audits=inner.calls,inner.audits
                result=search(task,state,mode=='selective',started,cutoff,frontier,inner)
                stages.append(dict(gain_U=result['gain_U'],calls=result['calls']-last_calls,
                                   audits=result['audits']-last_audits,late=result['late']))
                history.extend(result['history'])
                state=result['best']
            return state,history,inner.calls,sum(r['late'] for r in stages)

        with patch.object(actual_online,'tail',tail):
            result=run_arm(panel,(case,size,cpu),'alns45_bound_tail',initial,check['net_benefit_U'],seconds,first,cut)
        result.update(mode=mode,source=source,tail_stages=stages)
        core.write(target/f'{mode}.json',result)
        print(source,case,mode,result['U'],stages,flush=True)
    core.write(target/'complete.json',dict(status='COMPLETE',endpoints=2))


def aggregate(output,work,smoke):
    rows=[]
    for source,case,size,cpu in work:
        folder=output/f'{source}_{case}'
        if core.read(folder/'complete.json')['endpoints']!=2:
            raise ValueError('Both complete strict paired endpoints are required')
        pair={m:core.read(folder/f'{m}.json') for m in ARMS}
        panel=panel_for(source)
        verified=0
        for mode,r in pair.items():
            if (r['source'],r['case'],r['N'],r['seed'],r['logical_cpus'],r['mode'],r['seconds'])!=(
                    source,case,size,SEED,[cpu],mode,4. if smoke else 60.):
                raise ValueError('Endpoint differs from the same-clock design')
            verified+=3+actual_online.audit_record(panel,r)['accepted_states']
        old,new=(pair[m] for m in ARMS)
        rows.append(dict(source=source,case=case,N=size,delta_U=new['U']-old['U'],
            handoff_U=new['handoff']['U']-old['handoff']['U'],
            single_U=new['single_terminal']['U']-old['single_terminal']['U'],
            same_single=new['single_terminal']['routes']==old['single_terminal']['routes'],
            tail_U=new['tail_gain_U']-old['tail_gain_U'],verified=verified,
            latest_selected_s=max(r['selected_s'] for r in pair.values()),
            latest_return_s=max(r['search_finished_s'] for r in pair.values()),
            counts={m:{k:sum(x[k] for x in p['tail_stages']) for k in ('calls','audits','late')}
                    for m,p in pair.items()}))
    metrics=('delta_U','handoff_U','single_U','tail_U')
    groups={'ALL':rows}
    groups.update({s:[r for r in rows if r['source']==s] for s in sorted({r['source'] for r in rows})})
    groups.update({str(n):[r for r in rows if r['N']==n] for n in sorted({r['N'] for r in rows})})
    means={s:{m:fmean(r[m] for r in group) for m in metrics} for s,group in groups.items()}
    counts={m:{k:sum(r['counts'][m][k] for r in rows) for k in ('calls','audits','late')} for m in ARMS}
    reduction=1-counts['selective']['audits']/max(1,counts['all_audit']['audits'])
    wins=sum(r['delta_U']>EPS for r in rows)
    admits=not smoke and reduction>=.30 and all(means[n]['tail_U']>=-EPS for n in ('200','500'))
    quality=not smoke and wins>=5 and all(means[n]['delta_U']>=-EPS for n in ('200','500'))
    return dict(status='PASS',endpoints=2*len(rows),work_gate=admits,quality_gate=quality,means=means,
                counts=counts,audit_reduction=reduction,wins=wins,losses=sum(r['delta_U'] < -EPS for r in rows),
                audits=sum(r['verified'] for r in rows),rows=rows)


def run(args):
    work=jobs(args.smoke)
    lanes=sorted({j[-1] for j in work})
    if args.lane is not None:
        core.psutil.Process().cpu_affinity([args.lane])
        core.SEED=core.staged.SEED=SEED
        for i,job in enumerate(j for j in work if j[-1]==args.lane):
            block(args.output,job,args.smoke,i==0)
        return
    load=core.psutil.cpu_percent(.7,percpu=True)
    memory=core.psutil.virtual_memory().available
    if memory<1500*2**20 or any(load[c]>=75 for c in lanes):
        raise RuntimeError('The registered lanes are not available')
    args.output.mkdir(parents=True,exist_ok=False)
    started=perf_counter()
    core.write(args.output/'plan.json',dict(jobs=work,pid=os.getpid(),arms=ARMS,cpu_load=load,available_memory=memory,smoke=args.smoke))

    def launch(cpu):
        command=[sys.executable,'-B','-X','utf8',__file__,'--output',str(args.output),'--lane',str(cpu)]
        if args.smoke:
            command.append('--smoke')
        with (args.output/f'cpu{cpu}.log').open('x',encoding='utf-8') as log:
            code=subprocess.run(command,stdout=log,stderr=subprocess.STDOUT).returncode
        (args.output/f'cpu{cpu}.exit').write_text(f'{code}\n',encoding='utf-8')
        if code:
            raise RuntimeError(f'Paired lane {cpu} exited {code}')

    with ThreadPoolExecutor(max_workers=len(lanes)) as pool:
        list(pool.map(launch,lanes))
    summary=aggregate(args.output,work,args.smoke)
    core.write(args.output/'summary.json',summary)
    core.write(args.output/'complete.json',dict(status='COMPLETE',endpoints=summary['endpoints'],wall_s=perf_counter()-started))
    print(summary['work_gate'],summary['quality_gate'],summary['means'],flush=True)


if __name__=='__main__':
    p=argparse.ArgumentParser(description=__doc__)
    p.add_argument('--output',type=Path,required=True)
    p.add_argument('--smoke',action='store_true')
    p.add_argument('--lane',type=int)
    run(p.parse_args())
