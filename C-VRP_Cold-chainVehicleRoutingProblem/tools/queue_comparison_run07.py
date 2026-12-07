"""One finite idle-core admission and one CaDA acceptance attempt."""
import argparse
import datetime as dt
import json
import os
from pathlib import Path
import shlex
import subprocess
import time


def main():
    parser=argparse.ArgumentParser()
    parser.add_argument('--plan',type=Path,required=True)
    a=parser.parse_args();p=json.loads(a.plan.read_text());root=a.plan.parent
    def dump(name,value):
        (root/name).write_text(json.dumps(value,indent=2),encoding='utf-8')
    with (root/'queue_identity.json').open('x') as f:
        json.dump(dict(pid=os.getpid(),single_numeric_attempt=True),f)
    deadline=dt.datetime.fromisoformat(p['admission_deadline']).timestamp()
    while time.time()<deadline:
        probe=subprocess.run([p['probe_python'],'-B','-c',p['resource_code']],capture_output=True,text=True,timeout=25)
        if probe.returncode:
            dump('resource_read_error.json',dict(stderr=probe.stderr,returncode=probe.returncode))
        else:
            resources=json.loads(probe.stdout);dump('resources_latest.json',resources)
            if time.time()>=deadline:break
            if resources['idle_candidates'] and resources['memory_available']>8*2**30 and resources['disk_free']>10*2**30:
                cpu=resources['idle_candidates'][-1]
                absolute=dt.datetime.now(dt.timezone.utc)+dt.timedelta(seconds=7200)
                cmd=[s.replace('{cpu}',str(cpu)).replace('{deadline}',absolute.isoformat()) for s in p['command']]
                record=dict(cpu=cpu,resources=resources,command=cmd,started_utc=dt.datetime.now(dt.timezone.utc).isoformat(),absolute_deadline=absolute.isoformat(),run_seconds=7200,numerical_attempts=1,formal_test_enabled=False,validation_allowed=False)
                with (root/'CaDA_started.json').open('x') as f:json.dump(record,f,indent=2)
                shell='\n'.join(['#!/bin/bash','ulimit -c 0',
                    'export CUDA_VISIBLE_DEVICES="" JAX_PLATFORMS=cpu PYTHONDONTWRITEBYTECODE=1 OMP_NUM_THREADS=1 OPENBLAS_NUM_THREADS=1 MKL_NUM_THREADS=1 NUMEXPR_NUM_THREADS=1',
                    'cd '+shlex.quote(p['workspace']),
                    'timeout --signal=INT --kill-after=20s 7180s taskset -c '+str(cpu)+' '+shlex.join(cmd)+' > '+shlex.quote(str(root/'CaDA.log'))+' 2>&1',
                    'code=$?','printf "%s\\n" "$code" > '+shlex.quote(str(root/'CaDA.exit')),'exit "$code"',''])
                job=root/'CaDA_job.sh';job.write_text(shell)
                launched=subprocess.run(['tmux','new-session','-d','-s','compare_run07_cada','bash',str(job)],capture_output=True,text=True)
                dump('launch_result.json',dict(returncode=launched.returncode,stderr=launched.stderr))
                if launched.returncode:dump('CaDA_launch_failure.json',dict(stderr=launched.stderr))
                return
        time.sleep(min(60,max(0,deadline-time.time())))
    dump('CaDA_not_started.json',dict(status='RESOURCE_ADMISSION_DEADLINE',numerical_updates=0,actual_saved_cursor=1,admission_deadline=p['admission_deadline'],validation_allowed=False))


if __name__=='__main__':main()
