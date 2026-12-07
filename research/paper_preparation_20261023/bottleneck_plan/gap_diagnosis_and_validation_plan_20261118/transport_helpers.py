"""Observe and recover one approved durable job per stage."""
import datetime as dt
import hashlib
import importlib.util
import json
from pathlib import Path,PurePosixPath
import shlex
import tarfile
import time

ROOT=Path(__file__).resolve().parent
PYTHON='/home/hzeng/envs/MASKCO_env/bin/python'
ENV='taskset -c 0 env OMP_NUM_THREADS=1 OPENBLAS_NUM_THREADS=1 MKL_NUM_THREADS=1 NUMEXPR_NUM_THREADS=1 CUDA_VISIBLE_DEVICES= JAX_PLATFORMS=cpu '


def read(p):return json.loads(p.read_text(encoding='utf-8-sig'))
def save(p,v):
    with p.open('x',encoding='utf-8') as f:json.dump(v,f,ensure_ascii=False,indent=2,allow_nan=False)
def utc():return dt.datetime.now(dt.timezone.utc)
def remaining():return (dt.datetime.fromisoformat(read(ROOT/'authorization.json')['deadline_utc'])-utc()).total_seconds()
def sha(p):return hashlib.sha256(p.read_bytes()).hexdigest()


def transport(folder):
    spec=importlib.util.spec_from_file_location('current_state_transport',ROOT.parent/'tail_labelled_xtw_multigeometry_20261111/dispatch.py')
    t=importlib.util.module_from_spec(spec);spec.loader.exec_module(t)
    t.HERE=t.tr.LOCAL=folder;t.REMOTE=PurePosixPath(read(folder/'plan.json')['paths']['root'])
    t.SESSION='maskco_route_split_'+folder.name+'_20261118';t.remaining=remaining
    return t


def connect(t):
    c,_=t.tr.connect(t.ROOT/'.vscode/sftp.json');c.get_transport().set_keepalive(30);return c


def prepare_remote(phase,attempt):
    folder=ROOT/phase;t=transport(folder);c=connect(t);plan=read(folder/'plan.json');remote=t.REMOTE
    try:
        resources=json.loads(t.execute(c,"import os,psutil,shutil,json;print(json.dumps(dict(cpu=sorted(os.sched_getaffinity(0)),ram=psutil.virtual_memory().available,disk=shutil.disk_usage('/home/hzeng/project/MASKCO-Main').free)))"))
        assert 0 in resources['cpu'] and resources['ram']>=6*2**30 and resources['disk']>=4*2**30
        save(folder/('resources_'+attempt+'.json'),resources)
        args=f'{remote}/diagnostic_worker.py {remote}' if phase=='D' else f'{remote}/online_worker.py {remote} {remote}/outputs'
        job=f'''#!/bin/bash
set -u
ulimit -c 0
date -u +%Y-%m-%dT%H:%M:%SZ > {remote}/started_utc.txt
timeout --kill-after=5s {plan['shell_s']}s {ENV}{PYTHON} -B -X utf8 {args} > {remote}/run.log 2>&1 &
owned=$!
echo "$owned" > {remote}/owned_timeout.pid
wait "$owned"
rc=$?
date -u +%Y-%m-%dT%H:%M:%SZ > {remote}/finished_utc.txt
echo "$rc" > {remote}/run.exit
exit "$rc"
'''
        (folder/'job.sh').write_bytes(job.encode())
        files=[p for p in folder.iterdir() if p.is_file() and (p.suffix in ('.py','.cpp') or p.name in ('job.sh','plan.json','scope.json','derived_instance.json','sources.json','source_admission.json') or p.name.startswith('xtw_'))]
        files+=list((folder/'originals').iterdir())
        if (folder/'snapshots').exists():files+=list((folder/'snapshots').iterdir())
        manifest={p.relative_to(folder).as_posix():sha(p) for p in files}
        t.execute(c,f"from pathlib import Path;r=Path({str(remote)!r});assert not (r/'owned_timeout.pid').exists();r.mkdir(exist_ok=True);(r/'originals').mkdir(exist_ok=True);(r/'snapshots').mkdir(exist_ok=True);(r/'qualification').mkdir(exist_ok=True);(r/'outputs').mkdir(exist_ok=True)")
        sf=c.open_sftp()
        try:
            for name in manifest:sf.put(str(folder/name),str(remote/name))
        finally:sf.close()
        t.execute(c,f"from pathlib import Path;import hashlib;r=Path({str(remote)!r});w=Path({plan['frozen_root']!r});assert all(hashlib.sha256((r/n).read_bytes()).hexdigest()==h for n,h in {manifest!r}.items());assert all(hashlib.sha256((w/n).read_bytes()).hexdigest()==h for n,h in {plan['dependencies']!r}.items())")
        save(folder/('input_manifest_'+attempt+'.json'),manifest)
        cmd=f"timeout --kill-after=5s 420s {ENV}QUALIFICATION_ATTEMPT={attempt} {PYTHON} -B -X utf8 {remote}/qualify.py > {remote}/qualification/{attempt}.log 2>&1; echo $? > {remote}/qualification/{attempt}.exit"
        session=t.SESSION+'_qa_'+attempt
        t.tr.remote_exec(c,'tmux new-session -d -s '+session+' '+shlex.quote(cmd))
        save(folder/('qualification_launch_'+attempt+'.json'),dict(utc=utc().isoformat(),session=session,attempt=attempt))
    finally:c.close()


