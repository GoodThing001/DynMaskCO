"""Bounded V1/V2 economic SWAP* study on four frozen train instances."""
import argparse
from contextlib import ExitStack
import copy
import datetime as dt
import importlib.metadata
import os
from pathlib import Path
import signal
import sys
import time
import traceback
from unittest.mock import patch
import numpy as np

sys.path.insert(0,str(Path(__file__).resolve().parents[1]))
import completion_lookahead_accounting as accounting
from completion_lookahead_worker import alns_environment
from contextual_removal_worker import CapacityGuard,audit_states,read,jsonl
from action_calibration_search import Meter,audited_offer
from action_calibration_mechanism_v2 import Provider
from economic_destroy_worker import load_frozen,progress_recorder
from economic_shortlist_phaseB import save,protection,bind_cpu,resource_probe,resource_admitted,Telemetry
from economic_swap_star import SwapController,base_rebuild

CASES=('r101','r201','rc101','rc201');ARMS=('B','G','D','Q','ALNS');EPS=1e-7
LIMITS=dict(core_strict=800000000,post_closing_strict=4000000,independent=4000000,total=808000000,cell_core_strict=30000000)
SHARED_CLASSICAL=accounting.solve_classical


class Quota(accounting.Quota):
    def __init__(self,ledger,*,limits=None,cells=None):
        super().__init__(ledger,limits=dict(LIMITS,**(limits or {})),cells=cells)
    def forward(self):
        if self.forwards>=300000:self.reject('300k MASKCO forward cap')
        self.forwards+=1;self.ledger['maskco_forwards']=self.forwards


def matrix(version,final=False):
    cells=[];seeds=(4800,4801,4802) if final else (4700,4701,4702)
    for block,(case,seed) in enumerate((c,s) for c in CASES for s in seeds):
        shift=(block+(2 if version=='V2' and not final else 0))%5
        for arm in ARMS[shift:]+ARMS[:shift]:
            cells.append(dict(id=f'{version}_{"final" if final else "dev"}_{case}_{seed}_{arm}',
                case=case,seed=seed,arm=arm,version=version,block=block,seconds=60,
                regime='wall60',iterations=1000000,pair_limit=8 if version=='V1' else 24))
    return cells


