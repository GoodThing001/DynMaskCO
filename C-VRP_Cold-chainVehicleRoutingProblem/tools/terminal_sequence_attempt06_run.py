"""One-shot transport binding for the authorized development continuation."""
import argparse
import datetime as dt
import hashlib
import json
from pathlib import Path
import shlex
import shutil
import subprocess
import sys
import traceback
import zipfile
import contextual_removal_transport as shared

ROOT=Path(__file__).resolve().parents[2];E=ROOT/'C-VRP_Cold-chainVehicleRoutingProblem'
BASE=E/'results/static_delivery/terminal_sequence_policy_campaign_20261028'
OLD=BASE/'attempt02';LOCAL=BASE/'attempt06';PREP=ROOT/'_ts05p';SOURCE=ROOT/'_ts04'
RESEARCH=ROOT/'research/paper_preparation_20261023/bottleneck_plan/terminal_sequence_development_resume_plan_20261028'
REMOTE='/home/hzeng/project/MASKCO-Main/_ts06r';WORK=REMOTE+'/w'
ORIGIN_REMOTE='/home/hzeng/project/MASKCO-Main/C-VRP_Cold-chainVehicleRoutingProblem/research/terminal_sequence_policy_campaign_20261028/attempt02'
SESSION='terminal_sequence_attempt06';PY=shared.PY;ACTIVE='2026-10-29T03:11:00+00:00'
PREFIX='C-VRP_Cold-chainVehicleRoutingProblem/scripts/static_profit/'
MODULES=tuple('terminal_sequence_development_'+x+'.py' for x in ('worker','support','report'))
WORKER=PREFIX+MODULES[0];read=shared.read;save=shared.save
shared.LOCAL=LOCAL;shared.transport.LOCAL=LOCAL

def inventory(workspace):
    LOCAL.mkdir(exist_ok=False)
    save(LOCAL/'authorization.json',dict(active_start_utc=ACTIVE,attempt='attempt06',authorized=True,automatic_retry=False))
    shared.inventory()

