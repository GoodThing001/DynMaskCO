"""Run actual ALNS prefixes and strict refinements within one absolute clock."""

import argparse
from concurrent.futures import ThreadPoolExecutor
import os
from pathlib import Path
from statistics import fmean
import subprocess
import sys
from time import perf_counter
from unittest.mock import patch

for name in ('OMP_NUM_THREADS','OPENBLAS_NUM_THREADS','MKL_NUM_THREADS'):
    os.environ[name]='1'
HERE=Path(__file__).resolve().parent
V2=HERE.parent
sys.path[:0]=[str(V2/'round50'),str(V2/'round14')]
from online_tail import core,new_exact,tail,local_scores,np,EPS
from staged_size import search_for_size,load_pinned_alns

ARMS=('alns60','alns45_bound','alns45_bound_tail')


def jobs(smoke=False):
    work=core.schedule()
    return [job for job in work if not smoke or job[0] in tuple(dict.fromkeys(j[0] for j in work))[:2]]


def run_arm(panel,job,arm,initial,initial_U,seconds,first,cut):
    case,size,cpu=job
    outside=perf_counter()
    task,common,audit=panel.task(case,size)
    if common!=initial or abs(audit['net_benefit_U']-initial_U)>EPS:
        raise ValueError('Registered common initialization differs')
    insertion=core.JitOptions(task)
    generator=core.SparseNeighborhood(task,core.SEED) if arm!='alns60' else None
    exact=new_exact()
    configured=search_for_size(size)
    setup_s=perf_counter()-outside
    phase_cap=seconds if arm=='alns60' else first
    started=perf_counter()
    with patch.object(core.staged.jit_alns,'search_scope',lambda case:core.operation_scope(task)):
        phase=core.staged.alns_phase(task,initial,insertion,configured,started+phase_cap,started)
    if not phase['history'] or not phase['selected_incumbent_in_budget'] or phase['failure']:
        raise ValueError('Actual ALNS did not return a valid in-budget incumbent')
    end=phase['history'][-1]
    handoff=dict(U=end['score']['net_benefit_U'],routes=end['routes'],global_elapsed_s=end['global_elapsed_s'])
    if not 0<=handoff['global_elapsed_s']<=phase_cap or not phase['iterations']:
        raise ValueError('Actual ALNS clock or iterations differ')
    selected=handoff
    suffix=None
    tail_history=[]
    tail_calls=late=0
    if arm!='alns60':
        deadline=started+(cut if arm.endswith('tail') else seconds)
        with core.operation_scope(task),patch.object(core.state_search,'neighborhood',generator), \
             patch.object(core.staged,'StateCandidates',core.PartitionCandidates),patch.object(core.staged,'exact',exact):
            suffix=core.staged.refine(task,tuple(map(tuple,handoff['routes'])),handoff['U'],None,
                                      'hybrid',started,deadline)
            if suffix['started_global_s']+EPS<phase['global_elapsed_s']:
                raise ValueError('Suffix preceded actual ALNS return')
            selected=suffix['history'][-1] if suffix['history'] else handoff
            single_terminal=dict(selected)
            if arm.endswith('tail'):
                selected,tail_history,tail_calls,late=tail(task,selected,'tail_economic',exact,started,started+seconds)
    else:
        single_terminal=dict(selected)
    finished=perf_counter()-started
    row=dict(case=case,N=size,identity=task.identity(),seed=core.SEED,logical_cpus=[cpu],arm=arm,
        seconds=seconds,first_seconds=phase_cap,single_cut_s=cut if arm.endswith('tail') else seconds,
        initial_routes=initial,initial_U=initial_U,setup_outside_clock_s=setup_s,
        static_sparse_setup_s=None if generator is None else generator.setup_s,
        clock_origin_perf_counter=started,deadline_perf_counter=started+seconds,search_finished_s=finished,
        actual_alns_rerun=True,phase_one=phase,handoff=handoff,suffix=suffix,single_terminal=single_terminal,
        tail_history=tail_history,tail_calls=tail_calls,late_tail_calls=late,U=selected['U'],
        routes=selected['routes'],selected_s=selected['global_elapsed_s'],
        single_gain_U=single_terminal['U']-handoff['U'],tail_gain_U=selected['U']-single_terminal['U'])
    audit_record(panel,row)
    return row


