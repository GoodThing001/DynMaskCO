"""Four terminal-reward policy runs and two fixed same-time search panels."""
import argparse
from contextlib import ExitStack
import copy
import datetime as dt
import gzip
import hashlib
import json
import math
from pathlib import Path
import signal
import time
import traceback
from unittest.mock import patch
import numpy as np

import completion_lookahead_accounting as accounting
from terminal_sequence_resume_accounting import Quota
from terminal_sequence_resume_support import Continuation, IntegrationProofs, write_completion
import terminal_sequence_policy as policy
from contextual_removal_worker import CapacityGuard,audit_states,read,jsonl
from economic_destroy_worker import load_frozen,progress_recorder
from economic_shortlist_phaseB import save,protection,bind_cpu,resource_probe,resource_admitted,Telemetry
from completion_lookahead_worker import alns_environment
from economic_swap_star_worker import solve_classical
from action_calibration_search import Meter,audited_offer
from action_calibration_mechanism_v2 import Provider
from profit_search import repair as base_repair,remove_customers,BudgetExpired

CASES=('r101','r201','rc101','rc201');HEADS=('F9100','F9101','S9100','S9101')
ARMS=('B',)+HEADS+('ALNS',);EPS=1e-7


def matrix(stage):
    final=stage==1024;cells=[]
    for block,(case,seed) in enumerate((c,s) for c in CASES for s in ((5000,5001,5002) if final else (4900,4901,4902))):
        shift=(block+(3 if final else 0))%6
        for arm in ARMS[shift:]+ARMS[:shift]:
            cells.append(dict(id=f'{stage}_{case}_{seed}_{arm}',stage=stage,case=case,seed=seed,arm=arm,
                block=block,seconds=60,iterations=1000000,regime='wall60'))
    return cells


def policy_call(ledger,quota,kind):
    def call():
        key=kind+'_policy_calls';count=ledger.get(key,0)
        if kind=='training' and count>=327680:quota.reject('327680 training decisions')
        ledger[key]=count+1;ledger['small_policy_calls']=ledger.get('small_policy_calls',0)+1
    return call


def cost_delta(before,after):
    return {k:after[k]-before[k] for k in ('prep_strict','core_strict','post_closing_strict','independent','forward_attempts')}


def integrate(plan,predictor,quota,out,ledger,deadline,context,inherited):
    from profit_core import ProfitTask
    quota.mode('prep');records=IntegrationProofs(out,inherited,save);proof=records.proofs;p=policy.initialize(9100)
    for row in plan['integration_contexts']:
        if records.contains(row['case']):continue
        task=ProfitTask(row['case'],fold=0,role='train');meter=Meter();rng=np.random.default_rng(9400+len(proof))
        original_rng=copy.deepcopy(rng.bit_generator.state);partial=remove_customers(row['routes'],row['removed'])
        with ExitStack() as stack:
            accounting.instrument(task,quota,meter,stack);provider=Provider('B',predictor,quota,meter)
            quota.begin_rebuild('integration_B_'+row['case']);before=quota.snapshot()
            heat=provider.heatmap(task,row['routes'],row['removed'],'maskco_base',0)
            base=base_repair(task,partial,row['removed'],heatmap=heat,topk=8,regret=True,deadline=deadline,
                implementation='vectorized',fallback=False)
            bs=task.evaluate(base,audit=True);quota.end_rebuild();b_cost=cost_delta(before,quota.snapshot())
            quota.begin_rebuild('integration_policy_'+row['case']);before=quota.snapshot()
            trace={};context.update(operation='integration_policy',record=trace)
            zero,_=policy.repair(task,partial,row['removed'],heat,p,deadline=deadline,meter=meter,record=trace,
                policy_call=policy_call(ledger,quota,'integration'))
            zs=task.evaluate(zero,audit=True);quota.end_rebuild()
        if base!=zero or abs(bs['net_benefit_U']-zs['net_benefit_U'])>EPS or original_rng!=rng.bit_generator.state:
            raise ValueError('zero residual B equivalence failed')
        records.record(dict(case=row['case'],status='PASS_ROUTES_AMOUNTS_RNG',routes=base,score=bs,
            baseline_cost=b_cost,policy_cost=cost_delta(before,quota.snapshot()),counts=dict(meter.count),phase_seconds=dict(meter.seconds)))
    records.finish(ledger)


