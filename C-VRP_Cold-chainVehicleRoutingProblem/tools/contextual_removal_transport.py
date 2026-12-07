"""Bounded transport for the independently authorized contextual-removal campaign."""
import argparse
import datetime as dt
import hashlib
import json
from pathlib import Path
import shlex
import sys
import zipfile
import action_calibration_t2_resume as transport

ROOT=Path(__file__).resolve().parents[2];E=ROOT/'C-VRP_Cold-chainVehicleRoutingProblem'
LOCAL=E/'results/static_delivery/contextual_removal_campaign_20261027'
REMOTE='/home/hzeng/project/MASKCO-Main/C-VRP_Cold-chainVehicleRoutingProblem/research/contextual_removal_campaign_20261027/attempt01'
PY='/home/hzeng/envs/MASKCO_env/bin/python'
transport.LOCAL=LOCAL
def read(p):return json.loads(Path(p).read_text(encoding='utf-8-sig'))
def save(p,x):Path(p).write_text(json.dumps(x,ensure_ascii=False,indent=2),encoding='utf-8')
def connect():return transport.connect(ROOT/'.vscode/sftp.json')[0]
def execute(c,code):return transport.remote_exec(c,PY+' -B -c '+shlex.quote(code))

def inventory():
    c=connect()
    try:
        value=execute(c,"import psutil,subprocess,json,shutil,os; p=psutil.Process(); a=p.cpu_affinity(); load=psutil.cpu_percent(interval=1,percpu=True); print(json.dumps(dict(allowed_cpus=a,cpu_percent=load,ram_gib=psutil.virtual_memory().available/2**30,disk_gib=shutil.disk_usage('/home/hzeng/project/MASKCO-Main').free/2**30,gpus=subprocess.check_output(['nvidia-smi','--query-gpu=index,uuid,name,memory.free,utilization.gpu','--format=csv,noheader,nounits'],text=True),processes=subprocess.check_output(['nvidia-smi','--query-compute-apps=gpu_uuid,pid,process_name,used_memory','--format=csv,noheader,nounits'],text=True))))")
        save(LOCAL/'remote_inventory.json',json.loads(value));print(value)
    finally:c.close()

def package():
    spec=read(LOCAL/'execution_locked.json');resource=read(LOCAL/'remote_inventory.json')
    cpu=min(resource['allowed_cpus'],key=lambda i:(resource['cpu_percent'][i],i))
    gpus=[r.split(',') for r in resource['gpus'].splitlines() if '5090' in r]
    chosen=max(gpus,key=lambda r:float(r[3]));gpu=int(chosen[0]);uuid=chosen[1].strip()
    spec['runtime']=dict(cpu=cpu,gpu_index=gpu,gpu_uuid=uuid,threads=1,shared=True)
    spec['workspace']=REMOTE+'/workspace';save(LOCAL/'execution.json',spec)
    files=read(E/'results/static_delivery/economic_destroy_region_20261025/b02/source_files.json')
    files=[n for n in files if not n.endswith('/test_economic_destroy.py')]
    files+=['C-VRP_Cold-chainVehicleRoutingProblem/scripts/static_profit/'+n for n in
        ('contextual_removal_model.py','contextual_removal_features.py','contextual_removal_worker.py')]
    files+=['C-VRP_Cold-chainVehicleRoutingProblem/scripts/tests/test_contextual_removal_campaign.py']
    # Full imported ALNS implementation is pinned and copied as bytes, never edited.
    alns=E/'comparisons/static_coldchain/upstream/ALNS'
    files += [p.relative_to(ROOT).as_posix() for p in alns.rglob('*.py') if '.git' not in p.parts and '__pycache__' not in p.parts and 'tests' not in p.parts]
    files=sorted(set(files));manifest={}
    inputs=('execution.json','scope.json','archive_groups.json','v2_locked_sources.json','inherited_split_inventory.json')
    with zipfile.ZipFile(LOCAL/'payload.zip','x',zipfile.ZIP_DEFLATED) as z:
        for n in files:
            raw=(ROOT/n).read_bytes();z.writestr(n,raw);manifest[n]=hashlib.sha256(raw).hexdigest()
        for n in inputs:
            raw=(LOCAL/n).read_bytes();z.writestr(n,raw);manifest[n]=hashlib.sha256(raw).hexdigest()
        z.writestr('payload_manifest.json',json.dumps(manifest))
    save(LOCAL/'payload_manifest.json',manifest)
    job='\n'.join(['#!/bin/bash','set -u','ulimit -c 0','unset STATIC_PROFIT_SCOPE_FILE',
        'export OMP_NUM_THREADS=1 OPENBLAS_NUM_THREADS=1 MKL_NUM_THREADS=1 NUMEXPR_NUM_THREADS=1',
        f'export CUDA_VISIBLE_DEVICES={gpu} JAX_PLATFORMS=cuda',
        'export XLA_PYTHON_CLIENT_PREALLOCATE=false XLA_PYTHON_CLIENT_MEM_FRACTION=0.125',
        'export XLA_FLAGS="--xla_gpu_autotune_level=4"',
        f'date -u +%Y-%m-%dT%H:%M:%SZ > {REMOTE}/started_utc.txt',
        f'timeout --kill-after=5s 28800s taskset -c {cpu} {PY} -B {REMOTE}/workspace/C-VRP_Cold-chainVehicleRoutingProblem/scripts/static_profit/contextual_removal_worker.py --plan {REMOTE}/workspace/execution.json --out {REMOTE}/outputs > {REMOTE}/run.log 2>&1',
        'rc=$?',f'echo "$rc" > {REMOTE}/run.exit',f'date -u +%Y-%m-%dT%H:%M:%SZ > {REMOTE}/finished_utc.txt','exit "$rc"',''])
    (LOCAL/'job.sh').write_bytes(job.encode())
    save(LOCAL/'locked_transport.json',dict(files=files,inputs=list(inputs),remote=REMOTE,cpu=cpu,gpu=gpu,
        upload=[str(LOCAL/'payload.zip'),str(LOCAL/'job.sh')],
        preflight='readback job bytes; bash -n; payload SHA; real layout/import/scope/no data',
        start=f'tmux new-session -d -s contextual_removal_20261027 "bash {REMOTE}/job.sh"'))
    print(json.dumps(dict(cpu=cpu,gpu=gpu,files=len(manifest),bytes=(LOCAL/'payload.zip').stat().st_size)))

