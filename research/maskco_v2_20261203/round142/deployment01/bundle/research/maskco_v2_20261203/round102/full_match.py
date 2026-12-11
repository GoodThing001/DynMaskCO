"""Charge route-block matching inside the original full 60-second clock."""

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
sys.path[:0]=[str(V2/p) for p in ('round95','round99')]
from full_audit_gate import panel_for
from match_continue import (EPS, call_tail, chain_candidates, core, direct_candidate,
                            directed_edges, matching_bound, np, optimal_order, pack, proposals)
from gh_full import actual_online, cycles, enrollment, load_pinned_alns, run_arm

ARMS=('triple','chain_pair','matching_pair')
SEED=72453
CPUS=(3,5,7)


def jobs(smoke):
    all_cases=[('GH',c) for c in enrollment()]+[('XTW',c) for c,n,_ in core.schedule() if n==500]
    sample=[all_cases[0],all_cases[5]] if smoke else all_cases
    return [(*row,CPUS[k%len(CPUS)]) for k,row in enumerate(sample)]


def block(output,case,source,cpu,smoke,warm):
    panel=panel_for(source)
    task,initial,check=panel.task(case,500)
    if warm:
        t=perf_counter()
        load_pinned_alns()
        with core.operation_scope(task):
            opt=core.JitOptions(task)
            opt(task,((2,),),1)
            core.local_split_value(opt.nodes,opt.distances,opt.params,np.array([1,2],dtype=np.int32))
            for maker in (proposals,cycles):
                next(maker(task,initial,'tail_economic'),None)
            directed_edges(*pack(task,initial))
        warm_s=perf_counter()-t
    else:
        warm_s=0.
    index=[(s,c) for s,c,_ in jobs(False)].index((source,case))
    seconds,first,cut,pair_end,graph_span=(4.,2.,2.75,3.1,.3) if smoke else (60.,45.,56.,58.,.8)
    order=np.random.default_rng([72459,index]).permutation(ARMS).tolist()
    folder=output/f'{source}_{case}'
    folder.mkdir(parents=True,exist_ok=False)
    core.write(folder/'plan.json',dict(source=source,case=case,cpu=cpu,seed=SEED,order=order,warm_s=warm_s))
    for mode in order:
        telemetry={}

        def tail(task,parent,method,exact,start,deadline):
            state,hist,calls,late=call_tail(task,parent,exact,start,start+pair_end,proposals)
            cycle_cut=deadline if mode=='triple' else deadline-graph_span
            best,accepted,add,nlate=call_tail(task,state,exact,start,cycle_cut,cycles)
            calls+=add
            late+=nlate
            history=[*hist,*accepted]
            telemetry.update(pair_gain_U=state['U']-parent['U'],cycle_gain_U=best['U']-state['U'],
                             graph_parent_U=best['U'],graph_gain_U=0.,graph_s=0.,graph_candidates=0,
                             after_graph_U=0.)
            if mode=='triple':
                return best,history,calls,late
            opened=perf_counter()
            if opened<deadline:
                routes=tuple(map(tuple,best['routes']))
                candidate_parent=best['U']
                economic,distance=directed_edges(*pack(task,routes))
                np.fill_diagonal(economic,0.)
                if mode=='matching_pair':
                    variant,bound,_,_=optimal_order(economic)
                    selected=[(variant,bound)]
                else:
                    selected=[(v,matching_bound([float(economic[i,j]) for i,j in zip(v,v[1:])]))
                              for v in chain_candidates(economic,distance,index)]
                for variant,bound in selected:
                    if perf_counter()>=deadline:
                        break
                    proposal=direct_candidate(task,routes,variant,bound,exact,candidate_parent)
                    tick=perf_counter()
                    calls+=1
                    telemetry['graph_candidates']+=1
                    if tick>deadline:
                        late+=1
                        break
                    if proposal['strict_U']>best['U']+EPS:
                        best=dict(U=proposal['strict_U'],routes=proposal['routes'],global_elapsed_s=tick-start,
                                  origin=mode)
                        history.append(best)
                telemetry['graph_s']=perf_counter()-opened
                telemetry['graph_gain_U']=best['U']-candidate_parent
            last,repairs,num,count=call_tail(task,best,exact,start,deadline,proposals)
            telemetry['after_graph_U']=last['U']-best['U']
            return last,history+repairs,calls+num,late+count

        with patch.object(actual_online,'tail',tail):
            r=run_arm(panel,(case,500,cpu),'alns45_bound_tail',initial,check['net_benefit_U'],seconds,first,cut)
        r.update(mode=mode,source=source,graph_telemetry=telemetry)
        core.write(folder/f'{mode}.json',r)
        print(source,case,mode,r['U'],telemetry,flush=True)
    core.write(folder/'complete.json',dict(status='COMPLETE',endpoints=len(ARMS)))


