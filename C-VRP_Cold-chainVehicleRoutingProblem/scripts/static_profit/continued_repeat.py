"""Repeat03 continuation: six inherited weights, six new models, original panel."""
import argparse
import datetime
import hashlib
import importlib.metadata as md
import json
import os
from pathlib import Path
import shutil
import subprocess
import sys
import time

import fixed_repeat as fixed
import staged_repeat as staged
from fixed_repeat import read,save


class WaitingResourceLimit(RuntimeError):pass


class ResourceQueue:
    def __init__(self,out,*,limit=43200,interval=60,now=time.perf_counter,sleep=time.sleep):
        self.out=Path(out);self.limit=limit;self.interval=interval;self.now=now;self.sleep=sleep;self.waited=0.

    def record(self,status,label,snapshot):
        row=dict(status=status,unit=label,cumulative_queue_s=self.waited,queue_limit_s=self.limit,
            utc=datetime.datetime.now(datetime.timezone.utc).isoformat(),snapshot=snapshot)
        with (self.out/'resource_queue.jsonl').open('a',encoding='utf-8') as f:
            f.write(json.dumps(row)+'\n');f.flush();os.fsync(f.fileno())
        print(json.dumps(row),flush=True)

    def admit(self,label,probe):
        while True:
            started=self.now();snapshot=probe();self.waited+=self.now()-started
            if self.waited>=self.limit:
                self.record('WAITING_RESOURCE_LIMIT',label,snapshot)
                raise WaitingResourceLimit(label)
            if snapshot['admitted']:
                self.record('RESOURCE_ADMITTED',label,snapshot);return snapshot
            self.record('WAITING_RESOURCE',label,snapshot)
            started=self.now();self.sleep(min(self.interval,self.limit-self.waited));self.waited+=self.now()-started


def resource_snapshot(plan,out,compile_needed):
    import psutil
    runtime=read(plan['resource_runtime']);usage=psutil.cpu_percent(interval=.5,percpu=True)
    available=[i for i in runtime['host_affinity'] if i<92 and usage[i]<10]
    cores=available[-4:];cpu=runtime['single_cpu'];uuid=runtime['gpu_uuid']
    rows=subprocess.check_output(['nvidia-smi','--query-gpu=uuid,memory.free','--format=csv,noheader,nounits'],text=True)
    free=next(float(r.split(',')[1]) for r in rows.splitlines() if r.split(',')[0].strip()==uuid)
    processes=subprocess.check_output(['nvidia-smi','--query-compute-apps=gpu_uuid,pid,process_name,used_memory','--format=csv,noheader'],text=True)
    ram=psutil.virtual_memory().available/2**30;disk=shutil.disk_usage(out).free/2**30
    return dict(admitted=free>=5120 and ram>=8 and disk>=15 and cpu in available and (bool(cores) or not compile_needed),
        GPU_uuid=uuid,free_GPU_MiB=free,available_RAM_GiB=ram,disk_free_GiB=disk,single_cpu=cpu,
        single_cpu_percent=usage[cpu],compile_cpus=cores,cpu_percent=usage,shared_GPU=True,resident_processes=processes)


def file_digest(path):
    h=hashlib.sha256()
    with Path(path).open('rb') as f:
        for block in iter(lambda:f.read(1048576),b''):h.update(block)
    return h.hexdigest()


def verify_inherited(plan):
    receipts=[]
    for item in plan['inherited_checkpoints']:
        spec=next(s for s in plan['training'] if s['id']==item['id']);directory=Path(item['remote_directory'])
        meta_path=directory/'checkpoint.json';meta=read(meta_path);parent=directory.parent
        assert file_digest(meta_path)==item['metadata_sha256']
        assert meta['model']==dict(variant='maskco_base',profile='maskco_256',seed=spec['train_seed']) and meta['steps']==1440
        assert meta['metadata']['seed_identity']==spec
        assert meta['metadata']['teacher_file_sha256']==plan['teachers'][str(spec['fold'])]['sha256']
        assert meta['metadata']['training_tasks']==plan['teachers'][str(spec['fold'])]['tasks']
        assert meta['files']==item['files']
        for name,h in item['files'].items():assert file_digest(directory/name)==h
        completion=read(parent/'completion.json');assert completion['steps']==1440
        initialization=read(parent/'model_initialization_start.json');assert initialization['precision']=='default'
        receipts.append(dict(id=item['id'],checkpoint=str(directory),metadata_sha256=item['metadata_sha256'],
            files=item['files'],steps=1440,seed=spec['train_seed'],training_precision='default',inference_precision='highest',
            optimizer_loaded=False,optimizer_updates=0,teacher_sha256=meta['metadata']['teacher_file_sha256']))
    if len(receipts)!=6:raise ValueError('six inherited checkpoints required')
    return dict(status='PASS_INHERITED_SIX_READ_ONLY',checkpoints=receipts)


def remaining(plan,out):
    return dict(inherited_models=[s['id'] for s in plan['inherited_checkpoints']],
        completed_new_models=[s for s in plan['new_training_ids'] if (out/'training'/s/'completion.json').exists()],
        not_completed_new_models=[s for s in plan['new_training_ids'] if not (out/'training'/s/'completion.json').exists()],
        not_completed_cell_ids=[c['id'] for c in plan['cells'] if not (out/'cells'/f"cell_{c['id']:04d}.json").exists()])


