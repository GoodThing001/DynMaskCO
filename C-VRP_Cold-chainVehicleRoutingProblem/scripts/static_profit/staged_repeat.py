"""Explicit repeat02: staged compilation, original Trainer, unchanged panel."""
import argparse
import datetime
import json
import logging
import os
from pathlib import Path
import subprocess
import sys
import time

from fixed_repeat import read,save,root_seed,training_streams,train_scope
from compile_diagnostic import CacheObserver,lower_compile

CAPS={'prepare':1800,'load':300,'training':1800,'export':300}


class Progress:
    def __init__(self,out):self.out=Path(out);self.trainer=None;self.start=time.perf_counter()
    def emit(self,name,**extra):
        row=dict(stage=name,utc=datetime.datetime.now(datetime.timezone.utc).isoformat(),monotonic=time.perf_counter(),
            elapsed_s=time.perf_counter()-self.start,optimizer_updates=self.trainer.steps if self.trainer is not None else 0,**extra)
        path=self.out/(name+'.json');path.parent.mkdir(parents=True,exist_ok=True)
        with path.open('x',encoding='utf-8') as f:json.dump(row,f,ensure_ascii=False);f.flush();os.fsync(f.fileno())
        with (self.out/'events.jsonl').open('a',encoding='utf-8') as f:f.write(json.dumps(row,ensure_ascii=False)+'\n');f.flush();os.fsync(f.fileno())
        print(json.dumps(row,ensure_ascii=False),flush=True);return row


class Phase:
    def __init__(self,name,progress,*,now=time.perf_counter):
        self.name,self.progress,self.now=name,progress,now;self.start=now();self.deadline=self.start+CAPS[name]
        progress.emit(name+'_start',cap_s=CAPS[name],phase_start_monotonic=self.start,cpu_affinity=sorted(os.sched_getaffinity(0)))
    def check(self):
        if self.now()>self.deadline:raise TimeoutError(self.name+' protection exceeded')
    def finish(self,**extra):
        self.check();elapsed=self.now()-self.start
        self.progress.emit(self.name+'_end',phase_wall_s=elapsed,**extra);return elapsed


def cache_record(observer):
    hits=[m for m in observer.messages if "Persistent compilation cache hit for 'jit_update'" in m]
    misses=[m for m in observer.messages if "PERSISTENT COMPILATION CACHE MISS for 'jit_update'" in m]
    return dict(target_hits=hits,target_misses=misses,events=dict(observer.events),
        actual_target_hit=bool(hits) and observer.events['/jax/compilation_cache/cache_hits']>0)


def bind_precompiled(trainer,compiled,cache):
    if trainer.steps!=0 or not cache['actual_target_hit']:raise ValueError('fresh zero-step Trainer and actual target cache hit required')
    # This is the executable produced from this exact Trainer._step graph.
    # Trainer.step remains unchanged; its dispatch cannot initiate JIT compilation.
    trainer._step=compiled


def update_loop(trainer,teachers,indices,masks,progress,phase,*,batch_fn,sync,metrics_file):
    if trainer.steps!=0 or len(indices)!=1440 or len(masks)!=1440:raise ValueError('exact fresh 1440-update stream required')
    metrics=[]
    with metrics_file.open('x',encoding='utf-8') as f:
        for step,index in enumerate(indices):
            phase.check();task,routes=teachers[index];batch,_=batch_fn(task,routes,masks[step],'maskco_base')
            row=trainer.step(batch);sync((trainer.state,trainer.opt_state))
            if trainer.steps!=step+1 or row['step']!=step+1 or row['updated_parameter_leaves']<=0:raise ValueError('update counter/parameter change mismatch')
            phase.check();row.update(case=task.ins['name'],teacher_index=index);metrics.append(row)
            f.write(json.dumps(row)+'\n')
            if step==0 or (step+1)%120==0:
                f.flush();os.fsync(f.fileno());progress.emit('step_'+str(step+1),training_elapsed_s=phase.now()-phase.start,metrics=row)
        f.flush();os.fsync(f.fileno())
    sync((trainer.state,trainer.opt_state));phase.check()
    if trainer.steps!=1440:raise ValueError('not exactly 1440 optimizer updates')
    return metrics