def solve_neural(cell,predictor,quota,out):
    from profit_core import ProfitTask
    from profit_search import BudgetExpired,remove_customers
    from timed_search import SearchClock
    started=time.perf_counter();task=ProfitTask(cell['case'],fold=0,role='train');loading=time.perf_counter()-started
    meter=Meter();provider=Provider(cell['arm'],predictor,quota,meter);quota.begin_cell(cell['id'])
    events=out/'candidates'/(cell['id']+'.jsonl');actions=out/'actions'/(cell['id']+'.jsonl')
    holder=dict(operator='initialize');attempts=[];stats={};original_error={}
    def emit(row):
        with meter.timing('online_output_s'):
            jsonl(events,dict(case=cell['case'],cell=cell['id'],operator=holder['operator'],**row))
    def action(row):
        with meter.timing('swap_output_s'):
            jsonl(actions,dict(cell=cell['id'],B_iteration=holder.get('iteration',0),elapsed_s=clock.elapsed(),**row))
    class Clock(SearchClock):
        def offer(self,routes,iteration):
            accepted=audited_offer(self,routes,iteration,emit)
            if accepted:self.events[-1]['operator']=holder['operator']
            return accepted
        def finish(self,*a,**kw):
            accounting.persist_child(out,cell,quota,self,meter,status='CORE_STOPPED',**original_error)
            save(out/'diagnostics'/(cell['id']+'_attempts.json'),dict(attempts=attempts,unaccepted=controller.unaccepted,
                queue_cursor=controller.cursor,queue_remaining=None if controller.queue is None else len(controller.queue)-controller.cursor))
            quota.phase='closing';return super().finish(*a,**kw)
    controller=SwapController(cell['arm'],0 if cell['arm']=='B' else cell['pair_limit'],
        np.random.default_rng(cell['seed']+10000),meter,action)
    with ExitStack() as stack:
        cached=accounting.instrument(task,quota,meter,stack)
        clock=Clock(task,60,sync=provider.sync);completed=0
        try:
            routes=clock.initialize();value=task.evaluate(routes)['net_benefit_U']
            rng=np.random.default_rng(cell['seed'])
            for step in range(cell['iterations']):
                if clock.elapsed()>=60:break
                quota.require_core();holder.update(operator='B',iteration=step+1)
                removed=tuple(int(i) for i in rng.choice(np.arange(1,101),size=10,replace=False))
                attempt=dict(iteration=step+1,removed=removed,started_s=clock.elapsed(),completed_s=None)
                attempts.append(attempt)
                heatmap=provider.heatmap(task,routes,removed,'maskco_base',step)
                partial=remove_customers(routes,removed)
                with meter.timing('B_reconstruction_inclusive_s'):
                    candidate=base_rebuild(task,partial,removed,heatmap,clock.deadline,stats=stats,removed_rng=rng)
                    meter.count['B_complete_rebuilds']+=1
                emit(dict(kind='B_complete_candidate',routes=candidate,score=task.last_evaluation,
                          completed_before_output_s=clock.elapsed()))
                score=task.evaluate(candidate)['net_benefit_U'];accepted=False
                if score>value+EPS and clock.offer(candidate,step+1):routes,value=candidate,score;accepted=True
                within=clock.elapsed()<=60
                attempt.update(completed_s=clock.elapsed(),within_budget=within,accepted=accepted,candidate_net_benefit_U=score)
                if within:meter.count['B_in_budget_rebuilds']+=1
                if accepted:meter.count['B_accepted']+=1
                trigger=controller.after_base(routes,accepted,within)
                if not within:break
                completed+=1
                if trigger:
                    holder['operator']='SWAP_STAR'
                    new,swap_score,swap_accepted=controller.block(task,routes,value,heatmap,clock.deadline,
                        lambda r:clock.offer(r,step+1))
                    if swap_accepted:routes,value=new,swap_score['net_benefit_U']
        except BudgetExpired:pass
        except BaseException as exc:
            original_error.update(error=type(exc).__name__+': '+str(exc),raw_error=traceback.format_exc())
            clock.failure=original_error['error']
        try:
            result=clock.finish(cell['arm'],completed,operator_counts=stats,attempts=attempts,task=task.identity())
        except BaseException as exc:
            accounting.persist_child(out,cell,quota,clock,meter,status='FAILED',
                error=original_error.get('error') or type(exc).__name__+': '+str(exc),
                raw_error=original_error.get('raw_error','')+'\nClosing:\n'+traceback.format_exc())
            raise
    result.update({k:v for k,v in cell.items() if k!='iterations'},configured_iteration_limit=cell['iterations'],
        counts=dict(meter.count),phase_seconds=dict(meter.seconds),cache_info=cached.cache_info()._asdict(),
        quota=quota.snapshot(),task_loading_s=loading,unaccepted_B_at_end=controller.unaccepted,
        queue_cursor_at_end=controller.cursor,queue_remaining_at_end=None if controller.queue is None else len(controller.queue)-controller.cursor,
        removal_stream=dict(seed=cell['seed'],remove_count=10,policy='original uniform10; Q queue RNG independent'),
        Q_queue_seed=cell['seed']+10000)
    save(out/'cells'/(cell['id']+'.json'),result);quota.end_cell()
    if result['failure'] or not result['selected_incumbent_in_budget']:
        raise RuntimeError('failed neural cell '+cell['id']+': '+str(result['failure']))
    return result


def solve_classical(cell,quota,out):
    import profit_search as search
    old=search.alns_search;actual={}
    def tap(*a,**kw):
        result=old(*a,**kw);actual['iterations']=result['iterations'];return result
    with patch.object(search,'alns_search',tap):result=SHARED_CLASSICAL(cell,quota,out)
    result['configured_iteration_limit']=cell['iterations'];result['iterations']=actual['iterations']
    return result


