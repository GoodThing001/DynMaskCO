"""Explicit t2_02 continuation; inherited T1, one deployment, no retry."""
import argparse
import datetime
import hashlib
import json
from pathlib import Path
import shlex
import zipfile
import queue
import threading
import time
import traceback
import paramiko

import static_profit_remote as base

E, ROOT = base.EXT, base.ROOT
LOCAL = E / 'results/static_delivery/action_utility_calibration_20261024/t2_02'
REMOTE = '/home/hzeng/project/MASKCO-Main/C-VRP_Cold-chainVehicleRoutingProblem/research/action_utility_calibration_20261024/t2_02'
WORK = REMOTE + '/workspace'
SESSION = 'maskco_action_calibration_t2_02'
A = ROOT / 'research/paper_preparation_20261023/economic_shortlist_diagnostic_20261024'


def read(p):
    return json.loads(Path(p).read_text(encoding='utf-8'))


def sha(p):
    return hashlib.sha256(Path(p).read_bytes()).hexdigest()


def save(p, data):
    with Path(p).open('x', encoding='utf-8') as f:
        json.dump(data, f, ensure_ascii=False, indent=2, allow_nan=False)


def record(event, **data):
    if LOCAL.exists():
        with (LOCAL/'transport_events.jsonl').open('a',encoding='utf-8') as f:
            f.write(json.dumps(dict(event=event,utc=datetime.datetime.now(datetime.timezone.utc).isoformat(),**data))+'\n')


def bounded(call, seconds, close):
    result=queue.Queue()
    def invoke():
        try:result.put((True,call()))
        except BaseException as exc:result.put((False,exc))
    thread=threading.Thread(target=invoke,daemon=True)
    thread.start()
    try:ok,value=result.get(timeout=seconds)
    except queue.Empty:
        close()
        raise TimeoutError('explicit transport operation deadline '+str(seconds)+' seconds')
    if not ok:raise value
    return value


def connect(config):
    settings=json.loads(Path(config).read_text(encoding='utf-8-sig'))
    client=paramiko.SSHClient()
    client.load_system_host_keys()
    client.set_missing_host_key_policy(paramiko.AutoAddPolicy())
    begin=time.perf_counter()
    record('connect_begin',tcp_seconds=15,banner_seconds=20,auth_seconds=20,total_guard_seconds=65)
    def operation():
        client.connect(settings['host'],port=settings.get('port',22),username=settings['username'],
            password=settings.get('password'),timeout=15,banner_timeout=20,auth_timeout=20,
            look_for_keys=False,allow_agent=False)
        client.get_transport().default_channel_timeout=20
        return client,settings
    try:
        value=bounded(operation,65,client.close)
        record('connect_success',elapsed_s=time.perf_counter()-begin)
        return value
    except BaseException as exc:
        record('connect_failure',elapsed_s=time.perf_counter()-begin,error=type(exc).__name__+': '+str(exc))
        client.close()
        raise


def remote_exec(client,command):
    begin=time.perf_counter()
    record('exec_channel_begin',open_channel_seconds=20,complete_operation_guard_seconds=150)
    def operation():
        _,out,err=client.exec_command(command,timeout=20)
        out.channel.settimeout(130)
        stdout=out.read().decode('utf-8','replace')
        stderr=err.read().decode('utf-8','replace')
        code=out.channel.recv_exit_status()
        if code:raise RuntimeError('Remote operation failed ('+str(code)+'): '+stderr[-3000:])
        return stdout
    try:
        value=bounded(operation,150,client.close)
        record('exec_channel_success',elapsed_s=time.perf_counter()-begin)
        return value
    except BaseException as exc:
        record('exec_channel_failure',elapsed_s=time.perf_counter()-begin,error=type(exc).__name__+': '+str(exc))
        raise


def open_sftp(client):
    sftp=bounded(client.open_sftp,35,client.close)
    sftp.get_channel().settimeout(60)
    return sftp


def start_confirmation():
    client,_=connect(ROOT/'.vscode/sftp.json')
    try:
        code="from pathlib import Path;import json,subprocess;r=Path(%r);print(json.dumps(dict(started=(r/'started_utc.txt').exists(),done=(r/'run.exit').exists(),tmux_present=subprocess.run(['tmux','has-session','-t',%r],capture_output=True).returncode==0)))" % (REMOTE,SESSION)
        value=json.loads(remote_exec(client,'exec taskset -c 3 '+base.PYTHON+' -B -c '+shlex.quote(code)))
        save(LOCAL/'start_confirmation.json',value)
        return value
    finally:client.close()


