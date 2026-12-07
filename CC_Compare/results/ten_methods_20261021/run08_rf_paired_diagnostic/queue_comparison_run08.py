"""Single-attempt, two-physical-core admission for the preregistered RF pair."""
import argparse
import datetime as dt
import json
import os
from pathlib import Path
import shlex
import subprocess
import time


def main():
    ap=argparse.ArgumentParser();ap.add_argument('--plan',type=Path,required=True);a=ap.parse_args()
    p=json.loads(a.plan.read_text());root=a.plan.parent
    def dump(name,value):(root/name).write_text(json.dumps(value,indent=2),encoding='utf-8')
    with (root/'queue_identity.json').open('x') as f:json.dump(dict(pid=os.getpid(),single_attempt_per_branch=True),f)
    deadline=dt.datetime.fromisoformat(p['admission_deadline']).timestamp();pending=['A','B'];reserved=set()
    while pending and time.time()<deadline:
        probe=subprocess.run([p['probe_python'],'-B','-c',p['resource_code']],capture_output=True,text=True,timeout=25)
        if probe.returncode:dump('resource_read_error.json',dict(stderr=probe.stderr,returncode=probe.returncode))
        else:
            resources=json.loads(probe.stdout);dump('resources_latest.json',resources)
            available=[c for c in reversed(resources['idle_candidates']) if c not in reserved]
            if time.time()>=deadline:break
            if resources['memory_available']>8*2**30 and resources['disk_free']>10*2**30:
                for branch,cpu in zip(list(pending),available):
                    absolute=dt.datetime.now(dt.timezone.utc)+dt.timedelta(seconds=7200)
                    cmd=[s.replace('{cpu}',str(cpu)).replace('{deadline}',absolute.isoformat()) for s in p['commands'][branch]]
                    record=dict(branch=branch,cpu=cpu,resources=resources,command=cmd,
                        started_utc=dt.datetime.now(dt.timezone.utc).isoformat(),absolute_deadline=absolute.isoformat(),
                        run_seconds=7200,numerical_attempts=1,validation_allowed=False,formal_test_enabled=False)
                    with (root/(branch+'_started.json')).open('x') as f:json.dump(record,f,indent=2)
                    shell='\n'.join(['#!/bin/bash','ulimit -c 0',
                        'export CUDA_VISIBLE_DEVICES="" JAX_PLATFORMS=cpu PYTHONDONTWRITEBYTECODE=1 OMP_NUM_THREADS=1 OPENBLAS_NUM_THREADS=1 MKL_NUM_THREADS=1 NUMEXPR_NUM_THREADS=1',
                        'cd '+shlex.quote(p['workspace']),
                        'timeout --signal=INT --kill-after=20s 7180s taskset -c '+str(cpu)+' '+shlex.join(cmd)+' > '+shlex.quote(str(root/(branch+'.log')))+' 2>&1',
                        'code=$?','printf "%s\\n" "$code" > '+shlex.quote(str(root/(branch+'.exit'))),'exit "$code"',''])
                    job=root/(branch+'_job.sh');job.write_text(shell)
                    launched=subprocess.run(['tmux','new-session','-d','-s','compare_run08_'+branch.lower(),'bash',str(job)],capture_output=True,text=True)
                    dump(branch+'_launch_result.json',dict(returncode=launched.returncode,stderr=launched.stderr))
                    if launched.returncode:dump(branch+'_launch_failure.json',dict(stderr=launched.stderr))
                    reserved.add(cpu);pending.remove(branch)
        if pending:time.sleep(min(60,max(0,deadline-time.time())))
    for branch in pending:dump(branch+'_not_started.json',dict(status='RESOURCE_ADMISSION_DEADLINE',parent_cursor=4685,numerical_updates=0))
    dump('queue_complete.json',dict(started=[b for b in ['A','B'] if b not in pending],not_started=pending))


if __name__=='__main__':main()