def adapt(workspace):
    if not workspace.is_absolute() or workspace!=ROOT/'_ts06':raise ValueError('Fixed absolute workspace required')
    workspace.mkdir(exist_ok=True)
    if any(p.name!='regression' for p in workspace.iterdir()):raise ValueError('fresh entry-owned workspace required')
    for name in ('MASKCO_code','C-VRP_Cold-chainVehicleRoutingProblem'):shutil.copytree(SOURCE/name,workspace/name)
    for name in ('environment_plan.json','sources.json','scope.json'):shutil.copyfile(SOURCE/name,workspace/name)
    for name in MODULES:shutil.copyfile(PREP/name,workspace/PREFIX/name)
    latest=read(BASE/'attempt05/delivery_accounting.json');charge=latest['cumulative_time_charges']
    values=dict(end_to_end_s=charge['end_to_end_upper_s'],implementation_s=charge['implementation_upper_s'],post_s=charge['post_recovery_report_upper_s'],load_s=charge['load_s'],wait_s=charge['wait_s'],environment_s=charge['environment_s'],training_s=charge['training_s'],GPU_s=charge['GPU_upper_s'])
    support_path=workspace/PREFIX/'terminal_sequence_development_support.py'
    lines=support_path.read_text(encoding='utf-8').splitlines()
    lines=[('HISTORY_TIME='+repr(values)) if line.startswith('HISTORY_TIME=') else ('CONTINUATION_WINDOW_S='+repr(latest['continuation_window_remaining_s'])) if line.startswith('CONTINUATION_WINDOW_S=') else line for line in lines]
    support_path.write_text(('\n'.join(lines)+'\n').replace("'attempt05'","'attempt06'"),encoding='utf-8',newline='\n')
    worker_path=workspace/PREFIX/'terminal_sequence_development_worker.py'
    worker_path.write_text(worker_path.read_text(encoding='utf-8').replace("'attempt05'","'attempt06'"),encoding='utf-8',newline='\n')
    report_path=workspace/PREFIX/'terminal_sequence_development_report.py'
    report_text=report_path.read_text(encoding='utf-8').replace("'attempt05'","'attempt06'")
    old_fee="score['equivalent_loss_cost_U']-score['quality_loss_value_U']-score['refrigeration_cost_U']"
    replacement="sum(r['distance_cost_U'] for r in rows if r['panel']==panel and r['case']==case and r['arm']==arm and r['status']=='VALID_60S')/3"
    report_text=report_text.replace("score['quality_loss_value_U'],"+old_fee+",score['refrigeration_cost_U']", "score['quality_loss_value_U'],"+replacement+",score['refrigeration_cost_U']")
    report_path.write_text(report_text,encoding='utf-8',newline='\n')
    inherited=workspace/'inherited';inherited.mkdir()
    shutil.copytree(OLD/'remote/outputs',inherited/'attempt02_outputs')
    for src,target in ((OLD/'execution.json','attempt02_execution.json'),(OLD/'delivery_accounting.json','attempt02_delivery_accounting.json'),
        (BASE/'attempt04/delivery_accounting.json','attempt04_delivery_accounting.json'),(BASE/'attempt05/delivery_accounting.json','attempt05_delivery_accounting.json')):shutil.copyfile(src,inherited/target)
    shutil.copyfile(PREP/'review_accounting.json',workspace/'review_accounting.json')
    sys.path.insert(0,str(workspace/PREFIX));import terminal_sequence_development_support as support
    resource=read(LOCAL/'remote_inventory.json');cpu=min(resource['allowed_cpus'],key=lambda i:(resource['cpu_percent'][i],i))
    chosen=max((r.split(',') for r in resource['gpus'].splitlines() if '5090' in r),key=lambda r:float(r[3]))
    plan=read(OLD/'execution.json')
    plan.update(authorization='AUTHORIZED_TERMINAL_SEQUENCE_DEVELOPMENT_CONTINUATION',workspace=WORK,
        runtime=dict(cpu=cpu,gpu_index=int(chosen[0]),gpu_uuid=chosen[1].strip(),threads=1,shared=True),
        limits=dict(plan['limits'],search_starts=145,online_s=8700,training_s=10200,post_s=6000),
        development_resume=dict(inherited_valid_ids=[c['id'] for c in plan['locked_matrices']['development512'][:13]]))
    support.bind_deadlines(plan,dt.datetime.fromisoformat(ACTIVE));save(workspace/'execution.json',plan);save(LOCAL/'execution.json',plan)
    runner='''import os,sys,runpy,unittest
from pathlib import Path
w=Path(__file__).resolve().parent;s=w/'C-VRP_Cold-chainVehicleRoutingProblem/scripts/static_profit'
sys.path.insert(0,str(s));os.environ['PYTHONPATH']=str(s)
scratch=Path(sys.argv[1])/'binding_scratch';sys.argv=[sys.argv[0],str(scratch)]
ns=runpy.run_path(TEST_SOURCE,run_name='entry_binding_tests')
suite=unittest.TestSuite(ns['EntryTests'](name) for name in ('test_absolute_root_from_two_cwds','test_native_failure_blocks_tests_and_preserves_code','test_real_check_only_entry_emits_json_without_run'))
result=unittest.TextTestRunner(verbosity=2).run(suite)
raise SystemExit(0 if result.wasSuccessful() else 1)
'''.replace('TEST_SOURCE',repr(str(RESEARCH/'test_attempt05_entry.py')))
    (workspace/'bound_tests.py').write_text(runner,encoding='utf-8',newline='\n')
    print('PASS_ABSOLUTE_WORKSPACE_ADAPTATION')

def package(workspace):
    if (workspace/'regression/test.exit').read_text().strip()!='0':raise RuntimeError('binding regression did not pass')
    entries={}
    for name in read(SOURCE/'payload_manifest.json'):
        if name.startswith(('C-VRP_','MASKCO_code/')):entries[name]=(workspace/name).read_bytes()
    for name in MODULES:entries[PREFIX+name]=(workspace/PREFIX/name).read_bytes()
    for name in ('execution.json','scope.json','sources.json','environment_plan.json','review_accounting.json'):
        entries[name]=(workspace/name).read_bytes()
    for path in (workspace/'inherited').glob('*.json'):entries['inherited/'+path.name]=path.read_bytes()
    manifest={n:hashlib.sha256(raw).hexdigest() for n,raw in entries.items()}
    with zipfile.ZipFile(LOCAL/'payload.zip','x',zipfile.ZIP_DEFLATED) as z:
        for name,raw in sorted(entries.items()):z.writestr(name,raw)
        z.writestr('payload_manifest.json',json.dumps(manifest))
    save(LOCAL/'payload_manifest.json',manifest)
    shutil.copytree(workspace/'regression',LOCAL/'regression')
    save(LOCAL/'locked_transport.json',dict(local=str(LOCAL),workspace=WORK,remote=REMOTE,session=SESSION,worker=WORKER,
        python=PY,runtime=read(LOCAL/'execution.json')['runtime'],active_start_utc=ACTIVE,single_start=True,files=len(manifest)))
    print('PASS_UNIQUE_PAYLOAD_PACKAGE')