def prepare_environments(plan,predictor,quota,out,ledger,deadline,context):
    from profit_core import ProfitTask
    sources=read(Path(plan['workspace'])/'sources.json');environments=read(Path(plan['workspace'])/'environment_plan.json')
    for source in plan['source_files']:
        if hashlib.sha256(Path(source['remote_path']).read_bytes()).hexdigest()!=source['sha256']:
            raise ValueError('training source original differs')
    quota.mode('prep');tasks={c:ProfitTask(c,fold=0,role='train') for c in CASES};heats=[];saved=[];meter=Meter()
    for env in environments:
        source=sources[env['source_id']];task=tasks[env['case']]
        if source['task']!=task.identity():raise ValueError('source task identity differs')
        rid='environment_'+str(env['id']);context.update(operation=rid,record=dict(env))
        quota.begin_rebuild(rid);before=quota.snapshot()
        with ExitStack() as stack:
            accounting.instrument(task,quota,meter,stack)
            heat=Provider('B',predictor,quota,meter).heatmap(task,source['routes'],env['removed'],'maskco_base',0)
            routes=base_repair(task,remove_customers(source['routes'],env['removed']),env['removed'],heatmap=heat,
                topk=8,regret=True,deadline=deadline,implementation='vectorized',fallback=False)
            score=task.evaluate(routes,audit=True);quota.end_rebuild()
        row=dict(env,source_routes=source['routes'],baseline_routes=routes,baseline_score=score,
            cost=cost_delta(before,quota.snapshot()),task=task.identity())
        saved.append(row);heats.append(heat);jsonl(out/'environments.jsonl',row)
        ledger['environments_complete']+=1
        if ledger['environments_complete']%64==0:
            jsonl(out/'preparation_progress.jsonl',dict(complete=ledger['environments_complete'],quota=quota.snapshot()))
    np.savez_compressed(out/'environment_heatmaps.npz',H=np.stack(heats))
    save(out/'environment_summary.json',dict(status='COMPLETE',environments=len(saved),counts=dict(meter.count),
        phase_seconds=dict(meter.seconds),unique_source_counts={c:sum(v['case']==c for v in sources.values()) for c in CASES},
        role='fold0/train',train_rewards='each environment baseline independently audited',final_sources_used=0))
    return saved,heats,tasks


def head_metadata(name,head):
    return dict(head=name,condition=name[0],seed=int(name[1:]),env_rng=head['env_rng'].bit_generator.state,
        action_rng=head['action_rng'].bit_generator.state,objective='terminal net-benefit REINFORCE',
        schema='directed-insertion-state24-v1',dtype='float64')


