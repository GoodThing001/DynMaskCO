"""Transport for the authorized terminal sequence continuation."""
import argparse
import datetime as dt
import hashlib
import json
from pathlib import Path
import shlex
import shutil
import subprocess
import sys
import zipfile
import contextual_removal_transport as shared

ROOT=Path(__file__).resolve().parents[2]
E=ROOT/'C-VRP_Cold-chainVehicleRoutingProblem'
BASE=E/'results/static_delivery/terminal_sequence_policy_campaign_20261028'
OLD=BASE/'attempt01';LOCAL=BASE/'attempt02'
PREP=ROOT/'research/paper_preparation_20261023/bottleneck_plan/terminal_sequence_resume_preflight_20261028'
REMOTE='/home/hzeng/project/MASKCO-Main/C-VRP_Cold-chainVehicleRoutingProblem/research/terminal_sequence_policy_campaign_20261028/attempt02'
WORKSPACE=REMOTE+'/workspace'
SESSION='terminal_sequence_policy_20261028_attempt02'
PREFIX='C-VRP_Cold-chainVehicleRoutingProblem/scripts/static_profit/'
WORKER=PREFIX+'terminal_sequence_resume_worker.py'
MODULES=('terminal_sequence_resume_worker','terminal_sequence_resume_accounting','terminal_sequence_resume_support','terminal_sequence_resume_report')
ACTIVE='2026-10-28T06:35:26+00:00'
read=shared.read;save=shared.save;PY=shared.PY
shared.LOCAL=LOCAL;shared.transport.LOCAL=LOCAL

def inventory():
    LOCAL.mkdir(exist_ok=False)
    save(LOCAL/'authorization.json',dict(authorized=True,active_start_utc=ACTIVE,
        prepared_version=str(PREP),single_start=True,automatic_retry=False,
        historical_wall_s=2231.852432,engineering_review_upper_s=3600))
    shared.inventory()

def package():
    resource=read(LOCAL/'remote_inventory.json')
    cpu=min(resource['allowed_cpus'],key=lambda i:(resource['cpu_percent'][i],i))
    choices=[row.split(',') for row in resource['gpus'].splitlines() if '5090' in row]
    chosen=max(choices,key=lambda r:float(r[3]))
    runtime=dict(cpu=cpu,gpu_index=int(chosen[0]),gpu_uuid=chosen[1].strip(),threads=1,shared=True)
    save(LOCAL/'runtime.json',runtime)
    save(LOCAL/'prelaunch.json',dict(load=0,wait=0,environment=0,training=0,post=0,GPU=0))
    save(LOCAL/'prelaunch_classification.json',dict(
        implementation='All preparation, transfer and CPU-only import checks count from active_start_utc toward implementation and end-to-end.',
        zero_phases='No numerical loading, resource queue, environment construction, training, postprocessing or GPU allocation before launch.',
        review='The separate 3600-second review upper bound is charged by the supplied generator, not duplicated here.'))
    subprocess.run([sys.executable,'-B',str(PREP/'build_resume_plan.py'),'--origin',str(OLD),
        '--out',str(LOCAL/'plan_workspace'),'--remote-workspace',WORKSPACE,
        '--active-start-utc',ACTIVE,'--prelaunch-json',str(LOCAL/'prelaunch.json'),
        '--runtime-json',str(LOCAL/'runtime.json'),'--authorized'],check=True)
    shutil.copyfile(LOCAL/'plan_workspace/execution.json',LOCAL/'execution.json')
    with zipfile.ZipFile(OLD/'payload.zip') as z:
        names=z.namelist()
        if len(names)!=len(set(names)):raise ValueError('origin duplicate ZIP member')
        entries={n:z.read(n) for n in names if n!='payload_manifest.json'}
    for path in (LOCAL/'plan_workspace').rglob('*'):
        if path.is_file():entries[path.relative_to(LOCAL/'plan_workspace').as_posix()]=path.read_bytes()
    for name in MODULES:entries[PREFIX+name+'.py']=(PREP/'prepared'/f'{name}.py').read_bytes()
    manifest={n:hashlib.sha256(raw).hexdigest() for n,raw in entries.items()}
    with zipfile.ZipFile(LOCAL/'payload.zip','x',zipfile.ZIP_DEFLATED) as z:
        for n,raw in sorted(entries.items()):z.writestr(n,raw)
        z.writestr('payload_manifest.json',json.dumps(manifest))
    save(LOCAL/'payload_manifest.json',manifest)
    save(LOCAL/'locked_transport.json',dict(remote=REMOTE,workspace=WORKSPACE,session=SESSION,
        worker=WORKER,modules=MODULES,runtime=runtime,files=len(manifest),single_start=True))
    print(json.dumps(dict(runtime=runtime,files=len(manifest),bytes=(LOCAL/'payload.zip').stat().st_size,
        deadline=read(LOCAL/'execution.json')['deadline_utc'])))