def cpu_command(workspace,tail):
    p=read(LOCAL/'execution.json')
    return f'taskset -c {p["runtime"]["cpu"]} env -u STATIC_PROFIT_SCOPE_FILE CUDA_VISIBLE_DEVICES= JAX_PLATFORMS=cpu OMP_NUM_THREADS=1 OPENBLAS_NUM_THREADS=1 MKL_NUM_THREADS=1 NUMEXPR_NUM_THREADS=1 {PY} -B '+tail

def deploy(workspace):
    c=shared.connect();s=None
    try:
        s=shared.transport.open_sftp(c)
        from static_rrp_remote import parents
        try:s.stat(REMOTE)
        except FileNotFoundError:parents(s,WORK)
        else:raise FileExistsError(REMOTE)
        s.put(str(LOCAL/'payload.zip'),REMOTE+'/payload.zip')
        code='''from pathlib import Path
import json,hashlib,zipfile,shutil,sys,signal,os
r=Path(REMOTE);w=r/'w';old=Path(ORIGIN)
with zipfile.ZipFile(r/'payload.zip') as z:
 assert len(z.namelist())==len(set(z.namelist()));z.extractall(w)
m=json.loads((w/'payload_manifest.json').read_text())
assert all(hashlib.sha256((w/n).read_bytes()).hexdigest()==h for n,h in m.items())
target=w/'inherited/attempt02_outputs';shutil.copytree(old/'outputs',target)
previous=json.loads((old/'output_manifest.json').read_text())
checked=0
for n,h in previous.items():
 if n.startswith('outputs/'):
  assert hashlib.sha256((target/n[len('outputs/'):]).read_bytes()).hexdigest()==h,n
  checked+=1
sys.path.insert(0,str(w/'C-VRP_Cold-chainVehicleRoutingProblem/scripts/static_profit'))
import terminal_sequence_development_worker as worker
import terminal_sequence_development_support as support
import terminal_sequence_development_report as report
for module in (worker,support,report,worker.original,worker.original.policy):
 assert Path(module.__file__).is_relative_to(w)
for name in MODULES:
 raw=(w/'C-VRP_Cold-chainVehicleRoutingProblem/scripts/static_profit'/name).read_bytes()
 assert b'\\r' not in raw and raw.endswith(b'\\n')
for name in ('SIGALRM','SIGUSR1','setitimer'):assert hasattr(signal,name)
assert not (r/'outputs').exists()
value=dict(status='PASS_NONNUMERICAL_BINDING',files=len(m),inherited_files=checked,
 modules={a.__name__:a.__file__ for a in (worker,support,report,worker.original,worker.original.policy)},python=sys.executable,
 cpu=sorted(os.sched_getaffinity(0)),weights_loaded=0,forwards=0,route_evaluations=0,searches=0)
(r/'preflight.json').write_text(json.dumps(value));print(json.dumps(value))
'''.replace('REMOTE',repr(REMOTE)).replace('ORIGIN',repr(ORIGIN_REMOTE)).replace('MODULES',repr(MODULES))
        raw=shared.transport.remote_exec(c,cpu_command(workspace,'-c '+shlex.quote(code)));save(LOCAL/'preflight_imports.json',json.loads(raw))
        command=f'{WORK}/{WORKER} --plan {WORK}/execution.json --out {REMOTE}/outputs --check-only'
        raw=shared.transport.remote_exec(c,cpu_command(workspace,command));value=json.loads(raw)
        (LOCAL/'entry_check.stdout').write_text(raw,encoding='utf-8')
        if value.get('status')!='PASS_DEVELOPMENT_ENTRY' or value['next_update']!=513:raise ValueError(value)
        save(LOCAL/'entry_check.json',value);save(LOCAL/'preflight.json',dict(status='PASS_DEVELOPMENT_ENTRY',imports=read(LOCAL/'preflight_imports.json'),entry=value))
        with s.open(REMOTE+'/preflight.json','wb') as f:f.write((LOCAL/'preflight.json').read_bytes())
        print(json.dumps(value))
    finally:
        if s:s.close()
        c.close()

