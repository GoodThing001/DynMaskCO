"""Single CONFIRM worker; numerical operators remain the frozen Split copies."""
import argparse
from contextlib import ExitStack
import datetime as dt
import gc
import hashlib
import os
from pathlib import Path
import shutil
import signal
import sys
import time
import traceback
from canonical_split_runtime import *
from canonical_split_plan import validate,WARM
from canonical_split_bindings import meter_new,launch_alns,audit_cell,solve_alns

def remote_qualification(plan):
    from experiment_scope import Scope
    w=Path(plan['paths']['workspace']);scope=Scope.from_dict(read(w/'scope.json'))
    expected={(c['fold'],c['role'],c['case']) for c in plan['cells']}|{(f,'train',c) for f,c in WARM.items()}
    if scope.allowed!=frozenset(expected) or len(scope.artifacts)!=1:raise ValueError('scope role/checkpoint binding')
    if scope.operations!=frozenset(('initialize','infer','warmup','search')):raise ValueError('scope operations')
    for cp in plan['checkpoints'].values():
        p=Path(cp['remote_directory']);raw=(p/'checkpoint.json').read_bytes()
        if hashlib.sha256(raw).hexdigest()!=cp['metadata_sha256']:raise ValueError('checkpoint metadata identity')
        record=read(p/'checkpoint.json')
        if record['steps']!=1440 or record['model']['seed']!=cp['train_seed'] or record['files']!=cp['files']:raise ValueError('checkpoint endpoint')
        if not (p/'weights.npz').is_file():raise FileNotFoundError(str(p/'weights.npz'))
    if not all(hasattr(signal,k) for k in ('SIGALRM','SIGUSR1','setitimer')):raise RuntimeError('Linux signal qualification')
    inherited=Path(plan['paths']['workspace'])/'inherited/attempt01/C'
    if not all((inherited/name).is_file() for name in ('terminal.json.gz','receipt.json','identity.json','progress.json')):
        raise FileNotFoundError('attempt01 inherited C search record')
    return 'PASS_ROUTE_DISPERSAL_SPLIT_ATTEMPT02_ENTRY'

def produce(out,kind,rid,before,quota,meter,*,status,history=None,error=None,extra=None):
    cost=delta(before,quota.snapshot())
    record=dict(status=status,id=rid,cost=cost,counts=dict(meter.count) if meter is not None else None,
        phase_seconds=dict(meter.seconds) if meter is not None else None,history=history,error=error,
        phase=quota.phase,utc=dt.datetime.now(dt.timezone.utc).isoformat())
    if extra:record.update(extra)
    target=out/'loads'/(rid+'.json') if kind=='load' else out/'cells'/rid/'receipt.json'
    write(target,record,new=True)
    append(out/'receipts.jsonl',dict(kind=kind,id=rid,cost=cost,status=status))
    return record

def load(cp,quota,out,deadline,ledger):
    start=time.perf_counter();before=quota.snapshot();meter=None;success=False;error=None;record=None;warm_routes=None
    cid=cp['id'];ledger['load_sessions']+=1
    if ledger['load_sessions']>1:raise RuntimeError('one f0_r0 loading session protection')
    quota.begin('load_'+cid,domain='prep',limits=dict(prep_strict=20000,independent=1000,forward_attempts=2))
    try:
        with protection(min(1800,1800-ledger['load_seconds']),deadline):
            from profit_core import ProfitTask,partial_batch,digest,SCHEMA,CONFIG,FREEZE
            from experiment_scope import checkpoint_metadata
            from profit_neural import ProfitMaskCO,load_tree,CompiledPredictor,predict
            from completion_lookahead_accounting import instrument
            from flax import nnx
            import jax
            import numpy as np
            jax.config.update('jax_default_matmul_precision','highest')
            meter=meter_new();p=Path(cp['remote_directory']);record=checkpoint_metadata(p)
            if (record['feature_schema']!=SCHEMA or record['model_sha256']!=digest(CONFIG) or record['research_lock_sha256']!=digest(FREEZE)
                or digest(p/'weights.npz')!=cp['files']['weights.npz']):raise ValueError('frozen checkpoint identity')
            model=ProfitMaskCO(**record['model']);state=load_tree(p/'weights.npz',nnx.state(model,nnx.Param));nnx.update(model,state)
            predictor=CompiledPredictor(model);jax.block_until_ready(predictor.state)
            task=ProfitTask(WARM[cp['fold']],fold=cp['fold'],role='train')
            with ExitStack() as stack:
                instrument(task,quota,meter,stack)
                warm_routes=task.initial();batch,_=partial_batch(task,warm_routes,tuple(range(1,11)),'maskco_base')
                quota.forward();meter.count['forward_attempts']+=1;compiled=predict(predictor,batch);meter.count['forward_completed']+=1
                quota.forward();meter.count['forward_attempts']+=1;eager=predict(model,batch);meter.count['forward_completed']+=1
                if not np.allclose(compiled,eager,rtol=3e-4,atol=3e-4):raise ValueError('compiled/eager mismatch')
            success=True;return predictor
    except BaseException:
        error=traceback.format_exc();raise
    finally:
        ledger['load_seconds']+=time.perf_counter()-start
        try:produce(out,'load',cid,before,quota,meter,status='PASS' if success else 'FAILED',error=error,
            extra=dict(metadata=record,warmup_routes=warm_routes,optimizer_read=False,elapsed_s=time.perf_counter()-start))
        finally:quota.end()
        if success and ledger['load_seconds']>1800:raise TimeoutError('1800 loading protection')