def cpu_command(code=None,entry=False):
    runtime=read(LOCAL/'runtime.json')
    command=f'taskset -c {runtime["cpu"]} env -u STATIC_PROFIT_SCOPE_FILE CUDA_VISIBLE_DEVICES= JAX_PLATFORMS=cpu OMP_NUM_THREADS=1 OPENBLAS_NUM_THREADS=1 MKL_NUM_THREADS=1 NUMEXPR_NUM_THREADS=1 {PY} -B '
    return command+(f'{WORKSPACE}/{WORKER} --plan {WORKSPACE}/execution.json --out {REMOTE}/outputs --check-only' if entry else '-c '+shlex.quote(code))

def deploy():
    c=shared.connect();s=None
    try:
        s=shared.transport.open_sftp(c)
        from static_rrp_remote import parents
        try:s.stat(REMOTE)
        except FileNotFoundError:parents(s,WORKSPACE)
        else:raise FileExistsError(REMOTE)
        s.put(str(LOCAL/'payload.zip'),REMOTE+'/payload.zip')
        code='''from pathlib import Path
import zipfile,json,hashlib,sys,os,signal
r=Path(REMOTE);w=r/'workspace'
with zipfile.ZipFile(r/'payload.zip') as z:
 assert len(z.namelist())==len(set(z.namelist()))
 z.extractall(w)
m=json.loads((w/'payload_manifest.json').read_text())
changed=[n for n,h in m.items() if hashlib.sha256((w/n).read_bytes()).hexdigest()!=h]
assert not changed,changed
sys.path.insert(0,str(w/'C-VRP_Cold-chainVehicleRoutingProblem/scripts/static_profit'))
import terminal_sequence_resume_worker as worker
import terminal_sequence_resume_accounting as accounting
import terminal_sequence_resume_support as support
import terminal_sequence_resume_report as report
import terminal_sequence_policy,profit_core,profit_search,timed_search,profit_neural
assert worker.Quota is accounting.Quota
assert worker.Continuation is support.Continuation
modules=[worker,accounting,support,report]
for module in modules:
 p=Path(module.__file__)
 assert p==w/'C-VRP_Cold-chainVehicleRoutingProblem/scripts/static_profit'/(module.__name__+'.py')
 raw=p.read_bytes();assert b'\\r' not in raw and raw.endswith(b'\\n') and not raw.startswith(b'\\xef\\xbb\\xbf')
for name in ('SIGALRM','SIGUSR1','setitimer'):assert hasattr(signal,name)
assert not (r/'outputs').exists()
value=dict(status='PASS_NONNUMERICAL_IMPORTS',files=len(m),modules={a.__name__:a.__file__ for a in modules},signals=['SIGALRM','SIGUSR1','setitimer'],cpu_affinity=sorted(os.sched_getaffinity(0)),python=sys.executable,real_instances=0,weights_loaded=0,forwards=0,searches=0,outputs_created=False)
(r/'preflight.json').write_text(json.dumps(value));print(json.dumps(value))
'''.replace('REMOTE',repr(REMOTE))
        raw=shared.transport.remote_exec(c,cpu_command(code));value=json.loads(raw)
        save(LOCAL/'preflight_imports.json',value);print(raw)
        raw=shared.transport.remote_exec(c,cpu_command(entry=True))
        (LOCAL/'entry_check.stdout').write_text(raw,encoding='utf-8')
        value=json.loads(raw)
        if value.get('status')!='PASS_CONTINUATION_ENTRY':raise ValueError(value)
        save(LOCAL/'entry_check.json',value)
        result=dict(status='PASS_CONTINUATION_ENTRY',imports=read(LOCAL/'preflight_imports.json'),entry=value)
        save(LOCAL/'preflight.json',result)
        with s.open(REMOTE+'/preflight.json','wb') as f:f.write((LOCAL/'preflight.json').read_bytes())
        print(raw)
    finally:
        if s:s.close()
        c.close()