def train_head(name,head,target,environments,heats,tasks,quota,out,ledger,deadline,context):
    from experiment_scope import require_operation
    require_operation('train');quota.mode('prep');started=time.perf_counter();meter=Meter()
    if head['optimizer']['step']==0:
        if ledger['training_runs_started']>=4:quota.reject('four training runs')
        ledger['training_runs_started']+=1
    with gzip.open(out/'training'/(name+'.jsonl.gz'),'at',encoding='utf-8',compresslevel=3) as stream:
        try:
            for update in range(head['optimizer']['step']+1,target+1):
                if time.perf_counter()>=deadline:raise TimeoutError('training phase deadline')
                env_ids=[]
                for case_index in range(4):env_ids.extend((case_index*256+head['env_rng'].choice(256,2,replace=False)).tolist())
                uniforms=head['action_rng'].random((8,10));trajectories=[];advantages=[];receipts=[]
                for batch_index,env_id in enumerate(env_ids):
                    env=environments[env_id];task=tasks[env['case']];trace={}
                    context.update(operation='training',head=name,update=update,batch_index=batch_index,environment_id=env_id,record=trace)
                    quota.begin_rebuild(f'{name}_{update}_{batch_index}');before=quota.snapshot();ledger['training_sequences_started']+=1
                    with ExitStack() as stack:
                        accounting.instrument(task,quota,meter,stack)
                        routes,trajectory=policy.repair(task,remove_customers(env['source_routes'],env['removed']),env['removed'],heats[env_id],head['p'],
                            deadline=deadline,uniforms=uniforms[batch_index],meter=meter,record=trace,training=True,
                            policy_call=policy_call(ledger,quota,'training'))
                        score=task.evaluate(routes,audit=True);adv=(score['net_benefit_U']-env['baseline_score']['net_benefit_U'])/100
                    if not math.isfinite(adv):raise FloatingPointError('nonfinite terminal advantage')
                    quota.end_rebuild();ledger['training_sequences_audited']+=1
                    trajectories.append(trajectory);advantages.append(adv)
                    receipts.append(dict(head=name,update=update,batch_index=batch_index,environment_id=env_id,case=env['case'],
                        score=score,baseline_U=env['baseline_score']['net_benefit_U'],true_advantage=adv,uniforms=uniforms[batch_index].tolist(),
                        trajectory=trace,cost=cost_delta(before,quota.snapshot())))
                used=policy.shuffled_advantages(advantages) if name.startswith('S') else np.asarray(advantages)
                for row,adv in zip(receipts,used):
                    row['used_advantage']=float(adv)
                    with meter.timing('training_output_s'):stream.write(json.dumps(row,separators=(',',':'),allow_nan=False)+'\n')
                stream.flush()
                with meter.timing('policy_gradient_s'):loss,gradient=policy.sequence_loss_gradient(head['p'],trajectories,used)
                if ledger['parameter_update_attempts']>=4096:quota.reject('4096 parameter updates')
                ledger['parameter_update_attempts']+=1
                norm,clip=policy.adam_update(head['p'],head['optimizer'],gradient);ledger['parameter_updates_complete']+=1
                jsonl(out/'training'/(name+'_updates.jsonl'),dict(update=update,environment_ids=env_ids,loss=loss,
                    mean_true_advantage=float(np.mean(advantages)),gradient_norm=norm,clip=clip,
                    log_probability_sums=[r['trajectory']['log_probability_sum'] for r in receipts],
                    parameters={k:v.tolist() for k,v in head['p'].items()}))
                policy.checkpoint(out/'training'/(name+'_latest.npz'),head['p'],head['optimizer'],head_metadata(name,head))
                if update%32==0:jsonl(out/'training_progress.jsonl',dict(head=name,update=update,loss=loss,
                    total_updates=ledger['parameter_updates_complete'],quota=quota.snapshot()))
        finally:
            ledger['training_seconds']+=time.perf_counter()-started
            jsonl(out/'training_costs.jsonl',dict(head=name,target=target,reached=head['optimizer']['step'],
                counts=dict(meter.count),phase_seconds=dict(meter.seconds),training_cumulative_s=ledger['training_seconds']))
    policy.checkpoint(out/'checkpoints'/str(target)/(name+'.npz'),head['p'],head['optimizer'],head_metadata(name,head))


def solve_neural(cell,predictor,head,quota,out,ledger,context):
    from profit_core import ProfitTask
    from timed_search import SearchClock
    task=ProfitTask(cell['case'],fold=0,role='train');meter=Meter();provider=Provider(cell['arm'],predictor,quota,meter)
    quota.begin_cell(cell['id']);attempts=[];stats={};clock=None;current={}
    def emit(row):
        with meter.timing('online_output_s'):jsonl(out/'candidates'/(cell['id']+'.jsonl'),dict(cell=cell['id'],**row))
    class Clock(SearchClock):
        def offer(self,routes,iteration):return audited_offer(self,routes,iteration,emit)
        def finish(self,*args,**kwargs):
            accounting.persist_child(out,cell,quota,self,meter,status='CORE_STOPPED')
            save(out/'diagnostics'/(cell['id']+'_partial.json'),current)
            quota.phase='closing';start=time.perf_counter()
            try:return super().finish(*args,**kwargs)
            finally:ledger['post_seconds']+=time.perf_counter()-start
    with ExitStack() as stack:
        accounting.instrument(task,quota,meter,stack);clock=Clock(task,60,sync=provider.sync);complete=0
        try:
            routes=clock.initialize();value=task.evaluate(routes)['net_benefit_U'];rng=np.random.default_rng(cell['seed'])
            for step in range(cell['iterations']):
                if clock.elapsed()>=60:break
                quota.require_core();removed=tuple(int(i) for i in rng.choice(np.arange(1,101),10,replace=False))
                item=dict(iteration=step+1,removed=removed,started_s=clock.elapsed());attempts.append(item)
                heat=provider.heatmap(task,routes,removed,'maskco_base',step);partial=remove_customers(routes,removed)
                context.update(operation='online',cell=cell['id'],record=current)
                if head is None:
                    with meter.timing('B_reconstruction_inclusive_s'):
                        candidate=base_repair(task,partial,removed,heatmap=heat,topk=8,regret=True,deadline=clock.deadline,
                            implementation='vectorized',stats=stats,fallback=False)
                    meter.count['B_complete_rebuilds']+=1
                else:
                    with meter.timing('policy_reconstruction_inclusive_s'):
                        candidate,_=policy.repair(task,partial,removed,heat,head,deadline=clock.deadline,meter=meter,record=current,
                            policy_call=policy_call(ledger,quota,'online'))
                    meter.count['policy_complete_rebuilds']+=1
                score=task.evaluate(candidate)['net_benefit_U'];emit(dict(kind='complete_candidate',routes=candidate,score=task.last_evaluation))
                accepted=score>value+EPS and clock.offer(candidate,step+1)
                if accepted:routes,value=candidate,score;meter.count['accepted_improvements']+=1
                item.update(completed_s=clock.elapsed(),within_budget=clock.elapsed()<=60,accepted=bool(accepted),candidate_U=score)
                if clock.elapsed()>=60:break
                complete+=1;meter.count['budget_complete_rebuilds']+=1
        except BudgetExpired:pass
        except BaseException as exc:clock.failure=type(exc).__name__+': '+str(exc)
        result=clock.finish(cell['arm'],complete,task=task.identity(),attempts=attempts)
    result.update({k:v for k,v in cell.items() if k!='iterations'},configured_iteration_limit=cell['iterations'],
        counts=dict(meter.count),phase_seconds=dict(meter.seconds),quota=quota.snapshot())
    save(out/'cells'/(cell['id']+'.json'),result);quota.end_cell()
    if result['failure'] or not result['selected_incumbent_in_budget']:raise RuntimeError('failed online cell '+cell['id']+': '+str(result['failure']))
    return result


