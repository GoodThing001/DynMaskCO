"""Preregistered fixed-recipe DEVELOPMENT validation. No outer-test entry point."""
import argparse
import importlib.metadata as md
import json
import os
from pathlib import Path
import platform
import subprocess
import sys
import threading
import time


def dump(path, value):
    Path(path).write_text(json.dumps(value, indent=2, ensure_ascii=False, allow_nan=False)+'\n', encoding='utf-8')


class Resources:
    """Observed process-tree peaks, sampled, not claimed to be exact OS maxima."""
    def __init__(self):
        self.stop = threading.Event()
        self.rows = []
        self.thread = threading.Thread(target=self.sample, daemon=True)

    def sample(self):
        import psutil
        root = psutil.Process()
        while not self.stop.is_set():
            try:
                processes = [root]+root.children(recursive=True)
                pids = {p.pid for p in processes}
                rss = sum(p.memory_info().rss for p in processes if p.is_running())
                gpu = None
                if os.environ.get('JAX_PLATFORMS') == 'cuda':
                    result = subprocess.run(['nvidia-smi','--query-compute-apps=pid,used_gpu_memory',
                        '--format=csv,noheader,nounits'],capture_output=True,text=True,timeout=3)
                    if result.returncode == 0:
                        gpu = sum(float(row.split(',')[1]) for row in result.stdout.splitlines()
                                  if int(row.split(',')[0]) in pids)
                self.rows.append(dict(monotonic=time.perf_counter(),rss_bytes=rss,gpu_MiB=gpu))
            except Exception as exc:
                self.rows.append(dict(sampling_error=type(exc).__name__+': '+str(exc)))
            self.stop.wait(0.5)

    def __enter__(self):
        self.started=time.perf_counter(); self.thread.start(); return self

    def __exit__(self,*_):
        self.stop.set(); self.thread.join(timeout=5)

    def report(self):
        return dict(elapsed_s=time.perf_counter()-self.started,
            observed_peak_tree_rss_bytes=max((r.get('rss_bytes',0) for r in self.rows),default=0),
            observed_peak_own_gpu_MiB=max((r['gpu_MiB'] for r in self.rows if r.get('gpu_MiB') is not None),default=None),
            sampling='process tree RSS sum (shared pages may be counted twice); own PIDs only GPU MiB; 0.5s wait plus query time; sampled lower bound, monitoring overhead included',
            samples=self.rows)


def warmup_case(fold):
    from profit_core import fold_definition
    return fold_definition(fold)['train'][0]


def teachers(fold,out):
    from profit_core import ProfitTask,fold_definition
    from profit_search import vns_search,alns_search
    rows=[]; labels=[]
    for case in fold_definition(fold)['train']:
        task=ProfitTask(case,fold=fold,role='train')
        for profile in task.c['quality']['kinetic_sensitivity']:
            for minimum in (.8,.85):
                current=ProfitTask(case,fold=fold,role='train',profile=profile,minimum_quality=minimum)
                started=time.perf_counter()
                old=vns_search(current,seconds=.2,iterations=1000,seed=1000)
                upgraded=alns_search(current,seconds=1,iterations=100000,seed=1000,initial_routes=old['routes'])
                score=current.evaluate(upgraded['routes'],audit=True)
                if score['net_benefit_U'] < old['final']['net_benefit_U']-1e-7:
                    raise ValueError('teacher degradation')
                labels.append(dict(task=current.identity(),routes=upgraded['routes'],evaluation=score,
                    origin='fresh current-fold train VNS .2s/1000 then monotone ALNS 1s/100000; seed1000'))
                rows.append(dict(task=current.identity(),old=old['final'],upgraded=score,
                    vns_iterations=old['iterations'],alns_iterations=upgraded['iterations'],elapsed_s=time.perf_counter()-started))
                print(json.dumps(dict(phase='teacher',fold=fold,case=case,profile=profile,minimum=minimum)),flush=True)
    dump(out/'teachers.json',labels);dump(out/'teacher_generation.json',rows)


def neural(fold,out,checkpoint):
    import numpy as np
    import jax
    jax.config.update('jax_default_matmul_precision','highest')
    from profit_core import ProfitTask,fold_definition,partial_batch,digest
    from profit_neural import load_checkpoint,CompiledPredictor,predict
    from diagnostics import Provider
    from timed_search import guided_search,single_cpu_guard
    single_cpu_guard()
    started=time.perf_counter(); trainer,record=load_checkpoint(checkpoint)
    from flax import nnx
    jax.block_until_ready(nnx.state(trainer.model))
    loading=time.perf_counter()-started
    tasks=record['metadata']['training_tasks']
    expected=set(fold_definition(fold)['train'])
    if trainer.steps!=1440 or record['model']['variant']!='maskco_base' or record['model']['profile']!='maskco_256':
        raise ValueError('wrong fixed recipe checkpoint')
    if any(t['fold']!=fold or t['role']!='train' or t['case'] not in expected for t in tasks):
        raise ValueError('checkpoint cross-fold or role contamination')
    if {t['case'] for t in tasks}!=expected or len(tasks)!=6*len(expected):
        raise ValueError('checkpoint incomplete teachers')
    predictor=CompiledPredictor(trainer.model)
    warm=ProfitTask(warmup_case(fold),fold=fold,role='train')
    batch,_=partial_batch(warm,warm.initial(),tuple(range(1,11)),'maskco_base')
    started=time.perf_counter(); logits=predict(predictor,batch)
    warm_s=time.perf_counter()-started
    reference=predict(trainer.model,batch)
    np.testing.assert_allclose(logits,reference,rtol=3e-4,atol=3e-4)
    dump(out/'model_loading.json',dict(checkpoint=str(checkpoint),checkpoint_sha256=digest(checkpoint/'checkpoint.json'),
        files=record['files'],loading_s=loading,jit_and_train_only_warmup_s=warm_s,
        warmup_task=warm.identity(),max_logit_error=float(np.max(np.abs(logits-reference)))))
    for case in fold_definition(fold)['validation']:
        task=ProfitTask(case,fold=fold,role='validation')
        result=guided_search(task,Provider('trained_top8',predictor,predictor),'maskco_base',
            seconds=60,iterations=1000000,seed=1000,remove_count=10,topk=8)
        dump(out/(case+'_maskco_base.json'),result)
        print(json.dumps(dict(phase='validation',fold=fold,case=case,method='maskco_base',status=result['status'],final=result['final'])),flush=True)
    try: stats=jax.devices()[0].memory_stats()
    except Exception as exc: stats=dict(unavailable=type(exc).__name__)
    dump(out/'allocator_memory.json',stats)