def integrate(contexts,predictor,quota,out,ledger):
    from profit_core import ProfitTask
    from profit_search import repair,remove_customers
    proofs=[]
    for context in contexts:
        task=ProfitTask(context['case'],fold=0,role='train');quota.begin_cell('integration_'+context['case']);meter=Meter()
        with ExitStack() as stack:
            accounting.instrument(task,quota,meter,stack);provider=Provider('B',predictor,quota,meter)
            heat=provider.heatmap(task,context['routes'],context['removed'],'maskco_base',0)
            partial=remove_customers(context['routes'],context['removed']);deadline=time.perf_counter()+60
            rng=np.random.default_rng(4600+len(proofs));before=copy.deepcopy(rng.bit_generator.state)
            ledger['integration_rebuilds']+=1
            base=repair(task,partial,context['removed'],heatmap=heat,topk=8,regret=True,
                deadline=deadline,implementation='vectorized',fallback=False)
            bs=task.evaluate(base,audit=True);middle=copy.deepcopy(rng.bit_generator.state)
            ledger['integration_rebuilds']+=1
            zero=base_rebuild(task,partial,context['removed'],heat,deadline,removed_rng=rng)
            zs=task.evaluate(zero,audit=True);after=rng.bit_generator.state
            if base!=zero or abs(bs['net_benefit_U']-zs['net_benefit_U'])>EPS or before!=middle or middle!=after:
                raise ValueError('zero-joint B equivalence or RNG mismatch')
        proofs.append(dict(case=context['case'],status='PASS_ROUTES_AMOUNT_AND_RNG',routes=base,score=bs,
            rng_before=before,rng_after=after,counts=dict(meter.count),quota=quota.snapshot()))
        quota.end_cell()
    save(out/'integration_equivalence.json',dict(status='PASS_4_CONTEXTS_8_B_REBUILDS',contexts=proofs,forwards=4))


def aggregate(results,proof):
    per={};keys=('net_benefit_U','quality_loss_value_U','distance_km','refrigeration_cost_U','used_vehicles')
    for case in CASES:
        per[case]={}
        for arm in ARMS:
            rows=[r for r in results if r['case']==case and r['arm']==arm]
            if len(rows)!=3:raise ValueError('incomplete instance/arm block')
            per[case][arm]={k:float(np.mean([r['final'][k] for r in rows])) for k in keys}
    differences={name:{c:per[c][left]['net_benefit_U']-per[c][right]['net_benefit_U'] for c in CASES}
        for name,left,right in (('G_B','G','B'),('G_D','G','D'),('G_Q','G','Q'),('G_ALNS','G','ALNS'),('D_B','D','B'),('Q_B','Q','B'))}
    means={name:float(np.mean(list(rows.values()))) for name,rows in differences.items()}
    gates=dict(complete=len(results)==60,audit=proof['status']=='PASS_REQUIRED_STATES',mean_G_B_ge25=means['G_B']>=25,
        positive_three=sum(d>EPS for d in differences['G_B'].values())>=3,worst_ge_minus25=min(differences['G_B'].values())>=-25)
    return dict(status='COMPLETE',per_case=per,differences=differences,means=means,gates=gates,
        business_pass=all(gates.values()),guidance_pass=means['G_D']>=5 and means['G_Q']>=5,audit=proof,
        counts={a:{k:sum(r.get('counts',{}).get(k,0) for r in results if r['arm']==a)
            for k in sorted({k for r in results if r['arm']==a for k in r.get('counts',{})})} for a in ARMS},
        phase_seconds={a:{k:sum(r.get('phase_seconds',{}).get(k,0) for r in results if r['arm']==a)
            for k in sorted({k for r in results if r['arm']==a for k in r.get('phase_seconds',{})})} for a in ARMS})