def aggregate(results,proof):
    metrics=('net_benefit_U','quality_loss_value_U','distance_km','refrigeration_cost_U','used_vehicles');per={}
    for case in CASES:
        per[case]={}
        for arm in ARMS:
            rows=[r for r in results if r['case']==case and r['arm']==arm]
            if len(rows)!=3:raise ValueError('incomplete case/arm repeats')
            per[case][arm]={k:float(np.mean([r['final'][k] for r in rows])) for k in metrics}
    differences={k:{} for k in ('F_B','F_S','F_ALNS','F9100_B','F9101_B')}
    for case in CASES:
        scores=per[case];f=(scores['F9100']['net_benefit_U']+scores['F9101']['net_benefit_U'])/2
        s=(scores['S9100']['net_benefit_U']+scores['S9101']['net_benefit_U'])/2
        for k,v in dict(F_B=f-scores['B']['net_benefit_U'],F_S=f-s,F_ALNS=f-scores['ALNS']['net_benefit_U'],
            F9100_B=scores['F9100']['net_benefit_U']-scores['B']['net_benefit_U'],F9101_B=scores['F9101']['net_benefit_U']-scores['B']['net_benefit_U']).items():differences[k][case]=v
    means={k:float(np.mean(list(v.values()))) for k,v in differences.items()}
    gates=dict(mean_F_B_ge25=means['F_B']>=25,positive_three=sum(v>EPS for v in differences['F_B'].values())>=3,
        worst_ge_minus25=min(differences['F_B'].values())>=-25,both_F_seeds_positive=means['F9100_B']>0 and means['F9101_B']>0,
        complete=len(results)==72,audit=proof['status']=='PASS_REQUIRED_STATES')
    return dict(status='COMPLETE',per_case=per,differences=differences,means=means,gates=gates,
        business_pass=all(gates.values()),attribution_pass=means['F_S']>=5,audit=proof)


