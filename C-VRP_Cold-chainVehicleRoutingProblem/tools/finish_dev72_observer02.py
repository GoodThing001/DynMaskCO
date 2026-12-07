"""Finite collection of the existing recovery batch; no numerical restart."""
import datetime as dt
import hashlib
import json
from pathlib import Path
import shlex
import time
import traceback
import comparison_run10_remote as r

LOCAL=r.LOCAL/'recovery_r1'
REMOTE=r.REMOTE+'/recovery_r1'
WORK=r.REMOTE+'/recovery_preparation/workspace'


def save(name,value):
    (LOCAL/name).write_text(json.dumps(value,ensure_ascii=False,indent=2)+'\n',encoding='utf-8')


def main():
    plan=json.loads((LOCAL/'plan.json').read_text());limit=dt.datetime.fromisoformat(plan['original_solve_deadline_utc']).timestamp()+35
    last=None
    while time.time()<limit:
        c=None
        try:
            c,_=r.m.ssh.connect(r.ROOT/'.vscode/sftp.json')
            state=r.status(c,REMOTE)
        except (OSError,EOFError,r.m.ssh.paramiko.SSHException) as e:
            with (LOCAL/'observer02_connectivity.jsonl').open('a',encoding='utf-8') as f:
                f.write(json.dumps(dict(utc=dt.datetime.now(dt.timezone.utc).isoformat(),error=type(e).__name__+': '+str(e),numerical_restart=False))+'\n')
            time.sleep(30)
            continue
        finally:
            if c is not None:c.close()
        save('live_status.json',state)
        progress=state.get('progress.json',{});compact=(progress.get('completed'),progress.get('eligible'),progress.get('status'))
        if compact!=last:print(json.dumps(dict(completed=compact[0],eligible=compact[1],status=compact[2],current=state.get('current_unit.json',{}).get('task',{}).get('unit_id'))),flush=True);last=compact
        if 'batch.exit' in state:break
        time.sleep(30)
    else:raise TimeoutError('Existing finite batch exceeded original deadline; do not relaunch')
    save('terminal_status.json',state)
    c,_=r.m.ssh.connect(r.ROOT/'.vscode/sftp.json')
    try:
        record=r.m.query(c,"import pathlib,json,datetime as dt;p=pathlib.Path("+repr(REMOTE+'/batch.exit')+");t=p.stat().st_mtime;print(json.dumps({'phase_started_utc':dt.datetime.fromtimestamp(t,dt.timezone.utc).isoformat(),'report_deadline_utc':dt.datetime.fromtimestamp(t+1800,dt.timezone.utc).isoformat()}))")
        save('report_phase.json',record)
        count=r.m.query(c,"import pathlib,json;r=pathlib.Path("+repr(REMOTE)+");print(json.dumps(len(list((r/'units').glob('*/result.json')))))")
        if count:
            py=r.m.OLD+'/envs/AttentionModel/bin/python';cmd=[py,'-B',WORK+'/'+r.EXT.name+'/tools/audit_dev72.py','--root',REMOTE]
            shell='\n'.join(['#!/bin/bash','export CUDA_VISIBLE_DEVICES="" OMP_NUM_THREADS=1 MKL_NUM_THREADS=1 OPENBLAS_NUM_THREADS=1 PYTHONDONTWRITEBYTECODE=1',
                'cd '+shlex.quote(WORK),'timeout 600s taskset -c '+str(plan['cpu'])+' '+shlex.join(cmd)+' > '+shlex.quote(REMOTE+'/audit.log')+' 2>&1',
                'code=$?','printf "%s\\n" "$code" > '+shlex.quote(REMOTE+'/audit.exit')])
            job=LOCAL/'audit_job.sh';job.write_text(shell+'\n',encoding='utf-8',newline='\n');r.upload(c,job,REMOTE+'/audit_job.sh')
            r.m.ssh.execute(c,'tmux new-session -d -s compare_run10_replay bash '+shlex.quote(REMOTE+'/audit_job.sh'))
            until=time.monotonic()+620
            while time.monotonic()<until:
                d=r.status(c,REMOTE)
                if 'audit.exit' in d:
                    if d['audit.exit']:raise RuntimeError('Reported new-route replay failed; inspect audit.log')
                    break
                time.sleep(10)
            else:raise TimeoutError('Bounded new-route replay did not finish')
        else:
            save('no_routes_to_replay.json',dict(new_routes=0,reason='No completed search result'))
        manifest=r.m.query(c,"import pathlib,json,hashlib;r=pathlib.Path("+repr(REMOTE)+");print(json.dumps({str(p.relative_to(r)):hashlib.sha256(p.read_bytes()).hexdigest() for p in r.rglob('*') if p.is_file()}))")
        s=c.open_sftp()
        try:
            for name,h in manifest.items():
                p=LOCAL/'remote'/name;p.parent.mkdir(parents=True,exist_ok=True);s.get(REMOTE+'/'+name,str(p))
                if hashlib.sha256(p.read_bytes()).hexdigest()!=h:raise ValueError('Downloaded output differs: '+name)
        finally:s.close()
        save('verified_download_manifest.json',dict(files=len(manifest),all_sha_matched=True,manifest=manifest))
    finally:c.close()
    save('collection_complete.json',dict(utc=dt.datetime.now(dt.timezone.utc).isoformat(),files=len(manifest),results=count))
    print(json.dumps(dict(collection_complete=True,files=len(manifest),results=count)),flush=True)


if __name__=='__main__':
    try:main()
    except BaseException as e:
        save('observer02_failure.json',dict(error=type(e).__name__+': '+str(e),traceback=traceback.format_exc()));raise