def prepare_or_train(plan,spec,out,mode):
    progress=Progress(out);phase=Phase('prepare' if mode=='prepare' else 'load',progress)
    from experiment_scope import restricted_scope
    from profit_core import partial_batch,digest
    with restricted_scope(train_scope(plan,spec)):
        progress.emit('data_prepare_start')
        from training_data import load_teachers
        pool=plan['teachers'][str(spec['fold'])];teachers=load_teachers(pool['remote_path'],spec['fold'],spec['cases'])
        indices,masks=training_streams(len(teachers),1440,spec['train_seed'],spec['shuffle_seed'])
        if spec['id']=='f0_r0':
            first_reference=plan['first_batch_reference']
            if indices[0]!=first_reference['first_teacher_index'] or list(masks[0])!=first_reference['first_mask']:
                raise ValueError('registered f0_r0 first batch changed')
        task,routes=teachers[indices[0]];first,_=partial_batch(task,routes,masks[0],'maskco_base')
        progress.emit('data_prepare_end',teacher_count=len(teachers),first_teacher_index=indices[0],first_mask=masks[0],first_task=task.identity())
        progress.emit('model_initialization_start',seed=spec['train_seed'],precision='default')
        import jax
        import jax.numpy as jnp
        from profit_neural import ProfitMaskCO,Trainer,save_checkpoint,parameter_digest,parameter_count
        jax.config.update('jax_default_matmul_precision','default')
        model=ProfitMaskCO('maskco_base','maskco_256',spec['train_seed']);trainer=Trainer(model);progress.trainer=trainer
        args=(trainer.state,trainer.opt_state,{k:jnp.asarray(v) for k,v in first.items()});jax.block_until_ready(args)
        progress.emit('model_initialization_end',parameters=parameter_count(model))
        observer=CacheObserver();logging.getLogger('jax._src.compiler').addHandler(observer);jax.monitoring.register_event_listener(observer.event)
        compiled=lower_compile(trainer,args,progress,observer);proof=cache_record(observer)
        save(out/'target_cache.json',proof)
        phase.check()
        if mode=='prepare':
            seconds=phase.finish(cache=proof)
            save(out/'completion.json',dict(status='PREPARED_ZERO_UPDATES',steps=0,phase_s=seconds,cache=proof,**spec));return
        bind_precompiled(trainer,compiled,proof)
        before=parameter_digest(model)
        save(out/'training_plan.json',dict(**spec,steps=1440,teacher_indices=indices,masks=masks,
            teacher_file_sha256=digest(pool['remote_path']),teacher_count=len(teachers),equivalent_traversals=1440/len(teachers)))
        load_s=phase.finish(cache=proof,compiled_update_bound=True)
        observer.messages.clear();observer.events.clear();observer.active=True
        phase=Phase('training',progress)
        try:metrics=update_loop(trainer,teachers,indices,masks,progress,phase,batch_fn=partial_batch,
            sync=jax.block_until_ready,metrics_file=out/'training_metrics.jsonl')
        finally:observer.active=False
        training_s=phase.finish()
        target_during_training=cache_record(observer)
        if target_during_training['target_hits'] or target_during_training['target_misses']:
            raise ValueError('unexpected compilation-cache request during precompiled updates')
        phase=Phase('export',progress)
        if parameter_digest(model)==before:raise ValueError('parameters unchanged after 1440 steps')
        save_checkpoint(out/'checkpoint',trainer,dict(task=teachers[0][0].identity(),training_tasks=[t.identity() for t,_ in teachers],
            teacher_file_sha256=digest(pool['remote_path']),seed_identity=spec,development_only=True))
        save(out/'training_metrics.json',metrics);phase.check()
        export_s=phase.finish(checkpoint_metadata_sha256=digest(out/'checkpoint/checkpoint.json'))
        save(out/'completion.json',dict(status='COMPLETE_1440',steps=trainer.steps,**spec,teacher_count=len(teachers),
            parameter_count=parameter_count(model),training_update_s=training_s,load_s=load_s,export_s=export_s,
            total_training_job_s=time.perf_counter()-progress.start,extra_optimizer_updates=0,target_cache=proof,
            training_cache_requests=dict(observer.events),compiled_update_calls=1440,
            checkpoint_metadata_sha256=digest(out/'checkpoint/checkpoint.json')))