def aggregate(output,work,smoke):
    rows=[]
    for source,case,cpu in work:
        root=output/f'{source}_{case}'
        if core.read(root/'complete.json')['endpoints']!=len(ARMS):
            raise ValueError('Some matched arms are incomplete')
        panel=panel_for(source)
        arms={m:core.read(root/f'{m}.json') for m in ARMS}
        audits=0
        for mode,row in arms.items():
            if (row['source'],row['case'],row['logical_cpus'],row['seed'],row['mode'],row['seconds'])!=(
                    source,case,[cpu],SEED,mode,4. if smoke else 60.):
                raise ValueError('Full paired record differs from the predeclared arm')
            audits+=3+actual_online.audit_record(panel,row)['accepted_states']
        m=arms['matching_pair']
        rows.append(dict(case=case,source=source,cpu=cpu,audits=audits,U={k:r['U'] for k,r in arms.items()},
            differences={k:m['U']-arms[k]['U'] for k in ARMS[:2]},
            handoff_differences={k:m['handoff']['U']-arms[k]['handoff']['U'] for k in ARMS[:2]},
            same_single={k:m['single_terminal']['routes']==arms[k]['single_terminal']['routes'] for k in ARMS[:2]},
            telemetry={k:r['graph_telemetry'] for k,r in arms.items()}))
    metrics={}
    for source in ('GH','XTW'):
        group=[r for r in rows if r['source']==source]
        metrics[source]=dict(means={k:fmean(r['differences'][k] for r in group) for k in ARMS[:2]},
            wins_both=sum(all(v>EPS for v in r['differences'].values()) for r in group))
    gate=not smoke and min(metrics['GH']['means'].values())>EPS and metrics['GH']['wins_both']>=3
    return dict(status='PASS',gate=gate,endpoints=len(rows)*len(ARMS),audits=sum(r['audits'] for r in rows),
                metrics=metrics,rows=rows)


def main(args):
    work=jobs(args.smoke)
    lanes=sorted({cpu for _,_,cpu in work})
    if args.lane is not None:
        core.psutil.Process().cpu_affinity([args.lane])
        core.SEED=core.staged.SEED=SEED
        for i,(source,case,cpu) in enumerate(j for j in work if j[2]==args.lane):
            block(args.output,case,source,cpu,args.smoke,i==0)
        return
    load=core.psutil.cpu_percent(.7,percpu=True)
    memory=core.psutil.virtual_memory().available
    if memory<1500*2**20 or any(load[c]>=75 for c in lanes):
        raise RuntimeError('The registered physical cores or memory are unavailable')
    args.output.mkdir(parents=True,exist_ok=False)
    started=perf_counter()
    core.write(args.output/'plan.json',dict(jobs=work,arms=ARMS,pid=os.getpid(),seed=SEED,load=load,memory=memory,smoke=args.smoke))

    def launch(cpu):
        cmd=[sys.executable,'-B','-X','utf8',__file__,'--output',str(args.output),'--lane',str(cpu)]
        if args.smoke:
            cmd.append('--smoke')
        with (args.output/f'cpu{cpu}.log').open('x',encoding='utf-8') as log:
            code=subprocess.run(cmd,stdout=log,stderr=subprocess.STDOUT).returncode
        (args.output/f'cpu{cpu}.exit').write_text(f'{code}\n',encoding='utf-8')
        if code:
            raise RuntimeError(f'Round 102 lane {cpu} exited {code}')

    with ThreadPoolExecutor(max_workers=len(lanes)) as pool:
        list(pool.map(launch,lanes))
    result=aggregate(args.output,work,args.smoke)
    core.write(args.output/'summary.json',result)
    core.write(args.output/'complete.json',dict(status='COMPLETE',endpoints=result['endpoints'],wall_s=perf_counter()-started))
    print(result['gate'],result['metrics'],flush=True)


if __name__=='__main__':
    p=argparse.ArgumentParser(description=__doc__)
    p.add_argument('--output',type=Path,required=True)
    p.add_argument('--smoke',action='store_true')
    p.add_argument('--lane',type=int)
    main(p.parse_args())
