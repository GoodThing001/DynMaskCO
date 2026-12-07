"""Continue the fixed sequence policy from development512."""
import argparse
import copy
import datetime as dt
from pathlib import Path
import signal
import time
import traceback
from unittest.mock import patch
from contextlib import ExitStack
import numpy as np
import terminal_sequence_resume_worker as original
from terminal_sequence_resume_accounting import Quota
from terminal_sequence_development_support import (Development,HEADS,CASES,read,write,valid,
    restore_head,load_environments,incremental_cell_cost)
matrix=original.matrix

def resolve_cell(budget,out,stage,cell):
    if stage==512 and cell['id'] in budget.spec['inherited_valid_ids']:
        return budget.origin/'development512/cells'/(cell['id']+'.json')
    return out/('development512' if stage==512 else 'final1024')/'cells'/(cell['id']+'.json')

def panel(stage,predictor,heads,quota,out,ledger,deadline,progress,telemetry,plan,budget,context):
    quota.mode('online');folder=out/('development512' if stage==512 else 'final1024');folder.mkdir()
    for name in ('cells','candidates','diagnostics'):(folder/name).mkdir()
    original.save(folder/'matrix.json',matrix(stage));loaded={}
    for name in HEADS:
        root=budget.origin if stage==512 else out
        p,state,meta=original.policy.load_checkpoint(root/'checkpoints'/str(stage)/(name+'.npz'));head=heads[name]
        if state['step']!=stage or any(not np.array_equal(p[k],head['p'][k]) for k in original.policy.KEYS):raise ValueError('exported head differs')
        if any(not np.array_equal(state[part][k],head['optimizer'][part][k]) for part in ('m','v') for k in original.policy.KEYS):raise ValueError('exported optimizer differs')
        if meta!=dict(original.head_metadata(name,head),updates=stage):raise ValueError('exported RNG metadata differs')
        loaded[name]=p
    results=[];provenance=[]
    for cell in matrix(stage):
        inherited=stage==512 and cell['id'] in budget.spec['inherited_valid_ids'];path=resolve_cell(budget,out,stage,cell)
        if inherited:
            result=read(path)
            if not valid(result):raise ValueError('inherited cell no longer valid')
        else:
            telemetry.check()
            if ledger['search_units_started']>=145:quota.reject('145 cumulative search starts')
            if ledger['online_core_accounted_s']+60>8700:quota.reject('8700 cumulative online seconds')
            ledger['search_units_started']+=1;progress('cell_begin',id=cell['id'],ledger=ledger.copy())
            before=quota.snapshot();prior=quota.cells.get(cell['id'],0);old_post=ledger['post_seconds'];result=None
            try:
                with original.protection(min(75,8700-ledger['online_core_accounted_s']),deadline):
                    if cell['arm']=='ALNS':
                        result=original.accounting.launch_child(cell,quota,folder,original.alns_environment(plan),Path(__file__).resolve())
                        ledger['post_seconds']+=result['timing']['closing_audit_s']
                    else:result=original.solve_neural(cell,predictor,loaded.get(cell['arm']),quota,folder,ledger,context)
                if incremental_cell_cost(result,prior)!=original.cost_delta(before,quota.snapshot()):raise ValueError('cell event/parent pool accounting differs')
                ledger['search_units_complete']+=1
            finally:
                if path.is_file():core_time=read(path)['timing']['search_finished_s']
                else:
                    state=folder/'diagnostics'/(cell['id']+'_child_state.json');diagnostic=read(state) if state.is_file() else None
                    core_time=diagnostic.get('elapsed_s') if diagnostic else None
                if core_time is not None:ledger['online_core_accounted_s']+=core_time
                else:ledger['online_time_unknown']=True
                original.jsonl(out/'search_attempt_receipts.jsonl',dict(id=cell['id'],prior_logical_core=prior,
                    cost=original.cost_delta(before,quota.snapshot()),online_s=core_time,
                    closing_s=ledger['post_seconds']-old_post,complete=result is not None and not result.get('failure')))
            if ledger['online_core_accounted_s']>8700:quota.reject('8700 cumulative online seconds')
            progress('cell_complete',id=cell['id'],U=result['final']['net_benefit_U'],ledger=ledger.copy(),quota=quota.snapshot())
        results.append(result);provenance.append(dict(id=cell['id'],attempt='attempt02' if inherited else 'attempt03',record=str(path),inherited=inherited))
    original.save(folder/'provenance.json',provenance)
    for case in CASES:
        for seed in ((4900,4901,4902) if stage==512 else (5000,5001,5002)):
            group=[r for r in results if r['case']==case and r['seed']==seed]
            if any(r['history'][0]['routes']!=group[0]['history'][0]['routes'] for r in group):raise ValueError('common initialization differs')
    states=[dict(case=r['case'],routes=e['routes'],score=e['score']) for r in results for e in r['history']]
    states += [dict(case=r['case'],routes=r['routes'],score=r['final']) for r in results]
    before=quota.snapshot();start=time.perf_counter()
    try:
        with original.protection(budget.remaining('post',ledger)-plan['development_resume']['recovery_reserve_s'],deadline):
            proof=original.audit_states(states,quota,folder,'independent_verification')
    finally:ledger['post_seconds']+=time.perf_counter()-start
    original.jsonl(out/'postprocess_receipts.jsonl',dict(stage=stage,cost=original.cost_delta(before,quota.snapshot())))
    summary=original.aggregate(results,proof);original.save(folder/'summary.json',summary)
    progress('panel_complete',stage=stage,means=summary['means'],audit=proof,ledger=ledger.copy());return summary

