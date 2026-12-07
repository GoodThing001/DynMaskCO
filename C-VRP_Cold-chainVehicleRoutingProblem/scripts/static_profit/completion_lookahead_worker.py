"""R1/R2 development and a single locked 36-cell comparison."""
import argparse
from contextlib import ExitStack
import datetime as dt
import importlib.metadata
import json
import os
from pathlib import Path
import subprocess
import sys
import time
import traceback
import shutil
from unittest.mock import patch
import numpy as np
sys.path.insert(0,str(Path(__file__).resolve().parents[1]))
from project_paths import validate_layout
from contextual_removal_worker import (instrument,CapacityGuard,audit_states,read,jsonl,Quota as PreviousQuota,solve_classical)
from completion_lookahead_repair import repair_with_completion_lookahead
from action_calibration_search import Meter,audited_offer
from action_calibration_mechanism_v2 import Provider
from economic_shortlist_phaseB import save,protection,bind_cpu,resource_probe,resource_admitted,Telemetry
from economic_destroy_worker import load_frozen,progress_recorder

CASES=('r101','r201','rc101','rc201');EPS=1e-7

def alns_environment(plan):
    return dict(os.environ,CUDA_VISIBLE_DEVICES='',JAX_PLATFORMS='cpu',
        STATIC_PROFIT_SCOPE_FILE=str(Path(plan['workspace'])/'scope.json'))

class Quota(PreviousQuota):
    def route(self,n=1):
        if self.first_failure:raise RuntimeError(self.first_failure)
        if self.cell_active and self.cell_requests+n>8000000:raise RuntimeError('8m per-unit request cap')
        if self.phase in ('post','closing'):
            if self.post_requests+n>4000000:raise RuntimeError('4m strict post/closing pool')
            self.post_requests+=n
        else:
            if self.core+n>400000000:raise RuntimeError('400m strict core pool')
            self.core+=n
        if self.cell_active:self.cell_requests+=n
        self.check_total()
    def independent_route(self,n=1):
        if self.independent+n>4000000:raise RuntimeError('4m independent pool')
        if self.cell_active and self.cell_requests+n>8000000:raise RuntimeError('8m unit audit-inclusive cap')
        self.independent+=n
        if self.cell_active:self.cell_requests+=n
        self.check_total()
    def check_total(self):
        if self.core+self.post_requests+self.independent>408000000:raise RuntimeError('408m total cap')

def matrix(version,final=False):
    arms=('B','R','ALNS') if final else ('B','Q','R','ALNS');seeds=(4400,4401,4402) if final else (4300,4301,4302)
    cells=[]
    for block,(case,seed) in enumerate((c,s) for c in CASES for s in seeds):
        shift=(block+(2 if version=='R2' and not final else 0))%len(arms)
        for arm in arms[shift:]+arms[:shift]:
            cells.append(dict(id=f'{version}_{"final" if final else "dev"}_{case}_{seed}_{arm}',case=case,seed=seed,
                arm=arm,version=version,regime='wall60',seconds=60,iterations=1000000,block=block))
    return cells