def classical(fold,out):
    from profit_core import ProfitTask,fold_definition
    from timed_search import classical_search,single_cpu_guard
    single_cpu_guard()
    for case in fold_definition(fold)['validation']:
        for method in ('alns','vns'):
            result=classical_search(ProfitTask(case,fold=fold,role='validation'),method,
                seconds=60,iterations=1000000,seed=1000)
            dump(out/(case+'_'+method+'.json'),result)
            print(json.dumps(dict(phase='validation',fold=fold,case=case,method=method,status=result['status'],final=result['final'])),flush=True)


def main():
    p=argparse.ArgumentParser(description=__doc__)
    p.add_argument('--phase',choices=['pipeline','neural','classical'],required=True)
    p.add_argument('--fold',type=int,choices=range(4),required=True)
    p.add_argument('--out',type=Path,required=True)
    p.add_argument('--checkpoint',type=Path)
    p.add_argument('--teacher-file',type=Path,help='Fresh matching-fold labels generated on the authorized 3080 CPU; independently audited before use')
    args=p.parse_args()
    if args.phase!='classical' and args.fold==0: p.error('fold0 base exhausted: dev11 reuse only')
    from profit_core import verify_research_freeze,fold_definition,digest,EXTENSION_ROOT
    prereg=EXTENSION_ROOT/'configs/static_delivery/crossfold_prereg_v1.json'
    if digest(prereg)!=prereg.with_suffix('.sha256').read_text().split()[0]:raise ValueError('prereg hash')
    args.out.mkdir(parents=True,exist_ok=False)
    cpu=Path('/proc/cpuinfo').read_text().split('model name')[1].split('\n')[0].strip(' :\t') if Path('/proc/cpuinfo').exists() else platform.processor()
    identity=dict(phase=args.phase,fold=args.fold,roles=fold_definition(args.fold),seed=1000,
        formal_experiment=False,outer_test_cases_used=0,freeze=verify_research_freeze(),
        prereg_sha256=digest(prereg),cpu_model=cpu,affinity=sorted(os.sched_getaffinity(0)),
        versions={n:md.version(n) for n in ('jax','jaxlib','flax','optax','numpy','psutil')},python=platform.python_version(),
        native_sources={f.name:digest(f) for f in Path(__file__).parent.glob('*.py')})
    dump(args.out/'identity.json',identity)
    with Resources() as resources:
        try:
            if args.phase=='pipeline':
                if args.teacher_file is None:
                    teachers(args.fold,args.out)
                else:
                    from training_data import load_teachers
                    load_teachers(args.teacher_file,args.fold,fold_definition(args.fold)['train'])
                    (args.out/'teachers.json').write_bytes(args.teacher_file.read_bytes())
                    dump(args.out/'teacher_source.json',dict(path=str(args.teacher_file),sha256=digest(args.teacher_file),
                        generated_on='authorized 3080 Windows CPU; current fold train only; resource amendment v1'))
                cases=','.join(fold_definition(args.fold)['train'])
                command=[sys.executable,'-B',str(Path(__file__).with_name('run.py')),'train','--fold',str(args.fold),
                    '--cases',cases,'--variant','maskco_base','--profile','maskco_256','--backend','cuda','--threads','4',
                    '--steps','1440','--seed','1000','--teacher-file',str(args.out/'teachers.json'),'--sample-order','shuffled',
                    '--matmul-precision','highest','--out',str(args.out/'train')]
                started=time.perf_counter();subprocess.run(command,check=True)
                dump(args.out/'training_runtime.json',dict(elapsed_s=time.perf_counter()-started,command=command,
                    teachers=6*len(fold_definition(args.fold)['train']),samples=1440,
                    equivalent_traversals=1440/(6*len(fold_definition(args.fold)['train']))))
                env=dict(os.environ,OMP_NUM_THREADS='1',OPENBLAS_NUM_THREADS='1',MKL_NUM_THREADS='1')
                command=['taskset','-c',str(min(os.sched_getaffinity(0))),sys.executable,'-B',str(Path(__file__)),
                    '--phase','neural','--fold',str(args.fold),'--out',str(args.out/'validation'),
                    '--checkpoint',str(args.out/'train/maskco_base/checkpoint')]
                subprocess.run(command,check=True,env=env)
            elif args.phase=='neural':neural(args.fold,args.out,args.checkpoint)
            else:classical(args.fold,args.out)
            dump(args.out/'completion.json',dict(status='COMPLETE',freeze=verify_research_freeze()))
        except Exception as exc:
            dump(args.out/'failure.json',dict(status='FAILED',error=type(exc).__name__+': '+str(exc)))
            raise
        finally:dump(args.out/'resources.json',resources.report())


if __name__=='__main__':main()