def panel(stage,predictor,heads,quota,out,ledger,deadline,progress,telemetry,plan,context,budget):
    quota.mode('online');folder=out/('development512' if stage==512 else 'final1024');folder.mkdir()
    for name in ('cells','candidates','diagnostics'):(folder/name).mkdir()
    save(folder/'matrix.json',matrix(stage));loaded={}
    for name in HEADS:
        p,state,meta=policy.load_checkpoint(out/'checkpoints'/str(stage)/(name+'.npz'))
        if state['step']!=stage or any(not np.array_equal(p[k],heads[name]['p'][k]) for k in policy.KEYS):raise ValueError('exported head differs')
        if any(not np.array_equal(state[part][k],heads[name]['optimizer'][part][k]) for part in ('m','v') for k in policy.KEYS):raise ValueError('exported optimizer differs')
        if meta!=dict(head_metadata(name,heads[name]),updates=stage):raise ValueError('exported metadata or RNG differs')
        loaded[name]=p
    results=[]
    for cell in matrix(stage):
        telemetry.check()
        if ledger['search_units_started']>=144:quota.reject('144 search starts')
        ledger['search_units_started']+=1;progress('cell_begin',id=cell['id'],ledger=ledger.copy())
        with protection(75,deadline):
            if cell['arm']=='ALNS':
                r=accounting.launch_child(cell,quota,folder,alns_environment(plan),Path(__file__).resolve())
                ledger['post_seconds']+=r['timing']['closing_audit_s']
            else:r=solve_neural(cell,predictor,loaded.get(cell['arm']),quota,folder,ledger,context)
        results.append(r);ledger['search_units_complete']+=1
        progress('cell_complete',id=cell['id'],U=r['final']['net_benefit_U'],ledger=ledger.copy(),quota=quota.snapshot())
    for case in CASES:
        for seed in ((4900,4901,4902) if stage==512 else (5000,5001,5002)):
            group=[r for r in results if r['case']==case and r['seed']==seed]
            if any(r['history'][0]['routes']!=group[0]['history'][0]['routes'] for r in group):raise ValueError('common initialization differs')
    states=[dict(case=r['case'],routes=e['routes'],score=e['score']) for r in results for e in r['history']]
    states += [dict(case=r['case'],routes=r['routes'],score=r['final']) for r in results]
    start=time.perf_counter()
    try:
        with protection(budget.remaining('post',ledger),deadline):proof=audit_states(states,quota,folder,'independent_verification')
    finally:ledger['post_seconds']+=time.perf_counter()-start
    summary=aggregate(results,proof);save(folder/'summary.json',summary)
    progress('panel_complete',stage=stage,means=summary['means'],audit=proof,ledger=ledger.copy())
    return summary


