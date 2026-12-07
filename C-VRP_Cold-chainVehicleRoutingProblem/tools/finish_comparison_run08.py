"""Finite collection and strict replay of the existing run08 attempts only."""
import datetime as dt
import hashlib
import json
from pathlib import Path
import shlex
import time
import comparison_run08_remote as r


def save(name,value):
    (r.LOCAL/name).write_text(json.dumps(value,ensure_ascii=False,indent=2),encoding='utf-8')


def read_remote(s,name):
    try:
        with s.file(r.REMOTE+'/'+name,'rb') as f:return f.read()
    except FileNotFoundError:return None


def snapshot(c):
    s=c.open_sftp();d={}
    try:
        names=['queue_complete.json','resources_latest.json']
        for b in ['A','B']:
            names += [b+'_started.json',b+'_not_started.json',b+'_launch_failure.json',b+'.exit']
            names += ['outputs/'+b+'/'+n for n in ['progress.json','panel_before_progress.json','panel_after_progress.json','complete.json','failure.json','resource_accounting.json']]
        for name in names:
            raw=read_remote(s,name)
            if raw is not None:d[name]=int(raw) if name.endswith('.exit') else json.loads(raw)
        return d
    finally:s.close()


def terminal(d,b):return any(n in d for n in [b+'.exit',b+'_not_started.json',b+'_launch_failure.json'])


def main():
    plan=json.loads((r.LOCAL/'queue_plan.json').read_text(encoding='utf-8'))
    limit=dt.datetime.fromisoformat(plan['admission_deadline']).timestamp()+7240;previous=None
    while True:
        c,_=r.m.ssh.connect(r.m.ROOT/'.vscode/sftp.json')
        try:d=snapshot(c)
        finally:c.close()
        save('completion_live_status.json',d)
        compact={b:dict(started=b+'_started.json' in d,not_started=d.get(b+'_not_started.json'),
            exit=d.get(b+'.exit'),progress=d.get('outputs/'+b+'/progress.json'),
            before=d.get('outputs/'+b+'/panel_before_progress.json'),after=d.get('outputs/'+b+'/panel_after_progress.json')) for b in ['A','B']}
        if compact!=previous:print(json.dumps(compact),flush=True);previous=compact
        if all(terminal(d,b) for b in ['A','B']):break
        if time.time()>=limit:raise TimeoutError('Finite run08 collection bound exceeded; do not relaunch numerical tasks')
        time.sleep(30)
    save('terminal_status.json',d)
    c,_=r.m.ssh.connect(r.m.ROOT/'.vscode/sftp.json')
    try:
        attempted=any(b+'_started.json' in d and b+'_launch_failure.json' not in d for b in ['A','B'])
        if attempted:
            elapsed=sum(d.get('outputs/'+b+'/resource_accounting.json',{}).get('elapsed_s',7200 if b+'_started.json' in d else 0) for b in ['A','B'])
            seconds=min(300,int(14400-elapsed)-1)
            if seconds<=0:raise RuntimeError('No remaining run08 CPU budget for independent replay; retain numerical outputs')
            until=time.monotonic()+900;resources=r.m.query(c,r.m.RESOURCE_CODE)
            while not resources['idle_candidates'] and time.monotonic()<until:
                save('replay_resource_wait.json',dict(utc=dt.datetime.now(dt.timezone.utc).isoformat(),remaining_s=max(0,int(until-time.monotonic()))))
                time.sleep(60);resources=r.m.query(c,r.m.RESOURCE_CODE)
            if not resources['idle_candidates']:raise RuntimeError('No idle physical CPU for independent replay; do not preempt')
            cpu=resources['idle_candidates'][-1]
            cmd=[r.PY,'-B',r.WORK+'/'+r.m.EXT.name+'/tools/audit_comparison_run08.py','--root',r.REMOTE]
            shell='\n'.join(['#!/bin/bash','export CUDA_VISIBLE_DEVICES="" PYTHONDONTWRITEBYTECODE=1 OMP_NUM_THREADS=1 MKL_NUM_THREADS=1 OPENBLAS_NUM_THREADS=1',
                'cd '+shlex.quote(r.WORK),'timeout '+str(seconds)+'s taskset -c '+str(cpu)+' '+shlex.join(cmd)+' > '+shlex.quote(r.REMOTE+'/audit.log')+' 2>&1',
                'code=$?','printf "%s\\n" "$code" > '+shlex.quote(r.REMOTE+'/audit.exit')])
            s=c.open_sftp()
            try:
                with s.file(r.REMOTE+'/audit_job.sh','wx') as f:f.write(shell.encode())
            finally:s.close()
            r.m.ssh.execute(c,'tmux new-session -d -s compare_run08_replay bash '+shlex.quote(r.REMOTE+'/audit_job.sh'))
            save('replay_launch.json',dict(cpu=cpu,resources=resources,seconds=seconds,command=cmd))
            until=time.monotonic()+seconds+30
            while time.monotonic()<until:
                s=c.open_sftp()
                try:v=read_remote(s,'audit.exit')
                finally:s.close()
                if v is not None:
                    if int(v):raise RuntimeError('Independent replay failed; original outputs retained')
                    break
                time.sleep(10)
            else:raise TimeoutError('Independent replay external bound')
        manifest=r.m.query(c,"import pathlib,json,hashlib;r=pathlib.Path("+repr(r.REMOTE)+");print(json.dumps({str(p.relative_to(r)):hashlib.sha256(p.read_bytes()).hexdigest() for p in r.rglob('*') if p.is_file() and 'workspace' not in p.relative_to(r).parts}))")
        s=c.open_sftp()
        try:
            for name,digest in manifest.items():
                p=r.LOCAL/'remote'/name;p.parent.mkdir(parents=True,exist_ok=True);s.get(r.REMOTE+'/'+name,str(p))
                if hashlib.sha256(p.read_bytes()).hexdigest()!=digest:raise ValueError('Download mismatch: '+name)
        finally:s.close()
        save('verified_download_manifest.json',dict(files=len(manifest),all_sha_matched=True,manifest=manifest))
    finally:c.close()
    summary_path=r.LOCAL/'remote/delivery/summary.json'
    data=json.loads(summary_path.read_text(encoding='utf-8')) if summary_path.exists() else dict(branches={b:dict(new_updates=0,not_started=d.get(b+'_not_started.json')) for b in ['A','B']},train_panels=[],condition_rows=[],new_route_replays=0,new_validation=0,formal_test_enabled=False)
    save('summary.json',data);save('numeric_collection_complete.json',dict(utc=dt.datetime.now(dt.timezone.utc).isoformat(),files=len(manifest),replays=data['new_route_replays'],validation=0))
    print(json.dumps(dict(collection_complete=True,files=len(manifest),replays=data['new_route_replays'])),flush=True)


if __name__=='__main__':
    try:main()
    except BaseException as e:
        import traceback
        save('completion_failure.json',dict(error=type(e).__name__+': '+str(e),traceback=traceback.format_exc()))
        raise
