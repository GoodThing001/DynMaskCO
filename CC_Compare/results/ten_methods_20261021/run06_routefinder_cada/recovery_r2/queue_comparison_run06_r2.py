"""Finite, single-attempt resource admission for the two run06 branches."""
import argparse
import datetime as dt
import json
from pathlib import Path
import shlex
import subprocess
import time


def main():
    ap=argparse.ArgumentParser();ap.add_argument('--plan',type=Path,required=True);a=ap.parse_args()
    plan=json.loads(a.plan.read_text());root=a.plan.parent
    def dump(path,value):path.write_text(json.dumps(value,indent=2),encoding='utf-8')
    def event(kind,**kw):
        with (root/'queue_events.jsonl').open('a',buffering=1) as f:
            f.write(json.dumps(dict(utc=dt.datetime.now(dt.timezone.utc).isoformat(),event=kind,**kw))+'\n')
    with (root/'queue_identity.json').open('x') as f:
        import os
        json.dump(dict(pid=os.getpid(),plan=str(a.plan),single_attempt_per_method=True),f)
    event('QUEUE_STARTED')
    while True:
        waiting=[]
        for method,branch in plan['branches'].items():
            if (root/(method+'_started.json')).exists() or (root/(method+'_not_started.json')).exists():continue
            remaining=int(dt.datetime.fromisoformat(branch['deadline']).timestamp()-time.time())
            if remaining<300:
                dump(root/(method+'_not_started.json'),dict(status='RESOURCE_ADMISSION_DEADLINE',remaining_s=remaining))
                event('NOT_STARTED',method=method,reason='no admitted physical core before deadline')
            else:waiting.append((method,branch,remaining))
        if not waiting:break
        try:
            r=subprocess.run([plan['probe_python'],'-B','-c',plan['resource_code']],capture_output=True,text=True,timeout=25,check=True)
            resources=json.loads(r.stdout);dump(root/'queue_resources_latest.json',resources)
            available=resources['idle_candidates']
            if resources['memory_available']<8*2**30 or resources['disk_free']<10*2**30:available=[]
            for method,branch,remaining in waiting:
                if not available:break
                core=available.pop();remaining=min(int(dt.datetime.fromisoformat(branch['deadline']).timestamp()-time.time()),branch['maximum_seconds'])
                if remaining<300:continue
                cmd=[s.replace('{cpu}',str(core)).replace('{seconds}',str(remaining)) for s in branch['command']]
                job=root/(method+'_job.sh')
                lines=['#!/bin/bash','set -u','ulimit -c 0',
                    'export CUDA_VISIBLE_DEVICES="" JAX_PLATFORMS=cpu PYTHONDONTWRITEBYTECODE=1 OMP_NUM_THREADS=1 OPENBLAS_NUM_THREADS=1 MKL_NUM_THREADS=1 NUMEXPR_NUM_THREADS=1',
                    'cd '+shlex.quote(plan['workspace']),'mkdir -p '+shlex.quote(str(root/'outputs')),
                    'timeout --signal=INT --kill-after=30s '+str(remaining-30)+'s taskset -c '+str(core)+' '+shlex.join(cmd)+' > '+shlex.quote(str(root/(method+'.log')))+' 2>&1',
                    'code=$?','printf "%s\\n" "$code" > '+shlex.quote(str(root/(method+'.exit'))),'exit "$code"','']
                job.write_text('\n'.join(lines));session='compare_run06_r2_'+method.lower()
                record=dict(method=method,cpu=core,command=cmd,tmux=session,hard_limit_s=remaining,
                    started_utc=dt.datetime.now(dt.timezone.utc).isoformat(),resources=resources,
                    allocation='one logical CPU on a physically idle sibling group',formal_test_enabled=False)
                with (root/(method+'_started.json')).open('x') as f:json.dump(record,f,indent=2)
                launched=subprocess.run(['tmux','new-session','-d','-s',session,'bash',str(job)],capture_output=True,text=True)
                event('LAUNCH_ATTEMPT',method=method,cpu=core,returncode=launched.returncode,stderr=launched.stderr)
                if launched.returncode:dump(root/(method+'_launch_failure.json'),dict(returncode=launched.returncode,stderr=launched.stderr))
                time.sleep(1)
        except Exception as e:event('ADMISSION_READ_ERROR',error=type(e).__name__+': '+str(e))
        time.sleep(60)
    event('QUEUE_FINISHED')
    dump(root/'queue_complete.json',dict(utc=dt.datetime.now(dt.timezone.utc).isoformat(),all_branches_dispatched_or_not_started=True))


if __name__=='__main__':main()