def run(plan,out):
    from experiment_scope import Scope,restricted_scope
    begin=time.perf_counter();deadline=begin+(dt.datetime.fromisoformat(plan['worker_deadline_utc'])-dt.datetime.now(dt.timezone.utc)).total_seconds()
    budget=Continuation(plan);ledger=budget.ledger()
    quota=Quota(ledger);budget.restore_quota(quota)
    progress=progress_recorder(out,begin);guard=CapacityGuard(out,deadline);telemetry=None;gpu_start=None
    write_completion(out/'continuation_origin.json',dict(historical_status=budget.old['status'],historical_error=budget.old['error'],historical_ledger=budget.initial_ledger,historical_quota=budget.old['quota'],historical_budget=budget.delivery))
    heads={};context={};stage='admission'
    def resource_failed(*_):raise RuntimeError(guard.failure or 'owned resource protection')
    signal.signal(signal.SIGUSR1,resource_failed);guard.thread.start()
    try:
        with protection(max(.001,deadline-begin),deadline):
            waiting=time.perf_counter();wait_allowance=budget.remaining('wait',ledger)
            try:
                while True:
                    resource=resource_probe(plan['runtime']['cpu'],plan['runtime']['gpu_index'],out);jsonl(out/'admission.jsonl',resource)
                    if resource_admitted(resource) and resource['gpu_uuid']==plan['runtime']['gpu_uuid']:break
                    if time.perf_counter()-waiting>=wait_allowance:raise RuntimeError('WAITING_RESOURCE_LIMIT')
                    time.sleep(min(60,wait_allowance-(time.perf_counter()-waiting)))
            finally:
                ledger['resource_wait_seconds']+=time.perf_counter()-waiting
            telemetry=Telemetry(plan['runtime']['cpu'],plan['runtime']['gpu_index'],out);telemetry.thread.start()
            with restricted_scope(Scope.from_dict(read(Path(plan['workspace'])/'scope.json'))):
                gpu_start=time.perf_counter()
                with protection(budget.gpu_remaining(),deadline):
                    stage='load_and_integration';start=time.perf_counter();progress('load_begin')
                    try:
                        with protection(budget.remaining('load',ledger),deadline):
                            import jax
                            from profit_neural import CompiledPredictor,parameter_digest
                            jax.config.update('jax_default_matmul_precision','highest');(out/'frozen').mkdir()
                            model,digest=load_frozen(plan,out/'frozen');predictor=CompiledPredictor(model)
                            if digest!=plan['frozen_digest']:raise ValueError('frozen f0_r0 differs')
                            integrate(plan,predictor,quota,out,ledger,deadline,context,budget.integration['contexts'])
                    finally:ledger['load_seconds']+=time.perf_counter()-start
                    if dt.datetime.now(dt.timezone.utc)>dt.datetime.fromisoformat(plan['implementation_deadline_utc']):raise TimeoutError('implementation/integration 3h')
                    progress('integration_complete',ledger=ledger.copy(),quota=quota.snapshot())
                    stage='environment_preparation';start=time.perf_counter();environment_allowance=budget.remaining('environment',ledger)
                    try:
                        with protection(environment_allowance,deadline):envs,heats,tasks=prepare_environments(plan,predictor,quota,out,ledger,min(start+environment_allowance,deadline),context)
                    finally:ledger['environment_seconds']+=time.perf_counter()-start
                    progress('environments_complete',ledger=ledger.copy(),quota=quota.snapshot())
                    for name in HEADS:
                        root=int(name[1:]);p=policy.initialize(root)
                        heads[name]=dict(p=p,optimizer=policy.adam_state(p),env_rng=np.random.default_rng(root+10000),action_rng=np.random.default_rng(root+30000))
                    (out/'training').mkdir();(out/'checkpoints').mkdir()
                    for target in (512,1024):
                        (out/'checkpoints'/str(target)).mkdir();stage='training_'+str(target)
                        for name in HEADS:
                            progress('head_begin',head=name,target=target,ledger=ledger.copy())
                            remaining=budget.remaining('training',ledger)
                            with protection(remaining,deadline):
                                train_head(name,heads[name],target,envs,heats,tasks,quota,out,ledger,min(time.perf_counter()+remaining,deadline),context)
                            progress('head_complete',head=name,target=target,ledger=ledger.copy(),quota=quota.snapshot())
                        if target==1024:save(out/'locked_1024.json',dict(status='UNIQUE_1024_ENDPOINT',heads=list(HEADS),handoff_single_head='F9100',replicate='F9101',
                            backbone_reference=plan['checkpoint_reference'],inference='NumPy float64 argmax; fixed action order',selection='none'))
                        stage='development512' if target==512 else 'final1024'
                        report=panel(target,predictor,heads,quota,out,ledger,deadline,progress,telemetry,plan,context,budget)
                    if parameter_digest(model)!=digest:raise ValueError('backbone parameters changed')
                    decision=('STOP_TERMINAL_SEQUENCE_POLICY_RULE' if not report['business_pass'] else
                        'STOP_TERMINAL_REWARD_ATTRIBUTION_RULE' if not report['attribution_pass'] else 'PASS_TERMINAL_SEQUENCE_POLICY_RULE')
                    ledger.update(worker_wall_seconds=budget.cumulative_worker(time.perf_counter()-begin),GPU_allocated_seconds=budget.cumulative_gpu(time.perf_counter()-gpu_start))
                    write_completion(out/'completion.json',dict(status='COMPLETE',decision=decision,ledger=ledger,quota=quota.snapshot(),final=report,
                        frozen_digest_before=digest,frozen_digest_after=parameter_digest(model),base_budget=[16,5,4,4],additional_small_policy_runs=4))
                    progress('complete',decision=decision,ledger=ledger.copy())
    except BaseException as exc:
        (out/'failure.log').write_text(traceback.format_exc(),encoding='utf-8')
        ledger.update(worker_wall_seconds=budget.cumulative_worker(time.perf_counter()-begin),GPU_allocated_seconds=budget.cumulative_gpu(0. if gpu_start is None else time.perf_counter()-gpu_start))
        write_completion(out/'completion.json',dict(status='NOT_COMPLETE',phase=stage,error=type(exc).__name__+': '+str(exc),ledger=ledger,quota=quota.snapshot()))
        (out/'failure_context.txt').write_text(repr(context),encoding='utf-8')
        for name,head in heads.items():policy.checkpoint(out/('failed_'+name+'.npz'),head['p'],head['optimizer'],head_metadata(name,head))
        raise
    finally:
        guard.close()
        if telemetry is not None:telemetry.close()


def main():
    parser=argparse.ArgumentParser();parser.add_argument('--plan',type=Path);parser.add_argument('--out',type=Path,required=True);parser.add_argument('--alns',type=Path)
    parser.add_argument('--check-only',action='store_true')
    args=parser.parse_args()
    if args.alns:
        with patch.object(accounting,'Quota',Quota),patch.object(accounting,'solve_classical',solve_classical):accounting.child_main(read(args.alns),args.out)
        return
    plan=read(args.plan);continuation=Continuation(plan)
    check=continuation.validate(matrix,require_authorized=not args.check_only);continuation.validate_server_paths()
    if args.check_only:
        print(json.dumps(check));return
    bind_cpu(plan['runtime']['cpu']);args.out.mkdir(parents=True,exist_ok=False);run(plan,args.out)


if __name__=='__main__':main()
