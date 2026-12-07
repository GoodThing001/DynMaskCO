"""Single authorized RBS development worker with recorded request pools."""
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

def checkpoint_record(cp):
    from experiment_scope import checkpoint_metadata
    p=Path(cp['remote_directory'])
    if not p.is_absolute():raise ValueError('absolute checkpoint directory required')
    return checkpoint_metadata(p)

def remote_qualification(plan):
    from experiment_scope import Scope,restricted_scope
    w=Path(plan['paths']['workspace']);scope=Scope.from_dict(read(plan['scope_file']))
    expected={(c['fold'],c['role'],c['case']) for c in plan['cells']}|{(f,'train',c) for f,c in WARM.items()}
    if scope.allowed!=frozenset(expected) or len(scope.artifacts)!=1:raise ValueError('scope role/checkpoint binding')
    if scope.operations!=frozenset(('initialize','infer','warmup','search')):raise ValueError('scope operations')
    catalog=read(w/'checkpoint_catalog.json')['checkpoints']
    for cp in plan['checkpoints'].values():
        source=next(c for c in catalog if c['id']==cp['id'])
        if any(cp[k]!=v for k,v in source.items()):raise ValueError('checkpoint catalog identity')
        p=Path(cp['remote_directory'])
        if scope.artifacts[0][2]!=cp['metadata_sha256']:raise ValueError('checkpoint metadata permission identity')
        with restricted_scope(scope):record=checkpoint_record(cp)
        if record['steps']!=1440 or record['model']['seed']!=cp['train_seed'] or record['files']!=cp['files']:raise ValueError('checkpoint endpoint')
        if not (p/'weights.npz').is_file() or not os.access(p/'weights.npz',os.R_OK):raise FileNotFoundError(str(p/'weights.npz'))
    if not all(hasattr(signal,k) for k in ('SIGALRM','SIGUSR1','setitimer')):raise RuntimeError('Linux signal qualification')
    import block_search,block_core,rbs_accounting
    if tuple(block_core.ARMS)!=('RBS_C','RBS_D_BLOCK','RBS_G_BLOCK','ALNS'):
        raise ValueError('RBS actual module identity')
    return 'PASS_RBS_ENTRY'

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
    start=time.perf_counter();before=quota.snapshot();meter=None;success=False;error=None;record=None;warm_routes=None;devices='UNKNOWN'
    cid=cp['id'];ledger['load_sessions']+=1
    if ledger['load_sessions']>1:raise RuntimeError('one f0_r0 loading session protection')
    quota.begin('load_'+cid,domain='prep',limits=dict(prep_strict=20000,independent=1000,forward_attempts=2))
    try:
        with protection(1800-ledger['load_seconds'],deadline):
            from profit_core import ProfitTask,partial_batch,digest,SCHEMA,CONFIG,FREEZE
            from profit_neural import ProfitMaskCO,load_tree,CompiledPredictor,predict
            from rbs_accounting import instrument
            from flax import nnx
            import jax
            import numpy as np
            jax.config.update('jax_default_matmul_precision','highest')
            meter=meter_new();p=Path(cp['remote_directory']);record=checkpoint_record(cp)
            devices=[dict(platform=d.platform,device_kind=d.device_kind,id=d.id) for d in jax.devices()]
            if not devices or any(d['platform']!='gpu' for d in devices):raise ValueError('authorized neural GPU backend required')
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
            extra=dict(metadata=record,warmup_routes=warm_routes,optimizer_read=False,elapsed_s=time.perf_counter()-start,
                devices=devices,cpu_affinity=sorted(os.sched_getaffinity(0)) if hasattr(os,'sched_getaffinity') else 'UNKNOWN'))
        finally:quota.end()
        if success and ledger['load_seconds']>1800:raise TimeoutError('loading stage protection')

