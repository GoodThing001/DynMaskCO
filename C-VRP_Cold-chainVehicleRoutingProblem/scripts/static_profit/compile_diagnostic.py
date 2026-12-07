"""Compile the existing Trainer update graph without executing an update."""
import argparse
import collections
import datetime
import importlib.metadata as md
import json
import logging
import os
from pathlib import Path
import subprocess
import sys
import time


def read(path):return json.loads(Path(path).read_text(encoding='utf-8'))
def save(path,value):
    path=Path(path);path.parent.mkdir(parents=True,exist_ok=True)
    with path.open('x',encoding='utf-8') as f:
        json.dump(value,f,ensure_ascii=False,indent=2,allow_nan=False);f.flush();os.fsync(f.fileno())


class Stages:
    def __init__(self,out):self.out,self.start=Path(out),time.perf_counter()
    def emit(self,name,**extra):
        row=dict(stage=name,utc=datetime.datetime.now(datetime.timezone.utc).isoformat(),
            monotonic=time.perf_counter(),elapsed_s=time.perf_counter()-self.start,optimizer_updates=0,**extra)
        save(self.out/(name+'.json'),row)
        with (self.out/'events.jsonl').open('a',encoding='utf-8') as f:
            f.write(json.dumps(row,ensure_ascii=False)+'\n');f.flush();os.fsync(f.fileno())
        print(json.dumps(row,ensure_ascii=False),flush=True)
        return row


class CacheObserver(logging.Handler):
    def __init__(self):super().__init__();self.active=False;self.messages=[];self.events=collections.Counter()
    def emit(self,record):
        if self.active:self.messages.append(record.getMessage())
    def event(self,name,**kwargs):
        if self.active:self.events[name]+=1


def lower_compile(trainer,args,stages,observer):
    if trainer.steps!=0:raise ValueError('optimizer already advanced')
    stages.emit('lower_start')
    lowered=trainer._step.lower(*args)
    stages.emit('lower_end')
    text=lowered.as_text()
    (stages.out/'lowered_graph.mlir').write_text(text,encoding='utf-8')
    stages.emit('compile_start')
    observer.active=True
    try:compiled=lowered.compile()
    finally:observer.active=False
    stages.emit('compile_end')
    if trainer.steps!=0:raise ValueError('optimizer changed during compilation')
    return compiled