def start():
    assert read(LOCAL/'preflight.json')['status']=='PASS_CONTINUATION_ENTRY'
    if (LOCAL/'start_attempt.json').exists():raise RuntimeError('start already attempted')
    plan=read(LOCAL/'execution.json');runtime=plan['runtime']
    remaining=int((dt.datetime.fromisoformat(plan['worker_deadline_utc'])-dt.datetime.now(dt.timezone.utc)).total_seconds())
    if remaining<=0:raise RuntimeError('no worker time remaining')
    job='\n'.join(['#!/bin/bash','set -u','ulimit -c 0','unset STATIC_PROFIT_SCOPE_FILE',
        'export OMP_NUM_THREADS=1 OPENBLAS_NUM_THREADS=1 MKL_NUM_THREADS=1 NUMEXPR_NUM_THREADS=1',
        f'export CUDA_VISIBLE_DEVICES={runtime["gpu_index"]} JAX_PLATFORMS=cuda',
        'export XLA_PYTHON_CLIENT_PREALLOCATE=false XLA_PYTHON_CLIENT_MEM_FRACTION=0.125',
        'export XLA_FLAGS="--xla_gpu_autotune_level=4"',
        f'date -u +%Y-%m-%dT%H:%M:%SZ > {REMOTE}/started_utc.txt',
        f'timeout --kill-after=4s {remaining}s taskset -c {runtime["cpu"]} {PY} -B {WORKSPACE}/{WORKER} --plan {WORKSPACE}/execution.json --out {REMOTE}/outputs > {REMOTE}/run.log 2>&1',
        'rc=$?',f'echo "$rc" > {REMOTE}/run.exit',f'date -u +%Y-%m-%dT%H:%M:%SZ > {REMOTE}/finished_utc.txt','exit "$rc"',''])
    (LOCAL/'job.sh').write_bytes(job.encode())
    c=shared.connect();s=None
    try:
        s=shared.transport.open_sftp(c);s.put(str(LOCAL/'job.sh'),REMOTE+'/job.sh')
        assert s.open(REMOTE+'/job.sh','rb').read()==(LOCAL/'job.sh').read_bytes()
        shared.transport.remote_exec(c,'bash -n '+shlex.quote(REMOTE+'/job.sh'))
        save(LOCAL/'start_attempt.json',dict(utc=dt.datetime.now(dt.timezone.utc).isoformat(),remaining_s=remaining,automatic_retry=False))
        shared.transport.remote_exec(c,'tmux new-session -d -s '+SESSION+' '+shlex.quote('bash '+REMOTE+'/job.sh'))
        save(LOCAL/'started.json',dict(remote=REMOTE,session=SESSION,started_once=True))
        print(json.dumps(read(LOCAL/'started.json')))
    finally:
        if s:s.close()
        c.close()

def status():
    c=shared.connect()
    try:
        code='''from pathlib import Path
import json
r=Path(REMOTE);o=r/'outputs'
def tail(p):
 if not p.is_file():return None
 lines=p.read_text().splitlines()
 return [json.loads(x) for x in lines[-2:]]
value=dict(exit=(r/'run.exit').read_text() if (r/'run.exit').is_file() else None,completion=json.loads((o/'completion.json').read_text()) if (o/'completion.json').is_file() else None,progress=tail(o/'progress.jsonl'),preparation=tail(o/'preparation_progress.jsonl'),training=tail(o/'training_progress.jsonl'),failure=(o/'failure.log').read_text()[-4000:] if (o/'failure.log').is_file() else None)
print(json.dumps(value))
'''.replace('REMOTE',repr(REMOTE))
        raw=shared.execute(c,code);save(LOCAL/'last_status.json',json.loads(raw));print(raw)
    finally:c.close()

def pull():
    import completion_lookahead_amended_run as recovery
    recovery.LOCAL=LOCAL;recovery.REMOTE=REMOTE
    recovery.study.shared.LOCAL=LOCAL;recovery.study.shared.transport.LOCAL=LOCAL
    recovery.pull()

if __name__=='__main__':
    parser=argparse.ArgumentParser();parser.add_argument('command',choices=('inventory','package','deploy','start','status','pull'))
    globals()[parser.parse_args().command]()