def solve(cell,predictor,quota,out):
    from profit_core import ProfitTask
    import profit_search as search
    import timed_search as timed
    started=time.perf_counter();task=ProfitTask(cell['case'],fold=0,role='train');loading_s=time.perf_counter()-started
    meter=Meter();provider=Provider(cell['arm'],predictor,quota,meter);quota.begin_cell(cell['id'])
    original_clock,original_repair=timed.SearchClock,timed.repair;holder={}
    paths=out/'paths'/(cell['id']+'.jsonl');candidates=out/'candidates'/(cell['id']+'.jsonl')
    branch_rng=(np.random.default_rng(cell['seed']+10000),np.random.default_rng(cell['seed']+20000))
    def emit(row):
        with meter.timing('online_output_s'):jsonl(candidates,dict(case=cell['case'],cell=cell['id'],**row))
    def emit_path(row):
        if 'completed_s' in row:row['completed_s']-=holder['clock'].start
        with meter.timing('path_output_s'):jsonl(paths,dict(mask=holder.get('mask',0),**row))
    with ExitStack() as stack:
        cached=instrument(task,quota,meter,stack)
        class Clock(original_clock):
            def __init__(self,*a,**kw):super().__init__(*a,**kw);holder['clock']=self
            def offer(self,routes,iteration):
                accepted=audited_offer(self,routes,iteration,emit)
                if accepted:holder['source']=tuple(tuple(r) for r in routes)
                return accepted
            def finish(self,method,iterations,**extra):
                save(out/'diagnostics'/(cell['id']+'_core.json'),dict(history=self.events,elapsed_s=self.elapsed(),failure=self.failure,counts=dict(meter.count),quota=quota.snapshot()))
                quota.phase='closing';return super().finish(method,iterations,**extra)
        def repair(task,partial,removed,**kwargs):
            quota.require_core();holder['mask']=holder.get('mask',0)+1
            with meter.timing('repair_all_paths_inclusive_s'):
                if cell['arm']=='B':
                    routes=original_repair(task,partial,removed,**kwargs)
                    meter.count['base_complete']+=1
                else:
                    routes,counts=repair_with_completion_lookahead(task,holder['source'],partial,removed,kwargs['heatmap'],kwargs['deadline'],
                        cell['version'],branch_rng,random_branch=cell['arm']=='Q',stats=kwargs.get('stats'),emit=emit_path)
                    for k,v in counts.items():
                        if k.endswith('_seconds'):meter.seconds[k]+=v
                        else:meter.count[k]+=v
            meter.count['complete_mask_returns']+=1
            score=task.last_evaluation if cell['arm']=='B' else task.evaluate(routes)
            emit(dict(kind='complete_candidate',routes=routes,score=score,completed_before_output_s=holder['clock'].elapsed()))
            if holder['clock'].elapsed()<=60:meter.count['mask_returns_in_budget']+=1
            return routes
        stack.enter_context(patch.object(timed,'SearchClock',Clock));stack.enter_context(patch.object(timed,'repair',repair))
        try:result=timed.guided_search(task,provider,'maskco_base',seconds=60,iterations=1000000,seed=cell['seed'],remove_count=10,topk=8)
        except BaseException as exc:
            clock=holder.get('clock');save(out/'diagnostics'/(cell['id']+'_exception.json'),dict(error=type(exc).__name__+': '+str(exc),
                history=clock.events if clock else [],counts=dict(meter.count),quota=quota.snapshot()));raise
    result.update(cell,counts=dict(meter.count),phase_seconds=dict(meter.seconds),cache_info=cached.cache_info()._asdict(),
        task_loading_s=loading_s,quota=quota.snapshot(),branch_streams=dict(customer=cell['seed']+10000,position=cell['seed']+20000))
    result['removal_stream']['policy']='original uniform remove10 stream; branch RNG independent; adaptive work routes may diverge'
    save(out/'cells'/(cell['id']+'.json'),result);quota.end_cell()
    if result['failure'] or not result['selected_incumbent_in_budget']:raise RuntimeError('failed main cell '+cell['id']+': '+str(result['failure']))
    return result

def integrate(contexts,predictor,quota,out,ledger,deadline):
    from profit_core import ProfitTask
    from profit_search import repair,remove_customers
    proofs=[]
    for context in contexts:
        task=ProfitTask(context['case'],fold=0,role='train');meter=Meter();quota.begin_cell('integration_'+context['case'])
        with ExitStack() as stack:
            instrument(task,quota,meter,stack);provider=Provider('B',predictor,quota,meter)
            heat=provider.heatmap(task,context['routes'],context['removed'],'maskco_base',0)
            partial=remove_customers(context['routes'],context['removed']);local_deadline=min(deadline,time.perf_counter()+60)
            ledger['integration_rebuilds']+=1
            baseline=repair(task,partial,context['removed'],heatmap=heat,topk=8,regret=True,deadline=local_deadline,implementation='vectorized',fallback=False)
            bs=task.evaluate(baseline,audit=True)
            ledger['integration_rebuilds']+=1
            rebuilt,counts=repair_with_completion_lookahead(task,context['routes'],partial,context['removed'],heat,local_deadline,'zero',(None,None),
                emit=lambda row:jsonl(out/'integration_paths.jsonl',dict(case=context['case'],**row)))
            rs=task.evaluate(rebuilt,audit=True)
            if baseline!=rebuilt or abs(bs['net_benefit_U']-rs['net_benefit_U'])>EPS:raise ValueError('zero-branch B equivalence failed')
        proofs.append(dict(case=context['case'],routes=baseline,score=bs,status='PASS_DISCRETE_TIES_AND_AMOUNT',counts=dict(meter.count),quota=quota.snapshot()))
        quota.end_cell()
    save(out/'integration_equivalence.json',dict(status='PASS_4_CONTEXTS_8_REBUILDS',contexts=proofs,maskco_forwards=4))
    return proofs