def worker(plan,mode,out):
    stages=Stages(out)
    stages.emit('data_prepare_start',mode=mode,cpu_affinity=sorted(os.sched_getaffinity(0)))
    from experiment_scope import Scope,restricted_scope,artifact_json
    from profit_core import ProfitTask,partial_batch
    policy=read(plan['policy'])
    with restricted_scope(Scope.from_dict(policy)):
        rows=artifact_json(plan['teacher'],'teachers')
        if len(rows)!=1:raise ValueError('exactly the registered first teacher required')
        row=rows[0];identity=row['task']
        if (identity['case'],identity['fold'],identity['role'])!=('rc108',0,'train'):raise ValueError('first-batch scope mismatch')
        task=ProfitTask(identity['case'],fold=0,role='train',**identity['condition'])
        if task.identity()!=identity:raise ValueError('source task identity changed')
        routes=tuple(tuple(r) for r in row['routes']);task.evaluate(routes,audit=True)
        batch,_=partial_batch(task,routes,plan['first_mask'],'maskco_base')
        import numpy as np
        np.savez(out/'batch.npz',**batch)
        stages.emit('data_prepare_end',task=identity,teacher_index=180,mask=plan['first_mask'])
        stages.emit('model_initialization_start',seed=2000,precision='default',autotune_level=4)
        import jax
        import jax.numpy as jnp
        from profit_neural import ProfitMaskCO,Trainer,parameter_count
        jax.config.update('jax_default_matmul_precision','default')
        observer=CacheObserver();logging.getLogger('jax._src.compiler').addHandler(observer)
        jax.monitoring.register_event_listener(observer.event)
        model=ProfitMaskCO('maskco_base','maskco_256',2000);trainer=Trainer(model)
        converted={k:jnp.asarray(v) for k,v in batch.items()}
        args=(trainer.state,trainer.opt_state,converted);jax.block_until_ready(args)
        before=[np.asarray(v).copy() for v in jax.tree_util.tree_leaves((trainer.state,trainer.opt_state))]
        stages.emit('model_initialization_end',parameters=parameter_count(model),steps=trainer.steps)
        compiled=lower_compile(trainer,args,stages,observer)
        memory=None;memory_error=None
        try:
            estimate=compiled.memory_analysis()
            if estimate is not None:
                memory={k:int(getattr(estimate,k)) for k in dir(estimate) if k.endswith('_in_bytes') and isinstance(getattr(estimate,k),(int,np.integer))}
        except Exception as exc:memory_error=type(exc).__name__+': '+str(exc)
        after=[np.asarray(v) for v in jax.tree_util.tree_leaves((trainer.state,trainer.opt_state))]
        unchanged=len(before)==len(after) and all(np.array_equal(a,b) for a,b in zip(before,after))
        if trainer.steps!=0 or not unchanged:raise ValueError('model/optimizer state changed')
        target_hits=[m for m in observer.messages if "Persistent compilation cache hit for 'jit_update'" in m]
        target_misses=[m for m in observer.messages if "PERSISTENT COMPILATION CACHE MISS for 'jit_update'" in m]
        save(out/'completion.json',dict(status='COMPILE_COMPLETED_NO_UPDATE',mode=mode,optimizer_updates=0,
            trainer_step_calls=0,compiled_update_calls=0,model_and_optimizer_arrays_unchanged=unchanged,
            target_update_cache_hits=target_hits,target_update_cache_misses=target_misses,
            cache_events=dict(observer.events),cache_messages=observer.messages,
            actual_target_cache_hit=bool(target_hits) and observer.events['/jax/compilation_cache/cache_hits']>0,
            compiler_memory_estimate_bytes=memory,memory_estimate_error=memory_error,
            memory_estimate_is_training_measured_peak=False,wall_s=time.perf_counter()-stages.start,
            cpu_affinity=sorted(os.sched_getaffinity(0)),versions={n:md.version(n) for n in ('jax','jaxlib','flax','optax','numpy','psutil')},
            flags={n:os.environ.get(n) for n in ('JAX_PLATFORMS','CUDA_VISIBLE_DEVICES','XLA_FLAGS','JAX_COMPILATION_CACHE_DIR','OMP_NUM_THREADS','OPENBLAS_NUM_THREADS','MKL_NUM_THREADS')}))
        stages.emit('export_end',mode=mode,actual_target_cache_hit=bool(target_hits),optimizer_arrays_unchanged=unchanged)


def run_child(planpath,mode,out,cores,total_deadline,log,phase_cap):
    import psutil
    started=time.perf_counter()
    command=['taskset','-c',','.join(map(str,cores)),sys.executable,'-B',str(Path(__file__)),
        '--phase',mode,'--plan',str(planpath),'--out',str(out)]
    reason=None;returncode=None
    with log.open('x',encoding='utf-8') as handle:
        process=subprocess.Popen(command,stdout=handle,stderr=subprocess.STDOUT)
        while process.poll() is None:
            now=time.perf_counter()
            deadline=min(total_deadline-20,started+phase_cap)
            if mode=='cold':
                marker=out/'compile_start.json'
                if marker.exists():
                    try:deadline=min(deadline,read(marker)['monotonic']+1800)
                    except json.JSONDecodeError:pass
                else:deadline=min(deadline,started+250)
            if now>=deadline:
                reason='COMPILE_OR_PREPARATION_PROTECTION' if mode=='cold' else 'CACHE_CHECK_300S_PROTECTION'
                descendants=psutil.Process(process.pid).children(recursive=True)
                for child in reversed(descendants):
                    try:child.kill()
                    except psutil.NoSuchProcess:pass
                process.kill();process.wait();returncode=process.returncode;break
            time.sleep(.2)
        if returncode is None:returncode=process.wait()
    record=dict(mode=mode,command=command,affinity=cores,exit_code=124 if reason else returncode,
        original_process_returncode=returncode,protection_reason=reason,wall_s=time.perf_counter()-started)
    save(out.parent/(mode+'_process.json'),record)
    if record['exit_code']!=0:raise RuntimeError(mode+' failed: '+str(record))
    if not (out/'completion.json').exists():raise RuntimeError(mode+' missing completion')