def deploy():
    c=connect();s=None
    try:
        s=transport.open_sftp(c)
        # Only this new independent directory may be created.
        from static_rrp_remote import parents
        try:s.stat(REMOTE)
        except FileNotFoundError:parents(s,REMOTE+'/workspace')
        else:raise FileExistsError(REMOTE)
        for name in ('payload.zip','job.sh'):s.put(str(LOCAL/name),REMOTE+'/'+name)
        if s.open(REMOTE+'/job.sh','rb').read()!=(LOCAL/'job.sh').read_bytes():raise ValueError('job bytes differ')
        raw=(LOCAL/'job.sh').read_bytes()
        if b'\r' in raw or raw.startswith(b'\xef\xbb\xbf') or not raw.endswith(b'\n'):raise ValueError('job encoding')
        transport.remote_exec(c,'bash -n '+shlex.quote(REMOTE+'/job.sh'))
        code="from pathlib import Path; import zipfile,hashlib,json,sys,os; r=Path("+repr(REMOTE)+"); zipfile.ZipFile(r/'payload.zip').extractall(r/'workspace'); w=r/'workspace'; m=json.loads((w/'payload_manifest.json').read_text()); changed=[n for n,h in m.items() if hashlib.sha256((w/n).read_bytes()).hexdigest()!=h]; assert not changed,changed; sys.path.insert(0,str(w/'C-VRP_Cold-chainVehicleRoutingProblem/scripts/static_profit')); import contextual_removal_worker as cw; from project_paths import validate_layout; from experiment_scope import Scope; p=json.loads((w/'execution.json').read_text()); s=Scope.from_dict(json.loads((w/'scope.json').read_text())); assert s.allowed==frozenset((0,'train',c) for c in cw.CASES); import profit_core,profit_search,timed_search,profit_neural; sys.path.insert(0,str(w/'C-VRP_Cold-chainVehicleRoutingProblem/comparisons/static_coldchain/upstream/ALNS')); import alns; from alns.accept import SimulatedAnnealing; from alns.select import RouletteWheel; cp=Path(p['checkpoint_reference']['remote_directory'])/'checkpoint.json'; assert hashlib.sha256(cp.read_bytes()).hexdigest()==p['checkpoint_reference']['metadata_sha256']; value=dict(status='PASS_REAL_PAYLOAD_PREFLIGHT',files=len(m),layout=validate_layout(),allowed=sorted(s.allowed),instance_reads=0,weights_loaded=0,forwards=0,searches=0,worker=cw.__file__,alns_source=alns.__file__,cpu_affinity=sorted(os.sched_getaffinity(0))); (r/'preflight.json').write_text(json.dumps(value)); print(json.dumps(value))"
        # JAX imports are constrained to CPU during import-only preflight.
        command='taskset -c '+str(read(LOCAL/'execution.json')['runtime']['cpu'])+' env CUDA_VISIBLE_DEVICES= JAX_PLATFORMS=cpu OMP_NUM_THREADS=1 OPENBLAS_NUM_THREADS=1 MKL_NUM_THREADS=1 '+PY+' -B -c '+shlex.quote(code)
        value=transport.remote_exec(c,command);save(LOCAL/'preflight.json',json.loads(value));print(value)
    finally:
        if s:s.close()
        c.close()