def aggregate(results,proof,final=False):
    arms=('B','R','ALNS') if final else ('B','Q','R','ALNS')
    keys=('net_benefit_U','quality_loss_value_U','distance_km','refrigeration_cost_U','used_vehicles')
    per={c:{} for c in CASES}
    for c in CASES:
        for a in arms:
            rows=[r for r in results if r['case']==c and r['arm']==a]
            if len(rows)!=3:raise ValueError('incomplete three-repeat block')
            per[c][a]={k:float(np.mean([r['final'][k] for r in rows])) for k in keys}
    diff={c:per[c]['R']['net_benefit_U']-per[c]['B']['net_benefit_U'] for c in CASES};mean=float(np.mean(list(diff.values())))
    gates=dict(complete=len(results)==(36 if final else 48),audit=proof['status']=='PASS_REQUIRED_STATES',
        R_B_ge25=mean>=25,positive_three=sum(d>0 for d in diff.values())>=3,worst_ge_minus25=min(diff.values())>=-25)
    return dict(status='COMPLETE',per_case=per,R_B=diff,mean_R_B=mean,mean_R_ALNS=float(np.mean([per[c]['R']['net_benefit_U']-per[c]['ALNS']['net_benefit_U'] for c in CASES])),
        mean_R_Q=None if final else float(np.mean([per[c]['R']['net_benefit_U']-per[c]['Q']['net_benefit_U'] for c in CASES])),
        gates=gates,passed=all(gates.values()),audit=proof,development_is_not_an_early_stop_gate=not final)

def panel(plan,version,final,predictor,quota,out,ledger,deadline,progress,telemetry):
    folder=out/(version+('_final' if final else '_development'));folder.mkdir()
    for name in ('paths','cells','diagnostics','candidates'):(folder/name).mkdir()
    cells=matrix(version,final);save(folder/'matrix.json',cells);results=[]
    inherited=plan.get('inherit_successful_cells',{}) if version=='R1' and not final else {}
    for cid,origin in inherited.items():
        for category in ('cells','candidates','paths','diagnostics'):
            source=Path(origin)/category
            for old in source.glob(cid+'*'):
                if old.is_file():shutil.copyfile(old,folder/category/old.name)
    if inherited:save(folder/'inherited_cells.json',inherited)
    for cell in cells:
        if cell['id'] in inherited:
            result=read(folder/'cells'/(cell['id']+'.json'))
            if result.get('failure') or not result.get('selected_incumbent_in_budget'):raise ValueError('inherited unit is not complete')
            results.append(result);progress('cell_inherited',id=cell['id'],origin=inherited[cell['id']]);continue
        telemetry.check();ledger['search_units_started']+=1
        ledger['launch_attempts_total']+=1
        if ledger['search_units_started']>132:raise RuntimeError('132 unit cap')
        progress('cell_begin',id=cell['id'],ledger=ledger.copy())
        with protection(75,deadline):
            if cell['arm']=='ALNS':
                request=folder/(cell['id']+'_request.json');save(request,dict(cell=cell))
                env=alns_environment(plan)
                with (folder/(cell['id']+'_child.log')).open('xb') as stream:
                    process=subprocess.Popen([sys.executable,'-B',str(Path(__file__).resolve()),'--alns',str(request),'--out',str(folder)],env=env,stdout=stream,stderr=subprocess.STDOUT)
                    try:code=process.wait(timeout=74)
                    except BaseException:process.kill();process.wait();raise
                if code:raise RuntimeError('ALNS subprocess failed '+cell['id'])
                result=read(folder/'cells'/(cell['id']+'.json'));usage=result['child_usage']
                quota.core+=usage['core_strict'];quota.post_requests+=usage['post_closing_strict'];quota.independent+=usage['independent'];quota.check_total()
            else:result=solve(cell,predictor,quota,folder)
        ledger['search_units_complete']+=1;results.append(result)
        progress('cell_complete',id=cell['id'],U=result['final']['net_benefit_U'],ledger=ledger.copy(),quota=quota.snapshot())
    for case in CASES:
        for seed in ((4400,4401,4402) if final else (4300,4301,4302)):
            block=[r for r in results if r['case']==case and r['seed']==seed]
            if any(r['history'][0]['routes']!=block[0]['history'][0]['routes'] for r in block):raise ValueError('common initializer changed')
    states=[dict(case=r['case'],routes=e['routes'],score=e['score']) for r in results for e in r['history']]
    states += [dict(case=r['case'],routes=r['routes'],score=r['final']) for r in results]
    start=time.perf_counter()
    with protection(3600-ledger['post_seconds'],deadline):proof=audit_states(states,quota,folder,'independent_verification')
    ledger['post_seconds']+=time.perf_counter()-start;report=aggregate(results,proof,final)
    report['counts']={a:{k:sum(r.get('counts',{}).get(k,0) for r in results if r['arm']==a)
        for k in sorted({k for r in results if r['arm']==a for k in r.get('counts',{})})} for a in ('B','Q','R') if a in {r['arm'] for r in results}}
    report['phase_seconds']={a:{k:sum(r.get('phase_seconds',{}).get(k,0) for r in results if r['arm']==a)
        for k in sorted({k for r in results if r['arm']==a for k in r.get('phase_seconds',{})})} for a in arms_in(results)}
    save(folder/'summary.json',report);progress('version_complete' if not final else 'final_complete',version=version,report=report,ledger=ledger.copy())
    return report

