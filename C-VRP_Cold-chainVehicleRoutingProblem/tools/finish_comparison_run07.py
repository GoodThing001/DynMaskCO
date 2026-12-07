"""Collect one authorized CaDA attempt and replay only its new saved routes."""
import datetime as dt
import hashlib
import json
from pathlib import Path
import shlex
import sys
import time
import comparison_run06_remote as m

LOCAL=m.LOCAL.parent/'run07_cada_acceptance_rf_analysis'
REMOTE=m.BASE+'/run07_cada_acceptance_rf_analysis'
WORK=REMOTE+'/workspace'


def read_remote(s,path):
    try:
        with s.file(path,'rb') as f:return f.read()
    except FileNotFoundError:return None


def snapshot(c):
    s=c.open_sftp()
    try:
        d={}
        for name in ['CaDA_started.json','CaDA_not_started.json','CaDA_launch_failure.json','CaDA.exit','resources_latest.json','queue_identity.json','outputs/CaDA/acceptance/progress.json','outputs/CaDA/acceptance/complete.json','outputs/CaDA/acceptance/failure.json']:
            v=read_remote(s,REMOTE+'/'+name)
            if v is not None:d[name]=int(v) if name.endswith('.exit') else json.loads(v)
        return d
    finally:s.close()


def save(name,value):
    m.LOCAL.parent.joinpath('run07_cada_acceptance_rf_analysis',name).write_text(json.dumps(value,ensure_ascii=False,indent=2),encoding='utf-8')


def main():
    plan=json.loads((LOCAL/'queue_plan.json').read_text(encoding='utf-8'))
    limit=dt.datetime.fromisoformat(plan['admission_deadline']).timestamp()+7240
    previous=None
    while True:
        c,_=m.ssh.connect(m.ROOT/'.vscode/sftp.json')
        try:d=snapshot(c)
        finally:c.close()
        save('live_status.json',d)
        current=dict(started='CaDA_started.json' in d,not_started=d.get('CaDA_not_started.json'),exit=d.get('CaDA.exit'),progress=d.get('outputs/CaDA/acceptance/progress.json'))
        if current!=previous:print(json.dumps(current),flush=True);previous=current
        if 'CaDA_not_started.json' in d or 'CaDA.exit' in d or 'CaDA_launch_failure.json' in d:break
        if time.time()>=limit:raise TimeoutError('Finite run07 wrapper exceeded its admitted deadline')
        time.sleep(30)
    save('terminal_status.json',d)
    c,_=m.ssh.connect(m.ROOT/'.vscode/sftp.json')
    try:
        if 'CaDA_started.json' in d:
            # No old RF, incident pilots or inherited step1 are replayed.
            resources=m.query(c,m.RESOURCE_CODE)
            resource_deadline=time.monotonic()+900
            while not resources['idle_candidates'] and time.monotonic()<resource_deadline:
                save('replay_wait.json',dict(utc=dt.datetime.now(dt.timezone.utc).isoformat(),remaining_s=max(0,int(resource_deadline-time.monotonic())),idle_candidates=resources['idle_candidates']))
                time.sleep(60)
                resources=m.query(c,m.RESOURCE_CODE)
            save('replay_resources.json',resources)
            if not resources['idle_candidates']:raise RuntimeError('No idle physical core for independent CaDA replay; retain outputs and resume delivery only')
            cpu=resources['idle_candidates'][-1]
            command=[m.OLD+'/envs/CaDA/bin/python','-B',WORK+'/'+m.EXT.name+'/tools/audit_comparison_run07.py','--root',REMOTE,'--parent-run',m.REMOTE]
            shell='export CUDA_VISIBLE_DEVICES="" PYTHONDONTWRITEBYTECODE=1 OMP_NUM_THREADS=1 MKL_NUM_THREADS=1 OPENBLAS_NUM_THREADS=1; cd '+shlex.quote(WORK)+'; timeout 300s taskset -c '+str(cpu)+' '+shlex.join(command)+' > '+shlex.quote(REMOTE+'/audit.log')+' 2>&1; echo $? > '+shlex.quote(REMOTE+'/audit.exit')
            m.ssh.execute(c,'tmux new-session -d -s compare_run07_replay '+shlex.quote(shell))
            save('replay_launch.json',dict(cpu=cpu,command=command))
            until=time.monotonic()+330
            while time.monotonic()<until:
                s=c.open_sftp()
                try:v=read_remote(s,REMOTE+'/audit.exit')
                finally:s.close()
                if v is not None:
                    if int(v):raise RuntimeError('Independent replay failed; retain original audit log')
                    break
                time.sleep(10)
            else:raise TimeoutError('Independent replay deadline')
        manifest=m.query(c,"import pathlib,json,hashlib;r=pathlib.Path("+repr(REMOTE)+");print(json.dumps({str(p.relative_to(r)):hashlib.sha256(p.read_bytes()).hexdigest() for p in r.rglob('*') if p.is_file() and 'workspace' not in p.relative_to(r).parts}))")
        save('remote_output_manifest.json',manifest)
        s=c.open_sftp()
        try:
            for name,digest in manifest.items():
                p=LOCAL/'remote'/name;p.parent.mkdir(parents=True,exist_ok=True)
                s.get(REMOTE+'/'+name,str(p))
                if hashlib.sha256(p.read_bytes()).hexdigest()!=digest:raise ValueError('Downloaded output differs: '+name)
        finally:s.close()
    finally:c.close()
    if 'CaDA_started.json' not in d:
        data=dict(methods=[dict(method='CaDA',records={},checkpoints=[],launch=None,not_started=d.get('CaDA_not_started.json') or d.get('CaDA_launch_failure.json'))],train_panels=[],condition_rows=[],new_route_replays=0,validation=[],formal_test_enabled=False)
    else:data=json.loads((LOCAL/'remote/delivery/summary.json').read_text(encoding='utf-8'))
    save('summary.json',data)
    save('verified_download_manifest.json',dict(files=len(manifest),all_sha_matched=True))
    save('numeric_collection_complete.json',dict(utc=dt.datetime.now(dt.timezone.utc).isoformat(),files=len(manifest),new_route_replays=data['new_route_replays'],validation=0))
    print(json.dumps(dict(collection_complete=True,files=len(manifest),replays=data['new_route_replays'])),flush=True)


if __name__=='__main__':
    try:main()
    except BaseException as e:
        import traceback
        save('completion_failure.json',dict(error=type(e).__name__+': '+str(e),traceback=traceback.format_exc()))
        raise