def orchestrate(plan,planpath,out):
    from profit_core import verify_research_freeze
    started=time.perf_counter();queue=ResourceQueue(out)
    save(out/'initial_freeze.json',verify_research_freeze())
    save(out/'inherited_verification.json',verify_inherited(plan))
    try:
        for spec in [s for s in plan['training'] if s['id'] in plan['new_training_ids']]:
            admission=queue.admit(spec['id'],lambda:resource_snapshot(plan,out,True))
            target=out/'training'/spec['id'];prep=out/'preparation'/spec['id']
            common=['--plan',str(planpath),'--fold',str(spec['fold']),'--repeat',str(spec['repeat'])]
            staged.run_once(['taskset','-c',','.join(map(str,admission['compile_cpus'])),sys.executable,'-B',str(Path(__file__)),
                '--phase','prepare','--out',str(prep)]+common,'prepare',prep,out/(spec['id']+'_prepare.log'))
            staged.run_once([sys.executable,'-B',str(Path(__file__)),'--phase','train','--out',str(target)]+common,
                'train',target,out/(spec['id']+'_train.log'))
            print(json.dumps(dict(phase='new_train_complete',id=spec['id'],steps=read(target/'completion.json')['steps'])),flush=True)
        lock={}
        for spec in plan['training']:
            path=fixed.checkpoint_directory(plan,out,spec['fold'],spec['repeat']);meta=read(path/'checkpoint.json')
            assert meta['steps']==1440 and meta['model']['seed']==spec['train_seed']
            lock[spec['id']]=dict(path=str(path),metadata_sha256=file_digest(path/'checkpoint.json'),files=meta['files'],
                origin='repeat02' if spec['id'] not in plan['new_training_ids'] else 'repeat03')
        assert len(lock)==12
        save(out/'checkpoint_lock_before_evaluation.json',lock)
        for fold in range(4):
            queue.admit(f'fold{fold}_search',lambda:resource_snapshot(plan,out,False))
            cap=3*120+75*sum(r['fold']==fold for r in plan['cells'])+30
            fixed.child(['--phase','search','--plan',str(planpath),'--out',str(out),'--fold',str(fold)],cap,out/f'fold{fold}_search.log')
        env=dict(os.environ,JAX_PLATFORMS='cpu',CUDA_VISIBLE_DEVICES='')
        fixed.child(['--phase','audit','--plan',str(planpath),'--out',str(out)],7200,out/'independent_audit.log',env=env)
        save(out/'final_freeze.json',verify_research_freeze())
        save(out/'completion.json',dict(status='COMPLETE_CONDITIONAL_REPEATED_PANEL_REPEAT03',inherited_models=6,new_models=6,
            training=12,solves=705,total_worker_s=time.perf_counter()-started,queue_s=queue.waited,formal_test=False))
    except WaitingResourceLimit:
        save(out/'waiting_resource_limit.json',dict(status='WAITING_RESOURCE_LIMIT',primary_metric_status='NOT_COMPLETE',**remaining(plan,out)))
        raise
    finally:
        save(out/'queue_accounting.json',dict(queue_s=queue.waited,limit_s=43200,worker_wall_s=time.perf_counter()-started))


def main():
    parser=argparse.ArgumentParser();parser.add_argument('--phase',choices=['all','prepare','train'],required=True)
    parser.add_argument('--plan',type=Path,required=True);parser.add_argument('--out',type=Path,required=True)
    parser.add_argument('--fold',type=int);parser.add_argument('--repeat',type=int);a=parser.parse_args();plan=read(a.plan)
    if plan['execution_batch']!='repeat03' or plan['status']!='ACTIVE_ONE_SHOT_CONDITIONAL_EVALUATION':raise ValueError('repeat03 authorization required')
    if a.phase!='all' and f'f{a.fold}_r{a.repeat}' not in plan['new_training_ids']:raise ValueError('inherited model cannot train')
    a.out.mkdir(parents=True,exist_ok=False)
    if a.phase!='prepare':
        from timed_search import single_cpu_guard
        single_cpu_guard()
    elif not 1<=len(os.sched_getaffinity(0))<=4:raise ValueError('at most four compile CPUs')
    from crossfold import Resources
    save(a.out/'identity.json',dict(phase=a.phase,batch='repeat03',cpu_affinity=sorted(os.sched_getaffinity(0)),
        versions={n:md.version(n) for n in ('jax','jaxlib','flax','optax','numpy','psutil')},
        flags={n:os.environ.get(n) for n in ('JAX_PLATFORMS','CUDA_VISIBLE_DEVICES','XLA_FLAGS','JAX_COMPILATION_CACHE_DIR','OMP_NUM_THREADS','OPENBLAS_NUM_THREADS','MKL_NUM_THREADS')},
        started_utc=datetime.datetime.now(datetime.timezone.utc).isoformat()))
    started=time.perf_counter()
    with Resources() as resources:
        try:
            if a.phase=='all':orchestrate(plan,a.plan,a.out)
            else:
                spec=next(s for s in plan['training'] if s['fold']==a.fold and s['repeat']==a.repeat)
                if spec['train_seed']!=fixed.root_seed(a.fold,a.repeat):raise ValueError('training seed mismatch')
                staged.prepare_or_train(plan,spec,a.out,a.phase)
        except Exception as exc:
            save(a.out/'failure.json',dict(status='WAITING_RESOURCE_LIMIT' if isinstance(exc,WaitingResourceLimit) else 'STOP_NO_RETRY',
                phase=a.phase,error=type(exc).__name__+': '+str(exc),wall_s=time.perf_counter()-started));raise
        finally:save(a.out/'resources.json',resources.report())


if __name__=='__main__':main()