def solve_neural(cell,predictor,quota,out):
    before=quota.snapshot();meter=None;recorder=None;result=None;error=None;success=False
    holder={}
    quota.begin(cell['id'],domain='online',limits=cell_limits(cell['arm']))
    try:
        from profit_core import ProfitTask
        from action_calibration_mechanism_v2 import Provider
        from rbs_accounting import instrument
        from block_search import run_online_cell
        meter=meter_new();recorder=recorder_type()(out/'cells'/cell['id'],cell)
        with ExitStack() as stack:
            def factory():
                task=ProfitTask(cell['case'],fold=cell['fold'],role=cell['role']);instrument(task,quota,meter,stack);holder['task']=task;return task
            def closing():quota.phase='closing'
            result=run_online_cell(factory,Provider('B',predictor,quota,meter),'maskco_base',seconds=60,iterations=1000000,
                seed=cell['search_seed'],mode=cell['arm'],case_index=cell['case_index'],recorder=recorder,snapshot_consumption=quota.snapshot,enter_closing=closing)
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
    def audit(self,*args,**kwargs):return audit_cell(*args,**kwargs)


def run(plan,out,*,backend=None,qualifier=None):
    worker_started=time.perf_counter()
    validate(plan,authorized=True);(qualifier or remote_qualification)(plan)
    out=Path(out);out.mkdir(parents=True,exist_ok=False)
    for name in ('cells','children','loads','audit'):(out/name).mkdir()
    quota=Pools(plan['limits']);backend=backend or Backend();predictors={}
    ledger=dict(load_sessions=0,load_seconds=0.,post_seconds=0.,cell_outer_seconds=0.,entry_qualification_s=time.perf_counter()-worker_started,
        search_starts=0,complete_cells=0,online_seconds=0.,matrix_overhead_s=0.,shared_used_s=0.,control_overhead_s=0.)
    plan=dict(plan,transport_spent_s=max(plan['transport_spent_s'],float(os.environ.get('RBS_TRANSPORT_SECONDS','0'))))
    deadline=worker_started+min(plan['worker_remaining_s'],float(os.environ.get('RBS_ALLOCATED_SECONDS',plan['worker_remaining_s'])))
    guard=Guard(plan['paths']['root'],out,deadline,plan['runtime']['cpu']);stage='load';current=None
    def status():
        ledger['worker_elapsed_s']=time.perf_counter()-worker_started
        ledger['control_overhead_s']=max(0.,ledger['worker_elapsed_s']-ledger['entry_qualification_s']-ledger['load_seconds']-ledger['post_seconds']-ledger['cell_outer_seconds'])
        ledger['shared_used_s']=ledger['control_overhead_s']
        write(out/'campaign_state.json',dict(stage=stage,current_cell=current,ledger=ledger,quota=quota.snapshot(),utc=dt.datetime.now(dt.timezone.utc).isoformat()))
    signal.signal(signal.SIGUSR1,lambda *_:(_ for _ in ()).throw(RuntimeError(guard.failure or 'owned control stop')))
    signal.signal(signal.SIGTERM,lambda *_:(_ for _ in ()).throw(RuntimeError('outer protection termination')))
    guard.thread.start()
    try:
        status()
        load_left=min(1800-plan['transport_spent_s']-ledger['entry_qualification_s'],deadline-time.perf_counter()-304*68-3600)
        if load_left<=0:raise TimeoutError('shared transport/qualification/loading deadline')
        with protection(load_left,deadline):
            predictors['f0_r0']=backend.load(plan['checkpoints']['f0_r0'],quota,out,deadline,ledger)
        ledger['shared_used_s']=ledger['control_overhead_s']
        status()
        for index,cell in enumerate(plan['cells']):
            current=cell['id']
            stage='DEVELOP_search'
            remaining=len(plan['cells'])-index
            status()
            if ledger['shared_used_s']>928:raise TimeoutError('shared control overhead protection')
            if deadline-time.perf_counter()<remaining*68+3600:
                raise TimeoutError('remaining matrix and independent audit cannot fit before recovery reserve')
            if ledger['search_starts']>=304:raise RuntimeError('304 search starts protection')
            ledger['search_starts']+=1;status();start=time.perf_counter();cell_ok=False
            try:
                with protection(68,deadline):r=backend.solve(cell,predictors,quota,out,plan)
                if r['failure'] or not r['selected_incumbent_in_budget'] or any(e['elapsed_s']>60 for e in r['history']):raise ValueError('invalid budget endpoint')
                if r['timing']['search_finished_s']<60 and r['iterations']>=1000000:raise ValueError('work limit before 60 seconds')
                elapsed=time.perf_counter()-start
                if elapsed>68 or ledger['matrix_overhead_s']+max(0.,elapsed-60)>2432 or ledger['shared_used_s']>928:
                    raise TimeoutError('completed computation exceeds cell/shared hard protection')
                cell_ok=True;ledger['complete_cells']+=1;ledger['online_seconds']+=60
            finally:
                elapsed=time.perf_counter()-start;ledger['cell_outer_seconds']+=elapsed
                ledger['matrix_overhead_s']+=max(0.,elapsed-60)
                ledger['shared_used_s']=ledger['control_overhead_s']
                status()
                write(out/'cells'/cell['id']/'controller_status.json',dict(status='COMPLETE' if cell_ok else 'NOT_COMPLETE',
                    elapsed_s=elapsed,authoritative_completion=True),new=True)
        backend.release(predictors);stage='DEVELOP_audit';start=time.perf_counter();summaries=[]
        try:
            with protection(3600,deadline):
                for cell in plan['cells']:
                    current=cell['id'];r=read(out/'cells'/cell['id']/'terminal.json.gz')
                    summaries.append(backend.audit(cell,r,quota,out))
                    if size_tree(out/'audit')>2*2**30:raise RuntimeError('audit output capacity')
                from canonical_split_report import reconstruct,development_decision
                accounting=reconstruct(out,quota.snapshot(),plan)
                if accounting['status']!='PASS':raise ValueError('fee closure: '+str(accounting['issues']))
                decision=development_decision(plan['cells'],summaries,accounting_closed=True,out=out)
                if decision['status']!='COMPLETE':raise ValueError('incomplete confirmation')
                write(out/'DEVELOP_decision.json',decision,new=True)
        finally:ledger['post_seconds']+=time.perf_counter()-start
        status()
        if ledger['shared_used_s']>928 or ledger['post_seconds']>3600 or ledger['matrix_overhead_s']>2432:raise TimeoutError('shared stage allowance')
        write(out/'completion.json',dict(status='COMPLETE',decision=decision['decision'],ledger=ledger,quota=quota.snapshot(),accounting=accounting,confirmation=decision),new=True)
    except BaseException:
        write(out/'failure.json',dict(status='NOT_COMPLETE',stage=stage,current_cell=current,raw_error=traceback.format_exc(),ledger=ledger,quota=quota.snapshot()),new=True)
        raise
    finally:guard.close();status()