def solve_neural(cell,predictor,quota,out):
    before=quota.snapshot();meter=None;recorder=None;result=None;error=None;success=False
    holder={}
    quota.begin(cell['id'],domain='online',limits=cell_limits(cell['arm']))
    try:
        from profit_core import ProfitTask
        from action_calibration_mechanism_v2 import Provider
        from completion_lookahead_accounting import instrument
        from split_search import run_online_cell
        meter=meter_new();recorder=recorder_type()(out/'cells'/cell['id'],cell)
        with ExitStack() as stack:
            def factory():
                task=ProfitTask(cell['case'],fold=cell['fold'],role=cell['role']);instrument(task,quota,meter,stack);holder['task']=task;return task
            def closing():quota.phase='closing'
            result=run_online_cell(factory,Provider('B',predictor,quota,meter),'maskco_base',seconds=60,iterations=1000000,
                seed=cell['search_seed'],mode=cell['arm'],recorder=recorder,snapshot_consumption=quota.snapshot,enter_closing=closing)
        success=True;return result
    except BaseException:
        error=traceback.format_exc();raise
    finally:
        history=result['history'] if result is not None else None
        if history is None and recorder is not None and (recorder.directory/'progress.json').exists():history=read(recorder.directory/'progress.json')['history']
        try:produce(out,'search',cell['id'],before,quota,meter,status='COMPLETE' if success else 'FAILED',history=history,error=error)
        finally:quota.end()

class Backend:
    def load(self,*args):return load(*args)
    def release(self,predictors):predictors.clear();gc.collect()
    def solve(self,cell,predictors,quota,out,plan):
        return launch_alns(cell,quota,out,plan) if cell['arm']=='ALNS' else solve_neural(cell,predictors[cell['checkpoint_id']],quota,out)
    def audit(self,*args):return audit_cell(*args)


def inherit_c(plan,out,backend,quota):
    cell=plan['cells'][0]
    source=Path(plan['paths']['workspace'])/'inherited/attempt01/C'
    target=out/'cells'/cell['id']
    shutil.copytree(source,target)
    original=read(target/'identity.json');prior=read(target/'terminal.json.gz')
    if (original['id']!=cell['id'] or original['case']!=cell['case'] or
        original['search_seed']!=cell['search_seed'] or
        original['checkpoint_id']!='f0_r0' or prior['failure'] or
        prior['timing']['budget_s']!=60 or not prior['selected_incumbent_in_budget'] or
        any(h['elapsed_s']>60 for h in prior['history'])):
        raise ValueError('inherited C search identity or budget endpoint')
    summary=backend.audit(cell,prior,quota,out)
    write(out/'inherited_C.json',dict(source_attempt='attempt01',cell=cell['id'],
        original_search_finished_s=prior['timing']['search_finished_s'],
        original_cost=plan['history']['old_C_cost'],audit=summary),new=True)
    return summary