def panel(plan,version,final,predictor,quota,out,ledger,deadline,progress,telemetry):
    folder=out/(version+('_final' if final else '_development'));folder.mkdir()
    for name in ('cells','candidates','actions','diagnostics'):(folder/name).mkdir()
    cells=matrix(version,final);save(folder/'matrix.json',cells);results=[]
    for cell in cells:
        telemetry.check();ledger['search_units_started']+=1
        if ledger['search_units_started']>180:raise RuntimeError('180 search launch cap')
        progress('cell_begin',id=cell['id'],ledger=ledger.copy())
        with protection(75,deadline):
            if cell['arm']=='ALNS':result=accounting.launch_child(cell,quota,folder,alns_environment(plan),Path(__file__).resolve())
            else:result=solve_neural(cell,predictor,quota,folder)
        ledger['search_units_complete']+=1;results.append(result)
        progress('cell_complete',id=cell['id'],U=result['final']['net_benefit_U'],ledger=ledger.copy(),quota=quota.snapshot())
    for case in CASES:
        for seed in ((4800,4801,4802) if final else (4700,4701,4702)):
            block=[r for r in results if r['case']==case and r['seed']==seed]
            if any(r['history'][0]['routes']!=block[0]['history'][0]['routes'] for r in block):raise ValueError('common initial solution differs')
    states=[dict(case=r['case'],routes=e['routes'],score=e['score']) for r in results for e in r['history']]
    states += [dict(case=r['case'],routes=r['routes'],score=r['final']) for r in results]
    started=time.perf_counter()
    try:
        with protection(5400-ledger['post_seconds'],deadline):proof=audit_states(states,quota,folder,'independent_verification')
    finally:ledger['post_seconds']+=time.perf_counter()-started
    report=aggregate(results,proof);save(folder/'summary.json',report)
    progress('final_complete' if final else 'version_complete',version=version,means=report['means'],audit=proof,ledger=ledger.copy())
    return report