def arms_in(results):return tuple(sorted({r['arm'] for r in results}))

def run(plan,out):
    from experiment_scope import Scope,restricted_scope
    begin=time.perf_counter();deadline=begin+(dt.datetime.fromisoformat(plan['deadline_utc'])-dt.datetime.now(dt.timezone.utc)).total_seconds()
    ledger=dict(training=0,fits=0,new_labels=0,integration_rebuilds=0,maskco_forwards=0,search_units_started=0,search_units_complete=0,
        load_seconds=0.,post_seconds=0.,resource_wait_seconds=0.,launch_attempts_total=0)
    inherited=plan.get('inherited_accounting')
    if inherited:ledger.update(inherited['ledger'])
    quota=Quota(ledger);progress=progress_recorder(out,begin);guard=CapacityGuard(out,deadline);telemetry=None;stage='admission'
    if inherited:
        q=inherited['quota'];quota.core=q['core_strict'];quota.post_requests=q['post_closing_strict'];quota.independent=q['independent'];quota.forwards=q['forward_attempts']
    import signal
    def fail_capacity(*_):raise RuntimeError(guard.failure or 'capacity protection')
    signal.signal(signal.SIGUSR1,fail_capacity);guard.thread.start()
    try:
        with protection(max(.001,deadline-begin),deadline):
            waiting=time.perf_counter()
            while True:
                r=resource_probe(plan['runtime']['cpu'],plan['runtime']['gpu_index'],out);jsonl(out/'admission.jsonl',r)
                if resource_admitted(r) and r['gpu_uuid']==plan['runtime']['gpu_uuid']:break
                if time.perf_counter()-waiting>=1800:raise RuntimeError('WAITING_RESOURCE_LIMIT')
                time.sleep(min(60,1800-(time.perf_counter()-waiting)))
            ledger['resource_wait_seconds']+=time.perf_counter()-waiting
            telemetry=Telemetry(plan['runtime']['cpu'],plan['runtime']['gpu_index'],out);telemetry.thread.start()
            with restricted_scope(Scope.from_dict(read(Path(plan['workspace'])/'scope.json'))):
                stage='load_and_integration';progress(stage+'_begin');start=time.perf_counter();guard.gpu_start=start-(inherited['prior_gpu_seconds'] if inherited else 0.)
                with protection(1800-ledger['load_seconds'],deadline):
                    import jax
                    from profit_neural import CompiledPredictor,parameter_digest
                    jax.config.update('jax_default_matmul_precision','highest');frozen=out/'frozen';frozen.mkdir()
                    model,digest=load_frozen(plan,frozen);predictor=CompiledPredictor(model)
                    load_done=time.perf_counter()
                    if inherited:
                        prior=read(Path(plan['inherit_outputs'])/'integration_equivalence.json')
                        if prior['status']!='PASS_4_CONTEXTS_8_REBUILDS':raise ValueError('inherited zero-branch check not passed')
                        save(out/'integration_equivalence.json',dict(prior,inherited_from=plan['inherit_outputs'],new_rebuilds=0))
                        from profit_core import ProfitTask,partial_batch
                        from profit_neural import predict
                        context=plan['integration_contexts'][0];task=ProfitTask(context['case'],fold=0,role='train');meter=Meter()
                        with ExitStack() as stack:
                            instrument(task,quota,meter,stack);batch,_=partial_batch(task,context['routes'],context['removed'],'maskco_base');quota.forward();predict(predictor,batch)
                    else:proofs=integrate(plan['integration_contexts'],predictor,quota,out,ledger,deadline)
                    ledger['load_seconds']+=time.perf_counter()-start
                    save(out/'loading_integration_costs.json',dict(load_only_s=load_done-start,load_JIT_and_integration_s=ledger['load_seconds'],
                        warmup='one resume train forward; zero extra rebuilds' if inherited else 'first of4 authorized integration forwards; no additional warmup',
                        versions={n:importlib.metadata.version(n) for n in ('numpy','jax','jaxlib','flax','optax','psutil')},backend=jax.default_backend()))
                progress(stage+'_complete',ledger=ledger.copy(),quota=quota.snapshot())
                development={}
                for version in ('R1','R2'):
                    stage=version+'_development';development[version]=panel(plan,version,False,predictor,quota,out,ledger,deadline,progress,telemetry)
                selected='R2' if development['R2']['mean_R_B']>development['R1']['mean_R_B']+EPS else 'R1'
                manifest=read(Path(plan['workspace'])/'payload_manifest.json')
                save(out/'locked_selection.json',dict(selected=selected,rule='highest four-case mean R-B; within1e-7 selectR1',
                    development={v:development[v]['mean_R_B'] for v in development},configuration=plan,
                    code_identity={n:h for n,h in manifest.items() if n.endswith(('completion_lookahead_repair.py','completion_lookahead_worker.py'))},
                    original_frozen_digest=digest))
                progress('selected_for_final',selected=selected,mean_R_B={v:development[v]['mean_R_B'] for v in development})
                stage=selected+'_final';final=panel(plan,selected,True,predictor,quota,out,ledger,deadline,progress,telemetry)
                if parameter_digest(model)!=digest:raise RuntimeError('frozen MASKCO changed')
                telemetry.close();telemetry=None;ledger['worker_wall_seconds']=time.perf_counter()-begin;ledger['GPU_allocated_seconds']=time.perf_counter()-guard.gpu_start
                decision='PASS_COMPLETION_LOOKAHEAD_FINAL_RULE' if final['passed'] else 'STOP_COMPLETION_LOOKAHEAD_TWO_VERSION_RULE'
                save(out/'completion.json',dict(status='COMPLETE',decision=decision,selected=selected,ledger=ledger,quota=quota.snapshot(),
                    training=0,fits=0,new_labels=0,validation_added=0,base_budget=[16,5,4,4],final=final,development=development,
                    frozen_digest_before=digest,frozen_digest_after=parameter_digest(model)))
                progress('complete',decision=decision,ledger=ledger.copy())
    except BaseException as exc:
        (out/'failure.log').write_text(traceback.format_exc(),encoding='utf-8')
        save(out/'completion.json',dict(status='NOT_COMPLETE',phase=stage,error=type(exc).__name__+': '+str(exc),ledger=ledger,quota=quota.snapshot(),worker_elapsed_s=time.perf_counter()-begin))
        raise
    finally:
        guard.close()
        if telemetry is not None:telemetry.close()

def main():
    parser=argparse.ArgumentParser();parser.add_argument('--plan',type=Path);parser.add_argument('--out',type=Path,required=True);parser.add_argument('--alns',type=Path);a=parser.parse_args()
    if a.alns:
        request=read(a.alns);q=Quota({});result=solve_classical(request['cell'],q,a.out);result['child_usage']=q.snapshot()
        (a.out/'cells'/(request['cell']['id']+'.json')).write_text(json.dumps(result),encoding='utf-8');return
    plan=read(a.plan);bind_cpu(plan['runtime']['cpu']);a.out.mkdir(parents=True,exist_ok=False);run(plan,a.out)

if __name__=='__main__':main()
