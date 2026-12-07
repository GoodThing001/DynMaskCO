"""Rerun the actual ALNS trajectory with paired pair-tail and cycle-tail suffixes."""

import argparse
from concurrent.futures import ThreadPoolExecutor
import os
from pathlib import Path
from statistics import fmean
import subprocess
import sys
from time import perf_counter
from unittest.mock import patch

HERE = Path(__file__).resolve().parent
V2 = HERE.parent
sys.path[:0] = [str(V2/folder) for folder in ('round53','round67')]
from actual_online import audit_record, core, load_pinned_alns, np, run_arm
import actual_online
from paired_cycles import cycles, online_tail, proposals

SEEDS = (72318,72319,72320)
MODES = ('pair','cycle')


def schedule(smoke):
    mothers = [case for case,size,_ in core.schedule() if size==500]
    jobs = [(case,seed,(5,7)[(i+j)%2]) for i,case in enumerate(mothers) for j,seed in enumerate(SEEDS)]
    jobs.sort(key=lambda row:SEEDS.index(row[1]))
    return jobs[:1] if smoke else jobs


def call_tail(task,parent,exact,start,end,frontier):
    with patch.object(online_tail,'proposals',frontier):
        best,history,calls,late = online_tail.tail(task,parent,'tail_economic',exact,start,end)
    return best,history,calls,late


def block(case,seed,cpu,output,smoke):
    core.psutil.Process().cpu_affinity([cpu])
    core.SEED=seed
    core.staged.SEED=seed
    panel=core.ExposedP10()
    task,initial,audit=panel.task(case,500)
    warm=perf_counter()
    load_pinned_alns()
    core.JitOptions(task)(task,((2,),),1)
    options=core.JitOptions(task)
    core.local_split_value(options.nodes,options.distances,options.params,np.asarray([1,2],dtype=np.int32))
    with core.operation_scope(task):
        for frontier in (proposals,cycles):
            next(frontier(task,initial,'tail_economic'),None)
    warm_s=perf_counter()-warm
    seconds,first,cut,cycle_time=(4.,2.,2.75,.5) if smoke else (60.,45.,56.,2.)
    index=schedule(False).index((case,seed,cpu))
    order=np.random.default_rng([72397,index]).permutation(MODES).tolist()
    output.mkdir(parents=True,exist_ok=False)
    core.write(output/'plan.json',dict(case=case,seed=seed,cpu=cpu,order=order,seconds=seconds,
               first=first,cut=cut,cycle_time=cycle_time,warm_s=warm_s,pid=os.getpid()))
    for mode in order:
        telemetry={}

        def tail(task,parent,method,exact,start,end):
            first_end=end-cycle_time if mode=='cycle' else end
            handoff,history,calls,late=call_tail(task,parent,exact,start,first_end,proposals)
            telemetry.update(pair_gain_U=handoff['U']-parent['U'],pair_calls=calls,pair_late=late,pair_end_s=perf_counter()-start)
            if mode=='pair':
                return handoff,history,calls,late
            best,added,last_calls,last_late=call_tail(task,handoff,exact,start,end,cycles)
            telemetry.update(cycle_gain_U=best['U']-handoff['U'],cycle_calls=last_calls,cycle_late=last_late)
            return best,history+added,calls+last_calls,late+last_late

        with patch.object(actual_online,'tail',tail):
            row=run_arm(panel,(case,500,cpu),'alns45_bound_tail',initial,audit['net_benefit_U'],seconds,first,cut)
        row.update(mode=mode,telemetry=telemetry)
        core.write(output/f'{mode}.json',row)
        print(case,seed,mode,row['U'],telemetry,flush=True)
    core.write(output/'complete.json',dict(status='COMPLETE',endpoints=2,smoke=smoke))


def worker(output,job,smoke):
    case,seed,cpu=job
    key=f'{case}_{seed}'
    command=[sys.executable,'-B','-X','utf8',__file__,'--block',case,str(seed),str(cpu),'--output',str(output/key)]
    if smoke:
        command.append('--smoke')
    with (output/f'{key}.log').open('x',encoding='utf-8') as stream:
        exit_code=subprocess.run(command,stdout=stream,stderr=subprocess.STDOUT).returncode
    (output/f'{key}.exit').write_text(f'{exit_code}\n',encoding='utf-8')
    if exit_code:
        raise RuntimeError(f'Block {key} exited {exit_code}')


def summarize(output,jobs,smoke):
    panel=core.ExposedP10()
    rows=[]
    audits=0
    for case,seed,cpu in jobs:
        path=output/f'{case}_{seed}'
        if core.read(path/'complete.json')!=dict(status='COMPLETE',endpoints=2,smoke=smoke):
            raise ValueError('Expected both same-clock endpoints')
        group={mode:core.read(path/f'{mode}.json') for mode in MODES}
        seconds=4. if smoke else 60.
        for mode,result in group.items():
            if (result['case'],result['N'],result['seed'],result['logical_cpus'],result['seconds'],result['mode'])!=(
                    case,500,seed,[cpu],seconds,mode):
                raise ValueError('Pair seed or scheduled core differs')
            audits+=audit_record(panel,result)['accepted_states']+3
        old,new=(group[mode] for mode in MODES)
        rows.append(dict(case=case,seed=seed,U_pair=old['U'],U_cycle=new['U'],
            full_gain_U=new['U']-old['U'],handoff_delta_U=new['handoff']['U']-old['handoff']['U'],
            single_delta_U=new['single_terminal']['U']-old['single_terminal']['U'],
            cycle_gain_U=new['telemetry']['cycle_gain_U'],pair_calls=old['tail_calls'],
            new_pair_calls=new['telemetry']['pair_calls'],cycle_calls=new['telemetry']['cycle_calls']))
    means={case:fmean(r['full_gain_U'] for r in rows if r['case']==case) for case in sorted({r['case'] for r in rows})}
    average=fmean(means.values())
    report=dict(status='PASS',endpoints=len(rows)*2,source_audits=audits,cases=means,mean_gain_U=average,
                gate=len(means)==3 and average>1e-6 and sum(d>1e-6 for d in means.values())>=2,rows=rows)
    core.write(output/'summary.json',report)
    return report


def batch(output,smoke):
    output.mkdir(parents=True,exist_ok=False)
    jobs=schedule(smoke)
    resources=core.resources(output)
    started=perf_counter()
    core.write(output/'plan.json',dict(pid=os.getpid(),jobs=jobs,resources=resources,smoke=smoke,modes=MODES))

    def lane(cpu):
        for job in jobs:
            if job[2]==cpu:
                worker(output,job,smoke)

    with ThreadPoolExecutor(max_workers=2) as pool:
        list(pool.map(lane,sorted({job[2] for job in jobs})))
    report=summarize(output,jobs,smoke)
    core.write(output/'complete.json',dict(status='COMPLETE',endpoints=report['endpoints'],wall_s=perf_counter()-started))
    print(report['mean_gain_U'],report['gate'],flush=True)


if __name__=='__main__':
    parser=argparse.ArgumentParser(description=__doc__)
    parser.add_argument('--output',type=Path,required=True)
    parser.add_argument('--smoke',action='store_true')
    parser.add_argument('--block',nargs=3)
    args=parser.parse_args()
    if args.block:
        case,seed,cpu=args.block
        block(case,int(seed),int(cpu),args.output,args.smoke)
    else:
        batch(args.output,args.smoke)