def supervised_deadline(mode,started,events):
    if mode=='prepare':return started+1800,'prepare'
    markers={r['stage']:r for r in events}
    for phase in ('export','training','load'):
        if phase+'_start' in markers:
            return min(started+2400,markers[phase+'_start']['phase_start_monotonic']+CAPS[phase]),phase
    return started+300,'load_process_startup'


def run_once(command,mode,out,log):
    import psutil
    started=time.perf_counter();reason=None
    with log.open('x',encoding='utf-8') as handle:
        process=subprocess.Popen(command,stdout=handle,stderr=subprocess.STDOUT)
        while process.poll() is None:
            path=out/'events.jsonl';events=[]
            if path.exists():
                lines=path.read_text().splitlines()
                for line in lines:
                    try:events.append(json.loads(line))
                    except json.JSONDecodeError:pass
            deadline,stage=supervised_deadline(mode,started,events)
            if time.perf_counter()>deadline:
                reason=stage+'_PROTECTION'
                for child in reversed(psutil.Process(process.pid).children(recursive=True)):
                    try:child.kill()
                    except psutil.NoSuchProcess:pass
                process.kill();process.wait();break
            time.sleep(.25)
        original=process.wait()
    record=dict(command=command,mode=mode,exit_code=124 if reason else original,original_process_returncode=original,
        reason=reason,wall_s=time.perf_counter()-started,attempt=1,automatic_retry=False)
    save(Path(str(log)+'.exit.json'),record)
    if record['exit_code']!=0:raise RuntimeError('stage failed, no retry: '+str(record))
    if not (out/'completion.json').exists():raise ValueError('missing stage completion')


def compile_resources(plan,out,spec):
    import psutil,shutil
    usage=psutil.cpu_percent(interval=.5,percpu=True)
    # Read the host allowance recorded before pinning the coordinator to one CPU.
    allowed=read(plan['resource_runtime'])['host_affinity']
    available=[i for i in allowed if i<92 and usage[i]<10]
    gpus=subprocess.check_output(['nvidia-smi','--query-gpu=uuid,memory.free','--format=csv,noheader,nounits'],text=True)
    uuid=read(plan['resource_runtime'])['gpu_uuid'];free=next(float(r.split(',')[1]) for r in gpus.splitlines() if r.split(',')[0].strip()==uuid)
    cores=available[-4:]
    save(out/(spec['id']+'_resource_admission.json'),dict(cpu_percent=usage,compile_cpus=cores,train_cpu=sorted(os.sched_getaffinity(0)),
        GPU_uuid=uuid,free_GPU_MiB=free,available_RAM_GiB=psutil.virtual_memory().available/2**30,disk_free_GiB=shutil.disk_usage(out).free/2**30,
        utc=datetime.datetime.now(datetime.timezone.utc).isoformat(),shared_GPU=True))
    if not cores or free<5120 or psutil.virtual_memory().available<8*2**30 or shutil.disk_usage(out).free<15*2**30:
        raise RuntimeError('resource admission unavailable; no stage started')
    return cores