def start(workspace):
    assert read(LOCAL/'entry_check.json')['status']=='PASS_DEVELOPMENT_ENTRY'
    if (LOCAL/'start_attempt.json').exists():raise RuntimeError('start already attempted')
    plan=read(LOCAL/'execution.json');now=dt.datetime.now(dt.timezone.utc)
    if now>=dt.datetime.fromisoformat(plan['implementation_deadline_utc']):raise TimeoutError('implementation exhausted')
    remaining=int((dt.datetime.fromisoformat(plan['worker_deadline_utc'])-now).total_seconds());runtime=plan['runtime']
    job='\n'.join(['#!/bin/bash','set -u','ulimit -c 0','unset STATIC_PROFIT_SCOPE_FILE',
        'export OMP_NUM_THREADS=1 OPENBLAS_NUM_THREADS=1 MKL_NUM_THREADS=1 NUMEXPR_NUM_THREADS=1',
        f'export CUDA_VISIBLE_DEVICES={runtime["gpu_index"]} JAX_PLATFORMS=cuda',
        'export XLA_PYTHON_CLIENT_PREALLOCATE=false XLA_PYTHON_CLIENT_MEM_FRACTION=0.125',
        'export XLA_FLAGS="--xla_gpu_autotune_level=4"',f'cd {WORK}',
        f'date -u +%Y-%m-%dT%H:%M:%SZ > {REMOTE}/started_utc.txt',
        f'timeout --kill-after=4s {remaining}s taskset -c {runtime["cpu"]} {PY} -B {WORK}/{WORKER} --plan {WORK}/execution.json --out {REMOTE}/outputs > {REMOTE}/run.log 2>&1',
        'rc=$?',f'echo "$rc" > {REMOTE}/run.exit',f'date -u +%Y-%m-%dT%H:%M:%SZ > {REMOTE}/finished_utc.txt','exit "$rc"',''])
    (LOCAL/'job.sh').write_bytes(job.encode());c=shared.connect();s=None
    try:
        s=shared.transport.open_sftp(c);s.put(str(LOCAL/'job.sh'),REMOTE+'/job.sh')
        assert s.open(REMOTE+'/job.sh','rb').read()==(LOCAL/'job.sh').read_bytes()
        shared.transport.remote_exec(c,'bash -n '+shlex.quote(REMOTE+'/job.sh'))
        save(LOCAL/'start_attempt.json',dict(utc=now.isoformat(),remaining_worker_s=remaining,automatic_retry=False))
        shared.transport.remote_exec(c,'tmux new-session -d -s '+SESSION+' '+shlex.quote('bash '+REMOTE+'/job.sh'))
        save(LOCAL/'started.json',dict(session=SESSION,remote=REMOTE,started_once=True));print('STARTED_ONCE')
    finally:
        if s:s.close()
        c.close()

def status(workspace):
    c=shared.connect()
    try:
        code="from pathlib import Path;import json;r=Path("+repr(REMOTE)+");o=r/'outputs';p=o/'progress.jsonl';t=o/'training_progress.jsonl';lines=p.read_text().splitlines() if p.is_file() else [];training=t.read_text().splitlines() if t.is_file() else [];print(json.dumps(dict(exit=(r/'run.exit').read_text().strip() if (r/'run.exit').is_file() else None,last=json.loads(lines[-1]) if lines else None,training=json.loads(training[-1]) if training else None,completion=json.loads((o/'completion.json').read_text()) if (o/'completion.json').is_file() else None)))"
        raw=shared.execute(c,code);save(LOCAL/'last_status.json',json.loads(raw));print(raw)
    except Exception as exc:
        save(LOCAL/'observation_error.json',dict(error=type(exc).__name__+': '+str(exc),worker_action='none'));raise
    finally:c.close()

def pull(workspace):
    import completion_lookahead_amended_run as recovery
    c=shared.connect()
    try:
        code="from pathlib import Path;import shutil;r=Path("+repr(REMOTE)+");p=r/'capacity.jsonl';shutil.copyfile(p,r/'outputs/root_capacity.jsonl') if p.is_file() else None"
        shared.execute(c,code)
    finally:c.close()
    recovery.LOCAL=LOCAL;recovery.REMOTE=REMOTE;recovery.study.shared.LOCAL=LOCAL;recovery.study.shared.transport.LOCAL=LOCAL
    recovery.pull()

if __name__=='__main__':
    parser=argparse.ArgumentParser();parser.add_argument('command',nargs='?',default='adapt',choices=('adapt','inventory','package','deploy','start','status','pull'))
    parser.add_argument('--workspace',type=Path,required=True);args=parser.parse_args()
    if not args.workspace.is_absolute():raise ValueError('absolute workspace required')
    try:globals()[args.command](args.workspace.resolve())
    except Exception:
        if LOCAL.exists():(LOCAL/('observation_failure.log' if args.command=='status' else 'transport_failure.log')).write_text(traceback.format_exc(),encoding='utf-8')
        raise