def execute():
    LOCAL.mkdir(parents=True, exist_ok=False)
    save(LOCAL / 'authorization.json', dict(authorization='AUTHORIZED_T1_T2_ONLY',
        direct_user_approval='fixed five features/loss/regularizer; 16 f0_r0 forwards; twelve deterministic fits; archived singleton-aware admission',
        date=datetime.datetime.now(datetime.timezone.utc).isoformat(), T3_authorized=False,
        explicit_continuation='t2_02; preserve t2_01; one deployment; no repeated T1',
        total_T2_seconds=900, loading_JIT_forward_seconds=300, neural_updates=0,
        route_evaluations=0, new_action_labels=0, validation_added=0,
        budget_before=[16,5,4,4], budget_after=[16,5,4,4], retries=0, monitor='PAUSED'))
    previous=E/'results/static_delivery/action_utility_calibration_20261024/t2_01'
    original_manifest=read(previous/'archive_manifest.json')
    inherited=[]
    for name in ('scripts/static_profit/action_utility_calibration.py',
                 'scripts/static_profit/action_calibration_admission.py','scripts/tests/test_action_utility_calibration.py'):
        full=E/name;key='source/'+full.relative_to(ROOT).as_posix()
        if sha(full)!=original_manifest[key]:raise ValueError('T1 implementation changed: '+name)
        inherited.append(dict(path=full.relative_to(ROOT).as_posix(),sha256=original_manifest[key]))
    tests=read(previous/'T1_local_tests.json')
    if tests['status']!='PASS' or tests['tests']!=21:raise ValueError('inherited T1 not passed')
    for name in ('T1_local_tests.json','target_mapping.json'):
        if sha(previous/name)!=original_manifest[name]:raise ValueError('inherited T1 record changed')
        (LOCAL/name).write_bytes((previous/name).read_bytes())
    save(LOCAL/'T1_inheritance.json',dict(status='INHERITED_PASS_21_NOT_RERUN',source=str(previous.relative_to(ROOT)),
        sources=inherited,tests_rerun=0,full_data_refit=False))
    original = read(A / 'plan.json')
    catalog = read(ROOT / 'research/paper_preparation_20261023/main_model_locked_handoff_20261024/CHECKPOINTS.json')
    checkpoint = next(c for c in catalog['checkpoints'] if c['id'] == 'f0_r0')
    metadata = read(ROOT / checkpoint['metadata_reference'])
    if sha(ROOT / checkpoint['metadata_reference']) != checkpoint['metadata_sha256']:
        raise ValueError('fixed checkpoint metadata identity mismatch')
    if sha(A / 'outputs/positions.csv') != read(A / 'output_manifest.json')['outputs/positions.csv']:
        raise ValueError('archived action truth changed')
    client=None
    try:
        client, settings = connect(ROOT / '.vscode/sftp.json')
        # Identity selection only; the actual capacity gate is the single worker probe.
        cpu = 3
        inventory = '''import os,json,subprocess,psutil
print(json.dumps(dict(affinity=sorted(os.sched_getaffinity(0)),cpu_percent=psutil.cpu_percent(interval=.5),
gpu=subprocess.run(['nvidia-smi','--query-gpu=index,name,uuid,memory.free,utilization.gpu','--format=csv,noheader,nounits'],capture_output=True,text=True,check=True).stdout)))'''
        state = json.loads(remote_exec(client, 'exec taskset -c 3 ' + base.PYTHON + ' -B -c ' + shlex.quote(inventory)))
        save(LOCAL / 'selection_inventory.json', state)
        candidates = [line.split(', ') for line in state['gpu'].splitlines() if '5090' in line]
        gpu = max(candidates, key=lambda row:float(row[3]))
        positions_name = (A / 'outputs/positions.csv').relative_to(ROOT).as_posix()
        plan = dict(authorization='AUTHORIZED_T1_T2_ONLY', T3_authorized=False,
            contexts=original['contexts'], checkpoint=checkpoint,
            positions_path=WORK + '/' + positions_name,
            runtime=dict(cpu=cpu,gpu_index=int(gpu[0]),gpu_uuid=gpu[2]),
            budgets=dict(total_seconds=900,load_JIT_forward_seconds=300,forwards=16,fits=12,
                         route_evaluations=0,search_units=0,neural_updates=0),
            budget_unchanged=[16,5,4,4], new_validation_configurations=0,
            proposal='MASKCO_ACTION_UTILITY_CALIBRATION_DRAFT_V1_20261024', full_data_refit=False)
        scope = dict(schema='static-profit-scope-v1', status='ACTIVE_ACCESS_POLICY',
            scope_id='action-utility-calibration-T2-four-train-only',
            allowed=[dict(fold=0,role='train',case=c) for c in ('r101','r201','rc101','rc201')],
            operations=['infer'], artifacts=[dict(kind='checkpoint',
                path=checkpoint['remote_directory']+'/checkpoint.json',sha256=checkpoint['metadata_sha256'],
                tasks=metadata['metadata']['training_tasks'])])
        save(LOCAL / 'execution.json',plan)
        save(LOCAL / 'scope.json',scope)
        names = ['scripts/project_paths.py','scripts/static_profit/action_utility_calibration.py',
            'scripts/static_profit/action_calibration_admission.py','scripts/tests/test_action_utility_calibration.py',
            'scripts/static_profit/profit_core.py','scripts/static_profit/profit_neural.py',
            'scripts/static_profit/experiment_scope.py','tools/preflight_publication_model_v1.py',
            'comparisons/static_coldchain/adapters/publication_model_v1.py',
            'comparisons/static_coldchain/adapters/publication_model_v1_strict.py',
            'configs/static_delivery/publication_model_v1.json',
            'results/static_delivery/publication_protocol_v1_preflight_20261021/geometry_folds.json',
            'results/static_delivery/publication_protocol_v1_scientific_freeze_20261021/FREEZE_LOCK.json']
        files = [E/n for n in names] + list((ROOT/'MASKCO_code').rglob('*.py')) + [A/'outputs/positions.csv']
        config = read(E/'configs/static_delivery/publication_model_v1.json')
        for case in ('r101','r201','rc101','rc201'):
            files.append(next(p for p in (E/config['dataset']['root']).glob('*.txt') if p.stem.lower()==case))
        manifest = {p.relative_to(ROOT).as_posix():sha(p) for p in files}
        manifest.update({n:sha(LOCAL/n) for n in ('execution.json','scope.json')})
        save(LOCAL/'payload_manifest.json',manifest)
        with zipfile.ZipFile(LOCAL/'payload.zip','x',zipfile.ZIP_DEFLATED) as archive:
            for name in manifest:
                archive.write(LOCAL/name if name in ('execution.json','scope.json') else ROOT/name,name)
            archive.write(LOCAL/'payload_manifest.json','payload_manifest.json')
        save(LOCAL/'payload_identity.json',dict(files=len(manifest),bytes=(LOCAL/'payload.zip').stat().st_size,
            sha256=sha(LOCAL/'payload.zip'),contains_credentials=False,contains_weights=False,
            original_train_instances=['r101','r201','rc101','rc201'],archived_truth_only=True))
        sf = open_sftp(client)
        try:
            try:
                sf.lstat(REMOTE)
            except FileNotFoundError:
                base.ssh.parents(sf,REMOTE)
            else:
                raise ValueError('T2 namespace already exists; no overwrite or retry')
            sf.put(str(LOCAL/'payload.zip'),REMOTE+'/payload.zip')
        finally:
            sf.close()
        unpack = '''from pathlib import Path
import hashlib,zipfile,json
r=Path(%r);assert hashlib.sha256((r/'payload.zip').read_bytes()).hexdigest()==%r
w=r/'workspace';w.mkdir();zipfile.ZipFile(r/'payload.zip').extractall(w)
m=json.loads((w/'payload_manifest.json').read_text());assert all(hashlib.sha256((w/n).read_bytes()).hexdigest()==h for n,h in m.items())
print(json.dumps(dict(status='PASS_SHA',files=len(m))))''' % (REMOTE,sha(LOCAL/'payload.zip'))
        save(LOCAL/'upload_verification.json',json.loads(remote_exec(client,'exec taskset -c 3 '+base.PYTHON+' -B -c '+shlex.quote(unpack))))
        ext = WORK+'/'+E.name
        preflight = '''import sys,json,os
from pathlib import Path
from unittest.mock import patch
sys.path[:0]=[%r,%r]
from project_paths import validate_layout
layout=validate_layout()
import action_calibration_admission as worker,profit_core,profit_neural
with patch.object(profit_core,'load_original',side_effect=AssertionError('instance read')) as raw,patch.object(profit_neural,'load_checkpoint',side_effect=AssertionError('weight read')) as weights,patch.object(profit_neural,'predict',side_effect=AssertionError('forward')) as forward:
 worker.validate(json.loads(Path(%r).read_text()),json.loads(Path(%r).read_text()))
 assert raw.call_count==weights.call_count==forward.call_count==0
 proof=dict(status='PASS_IMPORT_ONLY',T1_tests_inherited=21,T1_tests_rerun=0,layout=layout,cpu_affinity=sorted(os.sched_getaffinity(0)),real_instance_reads=0,weight_loads=0,forwards=0,route_evaluations=0)
 Path(%r).write_text(json.dumps(proof))
print(json.dumps(proof))''' % (ext+'/scripts',ext+'/scripts/static_profit',WORK+'/execution.json',WORK+'/scope.json',REMOTE+'/preflight.json')
        save(LOCAL/'preflight_attempt.json',dict(attempt=1,cap_s=120,no_retry=True))
        preflight_begin=time.perf_counter()
        output=remote_exec(client,'exec taskset -c 3 timeout 120s env JAX_PLATFORMS=cpu CUDA_VISIBLE_DEVICES= OMP_NUM_THREADS=1 OPENBLAS_NUM_THREADS=1 MKL_NUM_THREADS=1 '+base.PYTHON+' -B -c '+shlex.quote(preflight))
        save(LOCAL/'preflight_timing.json',dict(elapsed_s=time.perf_counter()-preflight_begin,attempt=1,tests_rerun=0))
        (LOCAL/'preflight.log').write_text(output,encoding='utf-8')
        sf=open_sftp(client)
        sf.get(REMOTE+'/preflight.json',str(LOCAL/'preflight.json'))
        sf.close()
        if read(LOCAL/'preflight.json')['status']!='PASS_IMPORT_ONLY':
            raise ValueError('actual payload preflight failed')
        worker=[base.PYTHON,'-B',ext+'/scripts/static_profit/action_calibration_admission.py',
            '--execution',WORK+'/execution.json','--scope',WORK+'/scope.json','--out',REMOTE+'/outputs']
        collect='''from pathlib import Path
import hashlib,json
r=Path(%r);m={p.relative_to(r).as_posix():hashlib.sha256(p.read_bytes()).hexdigest() for p in (r/'outputs').rglob('*') if p.is_file()}
(r/'output_manifest.json').write_text(json.dumps(m))
source=json.loads((r/'workspace/payload_manifest.json').read_text());diff=[n for n,h in source.items() if hashlib.sha256((r/'workspace'/n).read_bytes()).hexdigest()!=h]
(r/'postrun_identity.json').write_text(json.dumps(dict(status='PASS' if not diff else 'FAIL',payload_files=len(source),changed=diff)))''' % REMOTE
        job=['#!/bin/bash','set -u','ulimit -c 0','unset STATIC_PROFIT_SCOPE_FILE',
            'export OMP_NUM_THREADS=1 OPENBLAS_NUM_THREADS=1 MKL_NUM_THREADS=1 NUMEXPR_NUM_THREADS=1',
            'export JAX_PLATFORMS=cuda CUDA_VISIBLE_DEVICES='+str(gpu[0]),
            'export XLA_PYTHON_CLIENT_PREALLOCATE=false XLA_PYTHON_CLIENT_MEM_FRACTION=0.125',
            'export XLA_FLAGS="--xla_gpu_autotune_level=4"',
            'date -u +%Y-%m-%dT%H:%M:%SZ > '+REMOTE+'/started_utc.txt',
            'timeout --kill-after=5s 900s '+' '.join(shlex.quote(x) for x in worker)+' > '+REMOTE+'/run.log 2>&1',
            'rc=$?','echo "$rc" > '+REMOTE+'/process.exit.original',
            'echo "$rc" > '+REMOTE+'/run.exit',
            'date -u +%Y-%m-%dT%H:%M:%SZ > '+REMOTE+'/finished_utc.txt',
            base.PYTHON+' -B -c '+shlex.quote(collect), 'exit "$rc"']
        script='\n'.join(job)+'\n'
        (LOCAL/'job.sh').write_text(script,encoding='utf-8',newline='\n')
        sf=open_sftp(client);sf.put(str(LOCAL/'job.sh'),REMOTE+'/job.sh');sf.close()
        save(LOCAL/'start_attempt.json',dict(attempt=1,wall_limit_s=900,load_forward_limit_s=300,
            command='exec taskset -c 3 bash '+REMOTE+'/job.sh',main_retries=0))
        remote_exec(client,'tmux new-session -d -s '+SESSION+' '+shlex.quote('exec taskset -c 3 bash '+REMOTE+'/job.sh'))
        save(LOCAL/'started.json',dict(remote=REMOTE,session=SESSION,cpu=cpu,gpu_index=int(gpu[0]),gpu_uuid=gpu[2],
            started_utc=datetime.datetime.now(datetime.timezone.utc).isoformat(),T3_authorized=False))
        print(json.dumps(dict(status='STARTED_T2_ONCE',cpu=cpu,gpu_index=int(gpu[0]),payload_files=len(manifest),payload_bytes=(LOCAL/'payload.zip').stat().st_size)))
    except BaseException as exc:
        (LOCAL/'deployment_trace.log').write_text(traceback.format_exc(),encoding='utf-8')
        if (LOCAL/'start_attempt.json').exists() and not (LOCAL/'started.json').exists():
            save(LOCAL/'start_ack_uncertain.json',dict(error=type(exc).__name__+': '+str(exc),second_start_forbidden=True))
            if client is not None:client.close()
            try:
                confirmed=start_confirmation()
                if confirmed['started'] or confirmed['done'] or confirmed['tmux_present']:
                    save(LOCAL/'started.json',dict(remote=REMOTE,session=SESSION,acknowledgment='READ_ONLY_CONFIRMED',T3_authorized=False))
                    print(json.dumps(dict(status='START_CONFIRMED_WITHOUT_RELAUNCH')))
                    return
            except BaseException as check_error:
                save(LOCAL/'start_confirmation_failure.json',dict(error=type(check_error).__name__+': '+str(check_error)))
        save(LOCAL/'deployment_failure.json',dict(status='STOP_NO_AUTO_RETRY',error=type(exc).__name__+': '+str(exc)))
        raise
    finally:
        if client is not None:client.close()