def run(plan,out):
    validate(plan,authorized=True);remote_qualification(plan)
    out=Path(out);out.mkdir(parents=True,exist_ok=False)
    for name in ('cells','children','loads','audit'):(out/name).mkdir()
    quota=Pools(plan['limits']);backend=Backend();predictors={}
    ledger=dict(load_sessions=0,historical_load_sessions=1,load_seconds=0.,
        historical_load_seconds=plan['history']['old_load_s'],post_seconds=0.,
        cell_outer_seconds=0.,historical_cell_outer_seconds=plan['history']['old_cell_outer_s'],
        search_starts=0,historical_search_starts=2,complete_cells=0,
        inherited_C_audited=False,online_seconds=0.,historical_online_seconds=60.)
    deadline=time.perf_counter()+(dt.datetime.fromisoformat(plan['worker_deadline_utc'])-dt.datetime.now(dt.timezone.utc)).total_seconds()
    guard=Guard(plan['paths']['root'],out,deadline,plan['runtime']['cpu']);stage='INHERITED_C_AUDIT';current=None
    def status():write(out/'campaign_state.json',dict(stage=stage,current_cell=current,ledger=ledger,quota=quota.snapshot(),utc=dt.datetime.now(dt.timezone.utc).isoformat()))
    signal.signal(signal.SIGUSR1,lambda *_:(_ for _ in ()).throw(RuntimeError(guard.failure or 'owned control stop')))
    signal.signal(signal.SIGTERM,lambda *_:(_ for _ in ()).throw(RuntimeError('outer protection termination')))
    guard.thread.start()
    try:
        current=plan['cells'][0]['id']
        started=time.perf_counter()
        with protection(1800,deadline): inherited_summary=inherit_c(plan,out,backend,quota)
        ledger['post_seconds']+=time.perf_counter()-started
        ledger['inherited_C_audited']=True
        status();stage='load';current=None
        with protection(1800-plan['history']['old_load_s'],deadline):
            predictors['f0_r0']=backend.load(plan['checkpoints']['f0_r0'],quota,out,deadline,ledger)
        status()
        new_cells=plan['cells'][1:]
        for index,cell in enumerate(new_cells):
            current=cell['id']
            stage='DEVELOP_search'
            remaining=len(new_cells)-index
            if deadline-time.perf_counter()<remaining*60+1800:
                raise TimeoutError('remaining matrix and independent audit cannot fit before recovery reserve')
            if ledger['search_starts']>=303:raise RuntimeError('303 new search starts protection')
            ledger['search_starts']+=1;status();start=time.perf_counter()
            try:
                with protection(min(68,20672-plan['history']['old_cell_outer_s']-ledger['cell_outer_seconds']),deadline):r=backend.solve(cell,predictors,quota,out,plan)
                if r['failure'] or not r['selected_incumbent_in_budget'] or any(e['elapsed_s']>60 for e in r['history']):raise ValueError('invalid budget endpoint')
                if r['timing']['search_finished_s']<60 and r['iterations']>=1000000:raise ValueError('work limit before 60 seconds')
                ledger['complete_cells']+=1;ledger['online_seconds']+=60
            finally:ledger['cell_outer_seconds']+=time.perf_counter()-start;status()
        backend.release(predictors);stage='DEVELOP_audit';start=time.perf_counter();summaries=[inherited_summary]
        try:
            with protection(1800,deadline):
                for cell in new_cells:
                    current=cell['id'];r=read(out/'cells'/cell['id']/'terminal.json.gz')
                    summaries.append(backend.audit(cell,r,quota,out))
                    if size_tree(out/'audit')>512*2**20:raise RuntimeError('audit output capacity')
                from canonical_split_report import reconstruct,development_decision
                accounting=reconstruct(out,quota.snapshot(),plan)
                if accounting['status']!='PASS':raise ValueError('fee closure: '+str(accounting['issues']))
                decision=development_decision(plan['cells'],summaries,accounting_closed=True,out=out)
                if decision['status']!='COMPLETE':raise ValueError('incomplete confirmation')
                write(out/'DEVELOP_decision.json',decision,new=True)
        finally:ledger['post_seconds']+=time.perf_counter()-start
        write(out/'completion.json',dict(status='COMPLETE',decision=decision['decision'],ledger=ledger,quota=quota.snapshot(),accounting=accounting,confirmation=decision),new=True)
    except BaseException:
        write(out/'failure.json',dict(status='NOT_COMPLETE',stage=stage,current_cell=current,raw_error=traceback.format_exc(),ledger=ledger,quota=quota.snapshot()),new=True)
        raise
    finally:guard.close();status()

def alns_child(plan,request,out):
    if request['approved_limits']!=plan['limits']:raise ValueError('parent/child budget identity')
    if set(request['remaining'])!=set(plan['limits']) or any(request['remaining'][k]>plan['limits'][k] for k in plan['limits']):raise ValueError('child remaining allocation')
    quota=Pools(request['remaining']);error=None
    signal.signal(signal.SIGTERM,lambda *_:(_ for _ in ()).throw(RuntimeError('parent bounded termination')))
    try:solve_alns(request,out,quota)
    except BaseException:error=traceback.format_exc();raise
    finally:write(out/'children'/(request['cell']['id']+'_usage.json'),dict(quota=quota.snapshot(),error=error,utc=dt.datetime.now(dt.timezone.utc).isoformat()),new=True)

def main():
    p=argparse.ArgumentParser();p.add_argument('--plan',required=True);p.add_argument('--out');p.add_argument('--check-local',action='store_true');p.add_argument('--check-only',action='store_true');p.add_argument('--alns')
    a=p.parse_args();plan=read(a.plan)
    if a.check_local:print(validate(plan));return 0
    validate(plan,authorized=True)
    scripts=Path(plan['paths']['workspace'])/'C-VRP_Cold-chainVehicleRoutingProblem/scripts';sys.path.insert(0,str(scripts));sys.path.insert(0,str(scripts/'static_profit'))
    if a.check_only:
        if Path(a.out).exists():raise FileExistsError('outputs must not exist before launch')
        print(remote_qualification(plan));return 0
    if a.alns:alns_child(plan,read(a.alns),Path(a.out));return 0
    try:run(plan,a.out)
    except BaseException:
        if not Path(a.out).exists():write(Path(plan['paths']['root'])/'startup_failure.json',dict(status='NOT_COMPLETE',raw_error=traceback.format_exc()),new=True)
        raise
    return 0

if __name__=='__main__':raise SystemExit(main())