def observe_qualification(phase,attempt):
    folder=ROOT/phase;t=transport(folder);c=connect(t)
    try:
        data=json.loads(t.execute(c,f"from pathlib import Path;import json;r=Path({str(t.REMOTE/'qualification')!r});a={attempt!r};print(json.dumps(dict(exit=(r/(a+'.exit')).read_text() if (r/(a+'.exit')).exists() else None,result=json.loads((r/('result_'+a+'.json')).read_text()) if (r/('result_'+a+'.json')).exists() else None,log=(r/(a+'.log')).read_text()[-6000:])))"))
        if data['exit'] is not None:save(folder/('qualification_'+attempt+'.json'),data)
        return data
    finally:c.close()


def recover(t,c,state):
    folder=t.HERE;remote=t.REMOTE;start=time.perf_counter()
    assert state['exit'] is not None and not state['tmux_alive']
    intent=read(folder/'launch_intent.json')
    code=f'''from pathlib import Path
import json,hashlib,tarfile
r=Path({str(remote)!r})
def sha(p):return hashlib.sha256(p.read_bytes()).hexdigest()
assert all(sha(r/n)==h for n,h in {intent['inputs']!r}.items())
if not (r/'originals.tar.gz').exists():
 names={list(intent['inputs'])!r}+['run.exit','run.log','started_utc.txt','finished_utc.txt','owned_timeout.pid']
 files=[r/n for n in names if (r/n).is_file()]+sorted(p for p in (r/'outputs').rglob('*') if p.is_file())
 manifest={{p.relative_to(r).as_posix():sha(p) for p in files}}
 with (r/'archive_manifest.json').open('x') as f:json.dump(manifest,f)
 with tarfile.open(r/'originals.tar.gz','x:gz') as a:
  for p in files+[r/'archive_manifest.json']:a.add(p,arcname=p.relative_to(r).as_posix(),recursive=False)
print(json.dumps(dict(archive_sha256=sha(r/'originals.tar.gz'),worker_exit=int((r/'run.exit').read_text()))))
'''
    packed=json.loads(t.execute(c,code));archive=folder/'originals.tar.gz'
    sf=c.open_sftp()
    try:sf.get(str(remote/'originals.tar.gz'),str(archive))
    finally:sf.close()
    assert sha(archive)==packed['archive_sha256']
    destination=Path('\\\\?\\'+str((folder/'recovered').resolve()))
    destination.mkdir(exist_ok=True)
    with tarfile.open(archive,'r:gz') as a:
        members=len(a.getmembers());a.extractall(destination,filter='data')
    manifest=read(destination/'archive_manifest.json')
    assert all(sha(destination/n)==h for n,h in manifest.items())
    assert all(manifest[n]==h for n,h in intent['inputs'].items())
    save(folder/'RECOVERY.json',dict(status='PASS',**packed,members=members,verified_members=len(manifest),
         worker_exited=True,originals_unchanged=True,elapsed_s=time.perf_counter()-start,utc=utc().isoformat()))