def status(pull=False):
    client,_=connect(ROOT/'.vscode/sftp.json')
    try:
        code='''from pathlib import Path
import json
r=Path(%r)
print(json.dumps(dict(done=(r/'run.exit').exists(),exit=(r/'run.exit').read_text().strip() if (r/'run.exit').exists() else None,
tail=(r/'run.log').read_text()[-1600:] if (r/'run.log').exists() else '',
completion=json.loads((r/'outputs/completion.json').read_text()) if (r/'outputs/completion.json').exists() else None)))''' % REMOTE
        state=json.loads(remote_exec(client,'exec taskset -c 3 '+base.PYTHON+' -B -c '+shlex.quote(code)))
        print(json.dumps(state,ensure_ascii=False))
        if not pull or not state['done']:
            return
        sf=open_sftp(client)
        try:
            for name in ('run.log','run.exit','process.exit.original','started_utc.txt','finished_utc.txt','output_manifest.json','postrun_identity.json'):
                sf.get(REMOTE+'/'+name,str(LOCAL/name))
            manifest=read(LOCAL/'output_manifest.json')
            for name,h in manifest.items():
                path=LOCAL/name;path.parent.mkdir(parents=True,exist_ok=True)
                if not path.exists():sf.get(REMOTE+'/'+name,str(path))
                if sha(path)!=h:raise ValueError('download SHA mismatch: '+name)
        finally:
            sf.close()
        save(LOCAL/'download_verification.json',dict(status='PASS_SHA',files=len(manifest),exit=int(state['exit'])))
    finally:
        client.close()


if __name__=='__main__':
    parser=argparse.ArgumentParser()
    parser.add_argument('action',choices=['execute','status','pull'])
    action=parser.parse_args().action
    {'execute':execute,'status':status,'pull':lambda:status(True)}[action]()