def audit_record(panel,row):
    task,initial,audit=panel.task(row['case'],row['N'])
    if row['identity']!=task.identity() or tuple(map(tuple,row['initial_routes']))!=initial \
       or abs(row['initial_U']-audit['net_benefit_U'])>EPS or not row['actual_alns_rerun']:
        raise ValueError('Saved actual run source or initializer differs')
    timeline=[]
    for event in row['phase_one']['history']:
        timeline.append(dict(routes=event['routes'],U=event['score']['net_benefit_U'],global_elapsed_s=event['global_elapsed_s']))
    phase_count=len(timeline)
    last=row['phase_one']['history'][-1]
    if (row['handoff']['routes'],row['handoff']['U'],row['handoff']['global_elapsed_s'])!= \
       (last['routes'],last['score']['net_benefit_U'],last['global_elapsed_s']):
        raise ValueError('Handoff differs from actual ALNS selected incumbent')
    if abs(row['deadline_perf_counter']-row['clock_origin_perf_counter']-row['seconds'])>1e-8:
        raise ValueError('Actual absolute deadline differs')
    if row['suffix'] is not None:
        if row['suffix']['started_global_s']+EPS<row['phase_one']['global_elapsed_s'] \
           or any(e['global_elapsed_s']>row['single_cut_s'] for e in row['suffix']['history']):
            raise ValueError('Saved suffix clock preceded actual prefix or missed its cutoff')
        timeline.extend(row['suffix']['history'])
    timeline.extend(row['tail_history'])
    maximum=0.
    for index,event in enumerate(timeline):
        value=task.evaluate(event['routes'],audit=True)['net_benefit_U']
        maximum=max(maximum,abs(value-event['U']))
        limit=row['first_seconds'] if index<phase_count else row['seconds']
        if maximum>EPS or not 0<=event['global_elapsed_s']<=limit:
            raise ValueError('Saved accepted history failed independent strict clock audit')
    if not timeline or abs(timeline[0]['U']-row['initial_U'])>EPS:
        raise ValueError('Actual common initial is absent from trajectory')
    for before,after in zip(timeline,timeline[1:]):
        if after['global_elapsed_s']<before['global_elapsed_s'] or after['U']<=before['U']:
            raise ValueError('Combined actual history is not monotone')
    for event in (row['handoff'],row['single_terminal'],dict(U=row['U'],routes=row['routes'],global_elapsed_s=row['selected_s'])):
        value=task.evaluate(event['routes'],audit=True)['net_benefit_U']
        maximum=max(maximum,abs(value-event['U']))
        if maximum>EPS or not 0<=event['global_elapsed_s']<=row['seconds']:
            raise ValueError('Independent terminal or handoff audit differs')
    if timeline[-1]['routes']!=row['routes'] or abs(timeline[-1]['U']-row['U'])>EPS:
        raise ValueError('Saved selected terminal differs from accepted trajectory')
    return dict(accepted_states=len(timeline),max_error_U=maximum)


def block(job,output,smoke=False):
    core.psutil.Process().cpu_affinity([job[2]])
    panel=core.ExposedP10()
    task,initial,audit=panel.task(job[0],job[1])
    warm_start=perf_counter()
    load_pinned_alns()
    warm=core.JitOptions(task)
    warm(task,((2,),),1)
    core.local_split_value(warm.nodes,warm.distances,warm.params,np.asarray([1,2],dtype=np.int32))
    local_scores(warm.nodes,warm.distances,warm.params,np.asarray([1,2,3,4],dtype=np.int32),
        np.asarray([[0,1,1,1]],dtype=np.int32),np.asarray([0,2,4],dtype=np.int32),np.zeros(2))
    warm_s=perf_counter()-warm_start
    seconds,first,cut=(4.,2.,3.) if smoke else (60.,45.,56.)
    core.staged.SEED=core.SEED
    index=next(i for i,j in enumerate(core.schedule()) if j[:2]==job[:2])
    order=np.random.default_rng(72380+index).permutation(ARMS).tolist()
    output.mkdir(parents=True,exist_ok=False)
    core.write(output/'plan.json',dict(job=job,arms=order,seed=core.SEED,smoke=smoke,
        seconds=seconds,first=first,cut=cut,jit_warm_s=warm_s,pid=os.getpid(),
        identity=task.identity(),initial_routes=initial,initial_U=audit['net_benefit_U']))
    for arm in order:
        row=run_arm(panel,job,arm,initial,audit['net_benefit_U'],seconds,first,cut)
        core.write(output/f'{arm}.json',row)
        print(job[0],job[1],arm,row['U'],row['single_gain_U'],row['tail_gain_U'],flush=True)
    core.write(output/'complete.json',dict(status='COMPLETE',endpoints=3,smoke=smoke))