def controller(plan,planpath,out):
    from crossfold import Resources
    import psutil
    started=time.perf_counter();deadline=started+2400
    cache=Path(plan['cache']);cache.mkdir(exist_ok=False)
    save(out/'identity.json',dict(protocol=plan['protocol'],cpu_affinity=sorted(os.sched_getaffinity(0)),
        cache_initially_empty=not any(cache.iterdir()),plan=plan,optimizer_updates=0,training=False,searches=0))
    with Resources() as resources:
        try:
            cores=sorted(os.sched_getaffinity(0))
            if len(cores)!=4:raise ValueError('cold compile requires four admitted logical CPUs')
            run_child(planpath,'cold',out/'cold',cores,deadline,out/'cold.log',2050)
            cold=read(out/'cold/completion.json')
            if cold['optimizer_updates'] or cold['compiled_update_calls']:raise ValueError('update executed')
            usage=psutil.cpu_percent(interval=.5,percpu=True)
            warm_cores=[core for core in cores if usage[core]<10]
            if not warm_cores:raise RuntimeError('no available single CPU for cache validation')
            run_child(planpath,'warm',out/'warm',[warm_cores[0]],deadline,out/'warm.log',300)
            import numpy as np
            warm=read(out/'warm/completion.json')
            with np.load(out/'cold/batch.npz') as a,np.load(out/'warm/batch.npz') as b:
                if set(a.files)!=set(b.files) or not all(np.array_equal(a[k],b[k]) for k in a.files):raise ValueError('cold/warm batch mismatch')
            graphs_equal=(out/'cold/lowered_graph.mlir').read_text()==(out/'warm/lowered_graph.mlir').read_text()
            save(out/'completion.json',dict(status='COMPILE_DIAGNOSTIC_COMPLETED',cold_compile_completed=True,
                cache_check_completed=True,actual_cache_hit=warm['actual_target_cache_hit'],lowered_graphs_text_equal=graphs_equal,
                optimizer_updates=0,Trainer_step_calls=0,compiled_update_calls=0,checkpoints=0,
                cold_affinity=cores,warm_affinity=[warm_cores[0]],total_worker_s=time.perf_counter()-started,
                retries=0,main_training_resumed=False,validation_added=0))
        except Exception as exc:
            save(out/'failure.json',dict(status='STOP_NO_RETRY',error=type(exc).__name__+': '+str(exc),wall_s=time.perf_counter()-started,
                optimizer_updates=0,main_training_resumed=False,validation_added=0));raise
        finally:save(out/'resources.json',resources.report())


def main():
    p=argparse.ArgumentParser();p.add_argument('--phase',choices=['all','cold','warm'],required=True)
    p.add_argument('--plan',type=Path,required=True);p.add_argument('--out',type=Path,required=True);a=p.parse_args()
    a.out.mkdir(parents=True,exist_ok=False);plan=read(a.plan)
    if plan['status']!='ACTIVE_COMPILE_ONLY':raise ValueError('compile-only authorization required')
    if a.phase=='all':controller(plan,a.plan,a.out)
    else:worker(plan,a.phase,a.out)


if __name__=='__main__':main()