def start():
    assert read(LOCAL/'preflight.json')['status']=='PASS_REAL_PAYLOAD_PREFLIGHT'
    if (LOCAL/'start_attempt.json').exists():raise RuntimeError('start already attempted')
    save(LOCAL/'start_attempt.json',dict(utc=dt.datetime.now(dt.timezone.utc).isoformat(),automatic_retry=False))
    c=connect()
    try:
        transport.remote_exec(c,'tmux new-session -d -s contextual_removal_20261027 '+shlex.quote('bash '+REMOTE+'/job.sh'))
        save(LOCAL/'started.json',dict(remote=REMOTE,session='contextual_removal_20261027',started_once=True))
    finally:c.close()

def status():
    c=connect()
    try:
        code="from pathlib import Path; import json; r=Path("+repr(REMOTE)+"); p=r/'outputs/progress.jsonl'; lines=p.read_text().splitlines() if p.exists() else []; print(json.dumps(dict(exit=(r/'run.exit').read_text() if (r/'run.exit').exists() else None,completion=json.loads((r/'outputs/completion.json').read_text()) if (r/'outputs/completion.json').exists() else None,last=[json.loads(x) for x in lines[-2:]],failure=(r/'outputs/failure.log').read_text()[-4000:] if (r/'outputs/failure.log').exists() else None)))"
        value=execute(c,code);save(LOCAL/'last_status.json',json.loads(value));print(value)
    finally:c.close()

def pull():
    c=connect();s=None
    try:
        code="from pathlib import Path; import json,hashlib,zipfile; r=Path("+repr(REMOTE)+"); w=r/'workspace'; src=json.loads((w/'payload_manifest.json').read_text()); changed=[n for n,h in src.items() if hashlib.sha256((w/n).read_bytes()).hexdigest()!=h]; (r/'postrun_identity.json').write_text(json.dumps(dict(status='PASS' if not changed else 'FAIL',files=len(src),changed=changed))); files=[p for p in (r/'outputs').rglob('*') if p.is_file()]+[r/n for n in ('run.log','run.exit','started_utc.txt','finished_utc.txt','preflight.json','postrun_identity.json') if (r/n).is_file()]; m={p.relative_to(r).as_posix():hashlib.sha256(p.read_bytes()).hexdigest() for p in files}; (r/'output_manifest.json').write_text(json.dumps(m)); z=zipfile.ZipFile(r/'delivery.zip','w',zipfile.ZIP_DEFLATED); [z.write(p,p.relative_to(r).as_posix()) for p in files]; z.write(r/'output_manifest.json','output_manifest.json');z.close();print(json.dumps(dict(files=len(files),bytes=(r/'delivery.zip').stat().st_size)))"
        print(execute(c,code));s=transport.open_sftp(c);s.get(REMOTE+'/delivery.zip',str(LOCAL/'delivery.zip'))
        dest=LOCAL/'remote';dest.mkdir(exist_ok=False)
        zipfile.ZipFile(LOCAL/'delivery.zip').extractall(dest)
        m=read(dest/'output_manifest.json');bad=[n for n,h in m.items() if hashlib.sha256((dest/n).read_bytes()).hexdigest()!=h]
        save(LOCAL/'download_verification.json',dict(status='PASS' if not bad else 'FAIL',files=len(m),mismatch=bad))
        if bad:raise ValueError('download mismatch')
    finally:
        if s:s.close()
        c.close()

if __name__=='__main__':
    p=argparse.ArgumentParser();p.add_argument('command',choices=('inventory','package','deploy','start','status','pull'));a=p.parse_args();globals()[a.command]()
