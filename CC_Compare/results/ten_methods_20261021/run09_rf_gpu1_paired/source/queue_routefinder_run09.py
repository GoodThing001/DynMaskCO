"""One sequential A/B attempt on shared physical GPU1 and one CPU thread."""
import argparse
import datetime as dt
import json
from pathlib import Path
import shlex
import subprocess
import time


def main():
    ap=argparse.ArgumentParser();ap.add_argument('--plan',type=Path,required=True);a=ap.parse_args()
    p=json.loads(a.plan.read_text());root=a.plan.parent
    def dump(name,value):(root/name).write_text(json.dumps(value,indent=2),encoding='utf-8')
    with (root/'queue_started.json').open('x') as f:json.dump(dict(utc=dt.datetime.now(dt.timezone.utc).isoformat(),single_attempt=True),f)
    waited=0.;limit=dt.datetime.fromisoformat(p['global_deadline']).timestamp()
    for b in ['A','B']:
        while True:
            probe=subprocess.run(['nvidia-smi','-i','1','--query-gpu=index,uuid,name,memory.free,memory.used,utilization.gpu','--format=csv,noheader,nounits'],capture_output=True,text=True,check=True)
            values=[v.strip() for v in probe.stdout.strip().split(',')]
            resources=dict(index=int(values[0]),uuid=values[1],name=values[2],free_MiB=int(values[3]),used_MiB=int(values[4]),utilization_percent=int(values[5]),utc=dt.datetime.now(dt.timezone.utc).isoformat())
            dump('gpu_latest.json',resources)
            if resources['uuid']!=p['gpu_uuid']:raise ValueError('Physical GPU1 identity changed')
            if resources['free_MiB']*2**20>=p['minimum_free_bytes']:break
            if waited>=1800 or time.time()>=limit-60:
                dump(b+'_not_started.json',dict(status='GPU_MEMORY_ADMISSION_LIMIT',waited_s=waited));break
            interval=min(30,1800-waited,max(0,limit-time.time()-60));time.sleep(interval);waited+=interval
        if (root/(b+'_not_started.json')).exists():continue
        seconds=min(7200,int(limit-time.time()))
        if seconds<60:
            dump(b+'_not_started.json',dict(status='GLOBAL_TIME_LIMIT'));continue
        deadline=dt.datetime.now(dt.timezone.utc)+dt.timedelta(seconds=seconds)
        cmd=[p['python'],'-B',p['entry'],'--parent',p['parent'],'--out',str(root/'outputs'/b),
            '--branch',b,'--cpu',str(p['cpu']),'--absolute-deadline',deadline.isoformat()]
        record=dict(branch=b,command=cmd,seconds=seconds,absolute_deadline=deadline.isoformat(),
            started_utc=dt.datetime.now(dt.timezone.utc).isoformat(),resources=resources,cpu=p['cpu'],
            physical_gpu_index=1,logical_device='cuda:0',gpu_memory_wait_s=waited,formal_test_enabled=False,validation_allowed=False)
        with (root/(b+'_started.json')).open('x') as f:json.dump(record,f,indent=2)
        shell='\n'.join(['#!/bin/bash','ulimit -c 0',
            'export CUDA_VISIBLE_DEVICES=1 JAX_PLATFORMS=cpu OMP_NUM_THREADS=1 MKL_NUM_THREADS=1 OPENBLAS_NUM_THREADS=1 NUMEXPR_NUM_THREADS=1',
            'cd '+shlex.quote(p['workspace']),
            'timeout --signal=INT --kill-after=20s '+str(seconds-20)+'s taskset -c '+str(p['cpu'])+' '+shlex.join(cmd)+' > '+shlex.quote(str(root/(b+'.log')))+' 2>&1',
            'code=$?','printf "%s\\n" "$code" > '+shlex.quote(str(root/(b+'.exit'))),'exit "$code"'])
        job=root/(b+'_job.sh');job.write_text(shell)
        launch=subprocess.run(['tmux','new-session','-d','-s','compare_run09_'+b.lower(),'bash',str(job)],capture_output=True,text=True)
        if launch.returncode:
            dump(b+'_launch_failure.json',dict(stderr=launch.stderr));continue
        while not (root/(b+'.exit')).exists() and time.time()<deadline.timestamp()+5:time.sleep(5)
        if not (root/(b+'.exit')).exists():
            dump(b+'_external_deadline.json',dict(status='EXTERNAL_BOUND_NO_EXIT_RECORD'));return
    dump('queue_complete.json',dict(utc=dt.datetime.now(dt.timezone.utc).isoformat(),waited_s=waited,formal_test_enabled=False))


if __name__=='__main__':main()