def alns_child(plan,request,out):
    if request['approved_limits']!=plan['limits']:raise ValueError('parent/child budget identity')
    if set(request['remaining'])!=set(plan['limits']) or any(request['remaining'][k]>plan['limits'][k] for k in plan['limits']):raise ValueError('child remaining allocation')
    quota=Pools(request['remaining'],request['remaining_stages']);error=None
    signal.signal(signal.SIGTERM,lambda *_:(_ for _ in ()).throw(RuntimeError('parent bounded termination')))
    try:solve_alns(request,out,quota)
    except BaseException:error=traceback.format_exc();raise
    finally:write(out/'children'/(request['cell']['id']+'_usage.json'),dict(quota=quota.snapshot(),error=error,utc=dt.datetime.now(dt.timezone.utc).isoformat()),new=True)

def main(argv=None):
    p=argparse.ArgumentParser();p.add_argument('--plan',required=True);p.add_argument('--out');p.add_argument('--check-local',action='store_true');p.add_argument('--check-only',action='store_true');p.add_argument('--alns')
    a=p.parse_args(argv);plan=read(a.plan)
    if a.check_local:print(validate(plan));return 0
    validate(plan,authorized=True)
    scripts=Path(plan['paths']['workspace'])/'C-VRP_Cold-chainVehicleRoutingProblem/scripts';sys.path.insert(0,str(scripts));sys.path.insert(0,str(scripts/'static_profit'))
    if a.check_only:
        if Path(a.out).exists():raise FileExistsError('outputs must not exist before launch')
        print(remote_qualification(plan));return 0
    if plan.get('resume'):raise ValueError('continuation requires its detached entry')
    if a.alns:alns_child(plan,read(a.alns),Path(a.out));return 0
    try:run(plan,a.out)
    except BaseException:
        if not Path(a.out).exists():write(Path(plan['paths']['root'])/'startup_failure.json',dict(status='NOT_COMPLETE',raw_error=traceback.format_exc()),new=True)
        raise
    return 0

if __name__=='__main__':raise SystemExit(main())