def orchestrate(plan,planpath,out):
    from profit_core import verify_research_freeze,digest
    import fixed_repeat as fixed
    started=time.perf_counter();save(out/'initial_freeze.json',verify_research_freeze())
    for spec in plan['training']:
        cores=compile_resources(plan,out,spec);target=out/'training'/spec['id'];prep=out/'preparation'/spec['id']
        common=['--plan',str(planpath),'--fold',str(spec['fold']),'--repeat',str(spec['repeat'])]
        run_once(['taskset','-c',','.join(map(str,cores)),sys.executable,'-B',str(Path(__file__)),
            '--phase','prepare','--out',str(prep)]+common,'prepare',prep,out/(spec['id']+'_prepare.log'))
        run_once([sys.executable,'-B',str(Path(__file__)),'--phase','train','--out',str(target)]+common,
            'train',target,out/(spec['id']+'_train.log'))
        print(json.dumps(dict(phase='train_complete',id=spec['id'],steps=read(target/'completion.json')['steps'],
            completed_utc=datetime.datetime.now(datetime.timezone.utc).isoformat())),flush=True)
    save(out/'checkpoint_lock_before_evaluation.json',{s['id']:dict(metadata_sha256=digest(out/'training'/s['id']/'checkpoint/checkpoint.json'),
        files=read(out/'training'/s['id']/'checkpoint/checkpoint.json')['files']) for s in plan['training']})
    for fold in range(4):
        cap=3*120+75*sum(r['fold']==fold for r in plan['cells'])+30
        fixed.child(['--phase','search','--plan',str(planpath),'--out',str(out),'--fold',str(fold)],cap,out/f'fold{fold}_search.log')
        print(json.dumps(dict(phase='search_fold_complete',fold=fold)),flush=True)
    env=dict(os.environ,JAX_PLATFORMS='cpu',CUDA_VISIBLE_DEVICES='')
    fixed.child(['--phase','audit','--plan',str(planpath),'--out',str(out)],7200,out/'independent_audit.log',env=env)
    save(out/'final_freeze.json',verify_research_freeze())
    save(out/'completion.json',dict(status='COMPLETE_CONDITIONAL_REPEATED_PANEL_REPEAT02',training=12,solves=705,
        total_worker_s=time.perf_counter()-started,formal_test=False,automatic_next_experiment=False))


def main():
    p=argparse.ArgumentParser();p.add_argument('--phase',choices=['all','prepare','train'],required=True)
    p.add_argument('--plan',type=Path,required=True);p.add_argument('--out',type=Path,required=True)
    p.add_argument('--fold',type=int);p.add_argument('--repeat',type=int);a=p.parse_args();plan=read(a.plan)
    if plan['execution_batch']!='repeat02' or plan['status']!='ACTIVE_ONE_SHOT_CONDITIONAL_EVALUATION':raise ValueError('repeat02 authorization required')
    a.out.mkdir(parents=True,exist_ok=False)
    if a.phase!='prepare':
        from timed_search import single_cpu_guard
        single_cpu_guard()
    elif not 1<=len(os.sched_getaffinity(0))<=4:raise ValueError('at most four compile CPUs')
    from crossfold import Resources
    import importlib.metadata as md
    save(a.out/'identity.json',dict(phase=a.phase,cpu_affinity=sorted(os.sched_getaffinity(0)),
        versions={n:md.version(n) for n in ('jax','jaxlib','flax','optax','numpy','psutil')},
        flags={n:os.environ.get(n) for n in ('JAX_PLATFORMS','CUDA_VISIBLE_DEVICES','XLA_FLAGS','JAX_COMPILATION_CACHE_DIR','OMP_NUM_THREADS','OPENBLAS_NUM_THREADS','MKL_NUM_THREADS')},
        started_utc=datetime.datetime.now(datetime.timezone.utc).isoformat()))
    start=time.perf_counter()
    with Resources() as resources:
        try:
            if a.phase=='all':orchestrate(plan,a.plan,a.out)
            else:
                spec=next(r for r in plan['training'] if r['fold']==a.fold and r['repeat']==a.repeat)
                if spec['train_seed']!=root_seed(a.fold,a.repeat):raise ValueError('training seed mismatch')
                prepare_or_train(plan,spec,a.out,a.phase)
        except Exception as exc:
            save(a.out/'failure.json',dict(status='STOP_NO_RETRY',phase=a.phase,error=type(exc).__name__+': '+str(exc),wall_s=time.perf_counter()-start));raise
        finally:save(a.out/'resources.json',resources.report())


if __name__=='__main__':main()
