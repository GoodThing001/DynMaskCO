"""One admitted single-CPU route-pool worker with stage and RSS protection."""
import os
for _key in ('OMP_NUM_THREADS','OPENBLAS_NUM_THREADS','MKL_NUM_THREADS','NUMEXPR_NUM_THREADS','VECLIB_MAXIMUM_THREADS'):
    os.environ[_key]='1'
os.environ['CUDA_VISIBLE_DEVICES']='';os.environ['JAX_PLATFORMS']='cpu'
import datetime
import importlib.metadata
import json
from pathlib import Path
import platform
import shutil
import subprocess
import sys
import time
import traceback
from runtime import save,read

ROOT=Path(__file__).resolve().parents[1];OUT=ROOT/'outputs'
WORKER=ROOT/'source/pool_worker.py'


def main():
    if OUT.exists():raise FileExistsError('Exclusive output exists')
    OUT.mkdir();start=time.perf_counter();exitcode=1;failure=None;process=None
    telemetry=dict(peak_tree_RSS_bytes=0,maximum_observed_OS_threads=0)
    try:
        import psutil
        own=psutil.Process()
        if own.cpu_affinity()!=[1]:raise RuntimeError('launcher must be bound to CPU1')
        resource=dict(admission_attempts=1,cpu=1,launcher_affinity=own.cpu_affinity(),
            available_RAM_bytes=psutil.virtual_memory().available,free_disk_bytes=shutil.disk_usage(str(ROOT)).free,
            cpu_model=next((r.split(':',1)[1].strip() for r in Path('/proc/cpuinfo').read_text().splitlines() if r.startswith('model name')),platform.processor()),
            platform=platform.platform(),python=sys.version,environment={k:os.environ.get(k) for k in (
                'CUDA_VISIBLE_DEVICES','JAX_PLATFORMS','OMP_NUM_THREADS','OPENBLAS_NUM_THREADS','MKL_NUM_THREADS','NUMEXPR_NUM_THREADS','VECLIB_MAXIMUM_THREADS')},
            dependency_versions={k:importlib.metadata.version(k) for k in ('numpy','scipy','psutil')},
            native_threads=1,GPU=False,tree_RSS_cap_bytes=4*1024**3,utc=datetime.datetime.now(datetime.timezone.utc).isoformat())
        resource['admitted']=resource['available_RAM_bytes']>=4*1024**3 and resource['free_disk_bytes']>=1024**3
        save(OUT/'resource.json',resource)
        if not resource['admitted']:raise RuntimeError('one-shot RAM/disk admission failed')
        deployment=read(ROOT/'deployment_completion.json')
        if deployment['elapsed_s']+time.perf_counter()-start>=120:raise TimeoutError('deployment/import/admission 120s ceiling')
        command=[sys.executable,'-B',str(WORKER),'--cpu','1']
        save(OUT/'numeric_started.json',dict(command=command,utc=datetime.datetime.now(datetime.timezone.utc).isoformat()))
        with (OUT/'numeric.log').open('x',encoding='utf-8') as stream:
            process=subprocess.Popen(command,cwd=str(ROOT),stdout=stream,stderr=subprocess.STDOUT,env=os.environ.copy())
            last_sample=0
            while process.poll() is None:
                now=time.perf_counter()
                tree=[own]+own.children(recursive=True);rss=0;threads=0
                for member in tree:
                    try:
                        if member.cpu_affinity()!=[1]:raise RuntimeError('own tree affinity changed')
                        rss+=member.memory_info().rss;threads+=member.num_threads()
                    except psutil.NoSuchProcess:continue
                telemetry['peak_tree_RSS_bytes']=max(telemetry['peak_tree_RSS_bytes'],rss)
                telemetry['maximum_observed_OS_threads']=max(telemetry['maximum_observed_OS_threads'],threads)
                if rss>4*1024**3:raise RuntimeError('tree RSS exceeds4GiB')
                if now-start>=360:raise TimeoutError('execution protection360s leaves recovery reserve')
                if (OUT/'current_stage.json').exists():
                    stage=read(OUT/'current_stage.json')
                    if now-stage['phase_started']>=stage['phase_cap_s']:raise TimeoutError('external phase ceiling '+stage['phase'])
                if now-last_sample>=.5:
                    save(OUT/'telemetry.json',dict(telemetry,elapsed_s=now-start));last_sample=now
                time.sleep(.05)
            exitcode=0 if process.wait()==0 else 1
    except BaseException as exc:
        failure=dict(type=type(exc).__name__,message=str(exc),traceback=traceback.format_exc())
        save(OUT/'launcher_failure.json',failure);print(traceback.format_exc(),flush=True)
        if process is not None and process.poll() is None:
            import psutil
            for child in psutil.Process(process.pid).children(recursive=True):child.kill()
            process.kill();process.wait()
    summary=read(OUT/'summary.json') if (OUT/'summary.json').exists() else dict(
        status='NOT_COMPLETE',decision='NOT_COMPLETE',pools_completed=0,complete_contexts=[],primary_mean_R30_minus_B60_U=None,
        counts=read(OUT/'counts.json') if (OUT/'counts.json').exists() else None)
    if exitcode!=0:summary.update(status='NOT_COMPLETE',decision='NOT_COMPLETE',primary_mean_R30_minus_B60_U=None)
    summary['launcher_failure']=failure;save(OUT/'summary.json',summary)
    save(OUT/'process_completion.json',dict(status=summary['status'],exitcode=exitcode,complete_wall_s=time.perf_counter()-start,
        telemetry=telemetry,automatic_retries=0,monitor='PAUSED'))
    print(json.dumps(dict(status=summary['status'],decision=summary['decision'],pools=summary['pools_completed'])),flush=True)
    return exitcode


if __name__=='__main__':raise SystemExit(main())