def summarize(output,smoke=False):
    panel=core.ExposedP10()
    rows=[]
    audits=0
    for job in jobs(smoke):
        folder=output/core.key(*job[:2])
        receipt=core.read(folder/'complete.json')
        if receipt!=dict(status='COMPLETE',endpoints=3,smoke=smoke):
            raise ValueError('Expected completed actual block')
        for arm in ARMS:
            row=core.read(folder/f'{arm}.json')
            expected_cpu=core.read(folder/'plan.json')['job'][2] if smoke else job[2]
            if (row['case'],row['N'],row['logical_cpus'],row['arm'],row['seed'],row['seconds'])!= \
               (job[0],job[1],[expected_cpu],arm,core.SEED,4. if smoke else 60.):
                raise ValueError('Matched actual run contract differs')
            check=audit_record(panel,row)
            audits+=check['accepted_states']+3
            rows.append({k:row[k] for k in ('case','N','arm','U','selected_s','search_finished_s','single_gain_U','tail_gain_U')})
            rows[-1].update(handoff_U=row['handoff']['U'],alns_iterations=row['phase_one']['iterations'],
                alns_accepts=len(row['phase_one']['history'])-1,
                alns_return_s=row['phase_one']['global_elapsed_s'],single_calls=0 if row['suffix'] is None else row['suffix']['calls']['candidate_calls'],
                single_accepts=0 if row['suffix'] is None else len(row['suffix']['history']),
                late_single_calls=0 if row['suffix'] is None else row['suffix']['calls']['late_calls'],
                tail_calls=row['tail_calls'],tail_accepts=len(row['tail_history']),late_tail_calls=row['late_tail_calls'])
    contrasts=[]
    for case,size,cpu in jobs(smoke):
        selected={r['arm']:r for r in rows if (r['case'],r['N'])==(case,size)}
        base,bound,tailrow=(selected[a] for a in ARMS)
        contrasts.append(dict(case=case,N=size,bound_minus_alns_U=bound['U']-base['U'],
            tail_minus_alns_U=tailrow['U']-base['U'],tail_minus_bound_U=tailrow['U']-bound['U'],
            tail_handoff_minus_bound_U=tailrow['handoff_U']-bound['handoff_U']))
    report=dict(status='PASS',smoke=smoke,endpoints=len(rows),source_audits=audits,rows=rows,contrasts=contrasts,
        means={size:{k:fmean(r[k] for r in contrasts if r['N']==size) for k in
              ('bound_minus_alns_U','tail_minus_alns_U','tail_minus_bound_U','tail_handoff_minus_bound_U')}
               for size in (200,500)})
    core.write(output/'summary.json',report)
    return report


def batch(output,smoke=False,smoke_cpu=7):
    work=jobs(smoke)
    snapshot=core.resources(output)
    output.mkdir(parents=True,exist_ok=False)
    core.write(output/'plan.json',dict(pid=os.getpid(),jobs=work,arms=ARMS,smoke=smoke,
        resources=snapshot,actual_prefix_rerun=True,expected_endpoints=len(work)*3,
        smoke_single_cpu=smoke_cpu if smoke else None))
    started=perf_counter()
    def lane(cpu):
        for case,size,selected in work:
            if selected!=cpu:continue
            key=core.key(case,size)
            command=[sys.executable,'-B','-X','utf8',__file__,'--block',case,str(size),'--cpu',str(smoke_cpu if smoke else cpu),
                     '--output',str(output/key)]
            if smoke:command.append('--functional')
            with (output/f'{key}.log').open('x',encoding='utf-8') as stream:
                code=subprocess.run(command,stdout=stream,stderr=subprocess.STDOUT).returncode
            (output/f'{key}.exit').write_text(str(code)+'\n',encoding='utf-8')
            if code:raise RuntimeError(f'Actual block failed: {key}; no automatic retry')
    if smoke:
        for cpu in sorted({j[2] for j in work}):lane(cpu)
    else:
        with ThreadPoolExecutor(max_workers=2) as lanes:
            list(lanes.map(lane,sorted({j[2] for j in work})))
    report=summarize(output,smoke)
    core.write(output/'complete.json',dict(status='COMPLETE',endpoints=report['endpoints'],wall_s=perf_counter()-started))
    print(report['means'],flush=True)


if __name__=='__main__':
    parser=argparse.ArgumentParser(description=__doc__)
    parser.add_argument('--output',required=True,type=Path)
    group=parser.add_mutually_exclusive_group()
    group.add_argument('--smoke',action='store_true')
    group.add_argument('--block',nargs=2)
    group.add_argument('--audit',action='store_true')
    parser.add_argument('--functional',action='store_true')
    parser.add_argument('--cpu',type=int,default=7)
    args=parser.parse_args()
    if args.block:
        case,size=args.block
        job=next(j for j in core.schedule() if j[:2]==(case,int(size)))
        block((case,int(size),args.cpu),args.output.resolve(),args.functional)
    elif args.audit:
        summarize(args.output.resolve(),args.functional)
    else:
        batch(args.output.resolve(),args.smoke,args.cpu)