def run(plan,out):
    from experiment_scope import Scope,restricted_scope
    begin=time.perf_counter();deadline=begin+(dt.datetime.fromisoformat(plan['worker_deadline_utc'])-dt.datetime.now(dt.timezone.utc)).total_seconds()
    ledger=dict(training=0,fits=0,new_labels=0,integration_rebuilds=0,maskco_forwards=0,
        search_units_started=0,search_units_complete=0,load_seconds=0.,post_seconds=0.,resource_wait_seconds=0.)
    quota=Quota(ledger);progress=progress_recorder(out,begin);guard=CapacityGuard(out,deadline);telemetry=None;stage='admission';gpu_start=None
    def fail_capacity(*_):raise RuntimeError(guard.failure or 'owned resource protection')
    signal.signal(signal.SIGUSR1,fail_capacity);guard.thread.start()
    try:
        with protection(max(.001,deadline-begin),deadline):
            waiting=time.perf_counter()
            while True:
                resource=resource_probe(plan['runtime']['cpu'],plan['runtime']['gpu_index'],out);jsonl(out/'admission.jsonl',resource)
                if resource_admitted(resource) and resource['gpu_uuid']==plan['runtime']['gpu_uuid']:break
                if time.perf_counter()-waiting>=1800:raise RuntimeError('WAITING_RESOURCE_LIMIT')
                time.sleep(min(60,1800-(time.perf_counter()-waiting)))
            ledger['resource_wait_seconds']=time.perf_counter()-waiting
            telemetry=Telemetry(plan['runtime']['cpu'],plan['runtime']['gpu_index'],out);telemetry.thread.start()
            with restricted_scope(Scope.from_dict(read(Path(plan['workspace'])/'scope.json'))):
                gpu_start=time.perf_counter()
                with protection(18000,deadline):
                    stage='load_and_integration';progress(stage+'_begin');started=time.perf_counter()
                    with protection(1800,deadline):
                        import jax
                        from profit_neural import CompiledPredictor,parameter_digest
                        jax.config.update('jax_default_matmul_precision','highest');frozen=out/'frozen';frozen.mkdir()
                        model,digest=load_frozen(plan,frozen);predictor=CompiledPredictor(model)
                        integrate(plan['integration_contexts'],predictor,quota,out,ledger)
                        ledger['load_seconds']=time.perf_counter()-started
                        save(out/'loading_integration_costs.json',dict(seconds=ledger['load_seconds'],forwards=4,real_B_rebuilds=8,
                            backend=jax.default_backend(),versions={n:importlib.metadata.version(n) for n in ('numpy','jax','jaxlib','flax','optax','psutil')}))
                    progress(stage+'_complete',ledger=ledger.copy(),quota=quota.snapshot())
                    development={}
                    for version in ('V1','V2'):
                        stage=version+'_development';development[version]=panel(plan,version,False,predictor,quota,out,ledger,deadline,progress,telemetry)
                    selected='V2' if development['V2']['means']['G_B']>development['V1']['means']['G_B']+EPS else 'V1'
                    save(out/'locked_selection.json',dict(selected=selected,pair_limit=8 if selected=='V1' else 24,
                        rule='four-case equal-weight G-B development mean; within1e-7 chooseV1',
                        development_means={v:development[v]['means']['G_B'] for v in development},configuration=plan,
                        source_manifest=read(Path(plan['workspace'])/'payload_manifest.json'),frozen_digest=digest))
                    progress('selected_for_final',selected=selected)
                    stage=selected+'_final';final=panel(plan,selected,True,predictor,quota,out,ledger,deadline,progress,telemetry)
                    if parameter_digest(model)!=digest:raise RuntimeError('frozen MASKCO parameters changed')
                    if not final['business_pass']:decision='STOP_ECONOMIC_SWAP_STAR_TWO_VERSION_RULE'
                    elif not final['guidance_pass']:decision='STOP_MASKCO_SWAP_STAR_GUIDANCE_RULE'
                    else:decision='PASS_ECONOMIC_MASKCO_SWAP_STAR_RULE'
                    telemetry.close();telemetry=None
                    ledger.update(worker_wall_seconds=time.perf_counter()-begin,GPU_allocated_seconds=time.perf_counter()-gpu_start)
                    save(out/'completion.json',dict(status='COMPLETE',decision=decision,selected=selected,development=development,
                        final=final,ledger=ledger,quota=quota.snapshot(),frozen_digest_before=digest,frozen_digest_after=parameter_digest(model),
                        base_budget=[16,5,4,4],validation_added=0,monitor='PAUSED'))
                    progress('complete',decision=decision,ledger=ledger.copy())
    except BaseException as exc:
        (out/'failure.log').write_text(traceback.format_exc(),encoding='utf-8')
        if stage=='load_and_integration':ledger['load_seconds']=time.perf_counter()-started
        ledger.update(worker_wall_seconds=time.perf_counter()-begin,
            GPU_allocated_seconds=None if gpu_start is None else time.perf_counter()-gpu_start)
        save(out/'completion.json',dict(status='NOT_COMPLETE',phase=stage,error=type(exc).__name__+': '+str(exc),
            ledger=ledger,quota=quota.snapshot(),base_budget=[16,5,4,4],monitor='PAUSED'))
        raise
    finally:
        guard.close()
        if telemetry is not None:telemetry.close()


def main():
    p=argparse.ArgumentParser();p.add_argument('--plan',type=Path);p.add_argument('--out',type=Path,required=True);p.add_argument('--alns',type=Path)
    a=p.parse_args()
    if a.alns:
        with patch.object(accounting,'Quota',Quota),patch.object(accounting,'solve_classical',solve_classical):
            # The existing child lifecycle owns the scope, snapshots and final usage receipt.
            accounting.child_main(read(a.alns),a.out)
        return
    plan=read(a.plan);bind_cpu(plan['runtime']['cpu']);a.out.mkdir(parents=True,exist_ok=False);run(plan,a.out)


if __name__=='__main__':main()