def run(plan,out):
    from experiment_scope import Scope,restricted_scope
    begin=time.perf_counter();started=dt.datetime.now(dt.timezone.utc)
    deadline=begin+(dt.datetime.fromisoformat(plan['worker_deadline_utc'])-started).total_seconds()
    budget=Development(plan);ledger=copy.deepcopy(budget.initial);quota=Quota(ledger);budget.restore(quota)
    ledger['online_core_accounted_s']=sum(read(p)['timing']['search_finished_s'] for p in (budget.origin/'development512/cells').glob('*.json'))
    ledger['implementation_new_s']=(started-dt.datetime.fromisoformat(budget.spec['active_start_utc'])).total_seconds();ledger['online_time_unknown']=False
    write(out/'continuation_origin.json',dict(attempt='attempt02',historical_quota=budget.old['quota'],historical_ledger=budget.initial,
        historical_time=budget.spec['historical_time'],active_start_utc=budget.spec['active_start_utc'],worker_start_utc=started.isoformat()))
    progress=original.progress_recorder(out,begin);guard=original.CapacityGuard(out.parent,deadline)
    telemetry=None;gpu_start=None;heads={};context={};stage='admission'
    def resource_failed(*_):raise RuntimeError(guard.failure or 'owned resource protection')
    signal.signal(signal.SIGUSR1,resource_failed);guard.thread.start()
    try:
        with original.protection(max(.001,deadline-begin),deadline):
            waiting=time.perf_counter()
            try:
                allowance=budget.remaining('wait',ledger)
                while True:
                    resource=original.resource_probe(plan['runtime']['cpu'],plan['runtime']['gpu_index'],out);original.jsonl(out/'admission.jsonl',resource)
                    if original.resource_admitted(resource) and resource['gpu_uuid']==plan['runtime']['gpu_uuid']:break
                    if time.perf_counter()-waiting>=allowance:raise RuntimeError('WAITING_RESOURCE_LIMIT')
                    time.sleep(min(60,allowance-(time.perf_counter()-waiting)))
            finally:ledger['resource_wait_seconds']+=time.perf_counter()-waiting
            telemetry=original.Telemetry(plan['runtime']['cpu'],plan['runtime']['gpu_index'],out);telemetry.thread.start()
            with restricted_scope(Scope.from_dict(read(Path(plan['workspace'])/'scope.json'))):
                gpu_start=time.perf_counter()
                with original.protection(plan['limits']['GPU_s']-budget.spec['historical_time']['GPU_s'],deadline):
                    stage='load_development_state';start=time.perf_counter();progress('load_begin')
                    try:
                        with original.protection(budget.remaining('load',ledger),deadline):
                            import jax
                            from profit_core import ProfitTask
                            from profit_neural import CompiledPredictor,parameter_digest
                            jax.config.update('jax_default_matmul_precision','highest');(out/'frozen').mkdir()
                            model,digest=original.load_frozen(plan,out/'frozen');predictor=CompiledPredictor(model)
                            if digest!=plan['frozen_digest']:raise ValueError('frozen f0_r0 differs')
                            envs,heats=load_environments(budget.origin,plan['workspace']);tasks={case:ProfitTask(case,fold=0,role='train') for case in CASES}
                            if any(env['task']!=tasks[env['case']].identity() for env in envs):raise ValueError('cached task identity differs')
                            heads={name:restore_head(budget.origin/'checkpoints/512'/(name+'.npz'),original.policy) for name in HEADS}
                            before=quota.snapshot();meter=original.Meter();quota.mode('prep')
                            with ExitStack() as stack:
                                task=tasks[envs[0]['case']];original.accounting.instrument(task,quota,meter,stack)
                                original.Provider('B',predictor,quota,meter).heatmap(task,envs[0]['source_routes'],envs[0]['removed'],'maskco_base',0)
                            write(out/'load_receipt.json',dict(cost=original.cost_delta(before,quota.snapshot()),counts=dict(meter.count),phase_seconds=dict(meter.seconds),warmup_forwards=1))
                            write(out/'restored_state.json',dict(status='PASS_RESTORED_DEVELOPMENT512',environments=1024,
                                heads={n:original.head_metadata(n,h) for n,h in heads.items()},head_steps={n:h['optimizer']['step'] for n,h in heads.items()},
                                ledger=ledger.copy(),quota=quota.snapshot(),integration_calls=0,environment_generation=0,next_update=513))
                    finally:ledger['load_seconds']+=time.perf_counter()-start
                    stage='development512';panel(512,predictor,heads,quota,out,ledger,deadline,progress,telemetry,plan,budget,context)
                    (out/'training').mkdir();(out/'checkpoints').mkdir();(out/'checkpoints/1024').mkdir();stage='training_1024'
                    for name in HEADS:
                        progress('head_begin',head=name,target=1024,ledger=ledger.copy());remaining=budget.remaining('training',ledger)
                        with original.protection(remaining,deadline):original.train_head(name,heads[name],1024,envs,heats,tasks,quota,out,ledger,min(time.perf_counter()+remaining,deadline),context)
                        progress('head_complete',head=name,target=1024,ledger=ledger.copy(),quota=quota.snapshot())
                    original.save(out/'locked_1024.json',dict(status='UNIQUE_1024_ENDPOINT',heads=list(HEADS),handoff_single_head='F9100',replicate='F9101',
                        backbone_reference=plan['checkpoint_reference'],inference='NumPy float64 argmax; fixed action order',selection='none'))
                    stage='final1024';report=panel(1024,predictor,heads,quota,out,ledger,deadline,progress,telemetry,plan,budget,context)
                    if parameter_digest(model)!=digest:raise ValueError('backbone changed')
                    decision=('STOP_TERMINAL_SEQUENCE_POLICY_RULE' if not report['business_pass'] else 'STOP_TERMINAL_REWARD_ATTRIBUTION_RULE' if not report['attribution_pass'] else 'PASS_TERMINAL_SEQUENCE_POLICY_RULE')
                    ledger.update(worker_wall_seconds=budget.initial['worker_wall_seconds']+time.perf_counter()-begin,GPU_allocated_seconds=budget.initial['GPU_allocated_seconds']+time.perf_counter()-gpu_start)
                    write(out/'completion.json',dict(status='COMPLETE',decision=decision,ledger=ledger,quota=quota.snapshot(),final=report,frozen_digest_before=digest,frozen_digest_after=parameter_digest(model)))
                    progress('complete',decision=decision,ledger=ledger.copy())
    except BaseException as exc:
        (out/'failure.log').write_text(traceback.format_exc(),encoding='utf-8')
        ledger.update(worker_wall_seconds=budget.initial['worker_wall_seconds']+time.perf_counter()-begin,GPU_allocated_seconds=budget.initial['GPU_allocated_seconds']+(0 if gpu_start is None else time.perf_counter()-gpu_start))
        write(out/'completion.json',dict(status='NOT_COMPLETE',phase=stage,error=type(exc).__name__+': '+str(exc),ledger=ledger,quota=quota.snapshot()))
        (out/'failure_context.txt').write_text(repr(context),encoding='utf-8')
        for name,head in heads.items():original.policy.checkpoint(out/('failed_'+name+'.npz'),head['p'],head['optimizer'],original.head_metadata(name,head))
        raise
    finally:
        guard.close()
        if telemetry is not None:telemetry.close()

def main():
    parser=argparse.ArgumentParser();parser.add_argument('--plan',type=Path);parser.add_argument('--out',type=Path,required=True)
    parser.add_argument('--alns',type=Path);parser.add_argument('--check-only',action='store_true');args=parser.parse_args()
    if args.alns:
        with patch.object(original.accounting,'Quota',Quota),patch.object(original.accounting,'solve_classical',original.solve_classical):original.accounting.child_main(read(args.alns),args.out)
        return
    plan=read(args.plan)
    if args.check_only:
        result=Development(plan).validate(matrix,original.policy,server=True)
        if args.out.exists():raise FileExistsError('numeric outputs must not exist before start')
        print(json.dumps(result));return
    if dt.datetime.now(dt.timezone.utc)>=dt.datetime.fromisoformat(plan['implementation_deadline_utc']):raise TimeoutError('implementation limit before numeric start')
    original.bind_cpu(plan['runtime']['cpu']);args.out.mkdir(parents=True,exist_ok=False);run(plan,args.out)

if __name__=='__main__':main()
