"""Prepare, deploy once, and retrieve the authorized frozen-readout study."""
import argparse
import csv
import datetime
import json
from pathlib import Path
import shlex
import traceback
import zipfile

import action_calibration_t2_resume as transport

E, ROOT, base = transport.E, transport.ROOT, transport.base
LOCAL = E / 'results/static_delivery/economic_destroy_region_20261025/b02'
REMOTE = '/home/hzeng/project/MASKCO-Main/C-VRP_Cold-chainVehicleRoutingProblem/research/economic_destroy_region_20261025/b02'
WORK = REMOTE + '/workspace'
SESSION = 'maskco_economic_destroy_20261025_b02'
PREPARED = ROOT / 'research/paper_preparation_20261023/bottleneck_plan/economic_destroy_next_20261025'
for name, value in (('LOCAL', LOCAL), ('REMOTE', REMOTE), ('WORK', WORK), ('SESSION', SESSION)):
    setattr(transport, name, value)
read, sha = transport.read, transport.sha


def save(path, value):
    with Path(path).open('x', encoding='utf-8') as stream:
        json.dump(value, stream, ensure_ascii=False, indent=2, allow_nan=False)


def prepare():
    import os, subprocess, sys, time, shutil
    import psutil
    LOCAL.mkdir(parents=True,exist_ok=False)
    prior=E/'results/static_delivery/economic_destroy_region_20261025/b01'
    if read(prior/'completion.json')['status']!='NOT_COMPLETE':
        raise ValueError('b01 failure identity must remain NOT_COMPLETE')
    log=(prior/'datafree_tests.log').read_text(encoding='utf-8')
    inherited=[f'test_{i:02d}_' for i in range(1,13) if i!=11]
    if any(not any(line.startswith(prefix) and line.endswith('... ok') for line in log.splitlines()) for prefix in inherited):
        raise ValueError('the eleven inherited PASS records are incomplete')
    snapshot=prior/'source_snapshot'
    for name in ('economic_destroy_selection.py','economic_destroy_worker.py'):
        if (E/'scripts/static_profit'/name).read_bytes()!=(snapshot/name).read_bytes():
            raise ValueError('algorithm source differs from b01: '+name)
    test_path=E/'scripts/tests/test_economic_destroy.py'
    expected=(snapshot/test_path.name).read_text(encoding='utf-8').replace(
        'with tempfile.TemporaryDirectory() as directory:',
        "with tempfile.TemporaryDirectory(dir=Path(os.environ['ECONOMIC_DESTROY_TEST_SCRATCH'])) as directory:")
    if test_path.read_text(encoding='utf-8')!=expected:
        raise ValueError('test changes exceed the authorized temporary-directory location')
    plan=read(prior/'request_before_selection.json');policy=read(prior/'scope.json')
    save(LOCAL/'request_before_selection.json',plan);save(LOCAL/'scope.json',policy)
    save(LOCAL/'authorization.json',dict(status='AUTHORIZED_B02_EXPLICIT_RECOVERY_ONCE',units=48,
        upload_destination=REMOTE,retries=0,base_budget=[16,5,4,4],validation_added=0,monitor='PAUSED',
        inherited_checks=11,new_checks=1,b01_status='NOT_COMPLETE'))
    save(LOCAL/'path_consistency.json',dict(status='PASS_STATIC_PATH_MAPPING',local=str(LOCAL),remote=REMOTE,
        workspace=WORK,session=SESSION,remote_outputs=REMOTE+'/outputs',local_outputs=str(LOCAL/'outputs'),
        local_tool='tools/economic_destroy_b02.py',old_results_readonly=str(prior)))
    scratch=LOCAL/'scratch';scratch.mkdir()
    command=[sys.executable,'-B',str(test_path),'Contracts.test_11_real_logger_child_environment']
    env=dict(os.environ,OMP_NUM_THREADS='1',OPENBLAS_NUM_THREADS='1',MKL_NUM_THREADS='1',NUMEXPR_NUM_THREADS='1',
        JAX_PLATFORMS='cpu',CUDA_VISIBLE_DEVICES='-1',PYTHONUTF8='1',ECONOMIC_DESTROY_TEST_SCRATCH=str(scratch))
    process=psutil.Process();old_affinity=process.cpu_affinity();process.cpu_affinity([min(old_affinity)])
    start=time.perf_counter()
    try:
        with (LOCAL/'test_11.log').open('x',encoding='utf-8') as stream:
            result=subprocess.run(command,env=env,stdout=stream,stderr=subprocess.STDOUT,timeout=300)
    finally:process.cpu_affinity(old_affinity)
    save(LOCAL/'test_11.json',dict(status='PASS' if result.returncode==0 else 'FAIL',tests=1,
        command=command,exit_code=result.returncode,seconds=time.perf_counter()-start,
        cpu=min(old_affinity),threads=1,GPU=False,scratch=str(scratch),real_instances=0,model_forwards=0,route_evaluations=0))
    save(LOCAL/'inherited_checks.json',dict(source=str(prior/'datafree_tests.log'),passed=11,repeated=0,
        b01_test_seconds=read(prior/'datafree_tests.json')['seconds'],algorithm_sources_identical=True))
    if result.returncode:raise ValueError('test_11 failed; stop without deployment')
    old_readout=E/'results/static_delivery/economic_action_readout_20261025/run03'
    paths=read(old_readout/'source_files.json')
    paths=[n for n in paths if '/scripts/tests/' not in n and 'economic_action_' not in n and not n.endswith('positions.csv')]
    paths += [E.name+'/scripts/static_profit/'+n for n in ('economic_destroy_selection.py','economic_destroy_worker.py')]
    paths += [E.name+'/scripts/tests/test_economic_destroy.py']
    save(LOCAL/'source_files.json',sorted(paths))
    for name in ('下一步方案.md','给Codex的指令.txt','design_DRAFT.json','matrix48_DRAFT.csv','structural_envelope.json'):
        shutil.copy2(prior/name,LOCAL/name)
    source=LOCAL/'source_snapshot';source.mkdir()
    for path in (test_path,E/'scripts/static_profit/economic_destroy_selection.py',E/'scripts/static_profit/economic_destroy_worker.py',Path(__file__)):
        shutil.copy2(path,source/path.name)
    print(json.dumps(dict(status='PREPARED_B02',units=48,new_checks=1,inherited_checks=11,target=REMOTE)))


def execute():
    if (LOCAL / 'deployment_attempt.json').exists():
        raise ValueError('deployment attempt already recorded; zero automatic retries')
    save(LOCAL / 'deployment_attempt.json', dict(attempt=1, utc=datetime.datetime.now(datetime.timezone.utc).isoformat(), retries=0))
    client=None
    try:
        plan = read(LOCAL / 'request_before_selection.json')
        client, _ = transport.connect(ROOT / '.vscode/sftp.json')
        sf = transport.open_sftp(client)
        try:
            try:
                sf.lstat(REMOTE)
            except FileNotFoundError:
                pass
            else:
                raise ValueError('target b02 already exists; stop without upload')
        finally:
            sf.close()
        inventory = '''import json,os,subprocess,psutil
print(json.dumps(dict(affinity=sorted(os.sched_getaffinity(0)),cpu_percent=psutil.cpu_percent(interval=.5,percpu=True),gpu=subprocess.run(['nvidia-smi','--query-gpu=index,name,uuid,memory.free,utilization.gpu','--format=csv,noheader,nounits'],capture_output=True,text=True,check=True).stdout)))'''
        selected = json.loads(transport.remote_exec(client,'exec taskset -c 3 '+base.PYTHON+' -B -c '+shlex.quote(inventory)))
        save(LOCAL / 'selection_inventory.json', selected)
        gpu = max((row for row in csv.reader(selected['gpu'].splitlines()) if '5090' in row[1]), key=lambda r:float(r[3]))
        plan['runtime'].update(gpu_index=int(gpu[0]), gpu_uuid=gpu[2].strip())
        save(LOCAL / 'execution.json', plan)
        ext = WORK + '/' + E.name
        worker = [base.PYTHON,'-B',ext+'/scripts/static_profit/economic_destroy_worker.py',
            '--execution',WORK+'/execution.json','--scope',WORK+'/scope.json','--out',REMOTE+'/outputs']
        collect = '''from pathlib import Path
import hashlib,json
r=Path(%r);m={p.relative_to(r).as_posix():hashlib.sha256(p.read_bytes()).hexdigest() for p in (r/'outputs').rglob('*') if p.is_file()}
(r/'output_manifest.json').write_text(json.dumps(m))
src=json.loads((r/'workspace/payload_manifest.json').read_text());changed=[n for n,h in src.items() if hashlib.sha256((r/'workspace'/n).read_bytes()).hexdigest()!=h]
(r/'postrun_identity.json').write_text(json.dumps(dict(status='PASS' if not changed else 'FAIL',payload_files=len(src),changed=changed)))''' % REMOTE
        job=['#!/bin/bash','set -u','ulimit -c 0','unset STATIC_PROFIT_SCOPE_FILE',
            'export OMP_NUM_THREADS=1 OPENBLAS_NUM_THREADS=1 MKL_NUM_THREADS=1 NUMEXPR_NUM_THREADS=1',
            'export JAX_PLATFORMS=cuda CUDA_VISIBLE_DEVICES='+str(int(gpu[0])),
            'export XLA_PYTHON_CLIENT_PREALLOCATE=false XLA_PYTHON_CLIENT_MEM_FRACTION=0.125',
            'export XLA_FLAGS="--xla_gpu_autotune_level=4"',
            'date -u +%Y-%m-%dT%H:%M:%SZ > '+REMOTE+'/started_utc.txt',
            'timeout --kill-after=5s 10800s '+' '.join(shlex.quote(x) for x in worker)+' > '+REMOTE+'/run.log 2>&1',
            'rc=$?','echo "$rc" > '+REMOTE+'/process.exit.original','echo "$rc" > '+REMOTE+'/run.exit',
            'date -u +%Y-%m-%dT%H:%M:%SZ > '+REMOTE+'/finished_utc.txt',
            base.PYTHON+' -B -c '+shlex.quote(collect),'exit "$rc"']
        (LOCAL/'job.sh').write_text('\n'.join(job)+'\n',encoding='utf-8',newline='\n')
        save(LOCAL/'locked_commands.json', dict(local_prepare='python -B C-VRP_Cold-chainVehicleRoutingProblem/tools/economic_destroy_b02.py prepare',
            local_execute='python -B C-VRP_Cold-chainVehicleRoutingProblem/tools/economic_destroy_b02.py execute',
            worker=worker, start='tmux new-session -d -s '+SESSION+' '+shlex.quote('exec taskset -c 3 bash '+REMOTE+'/job.sh'),
            target=REMOTE, gpu_index=int(gpu[0]),gpu_uuid=gpu[2].strip(),cpu=3, total_protection_seconds=10800))
        names = read(LOCAL/'source_files.json')
        manifest = {name:sha(ROOT/name) for name in names}
        manifest.update({name:sha(LOCAL/name) for name in ('execution.json','scope.json','job.sh')})
        save(LOCAL/'payload_manifest.json',manifest)
        with zipfile.ZipFile(LOCAL/'payload.zip','x',zipfile.ZIP_DEFLATED) as archive:
            for name in manifest:
                archive.write(LOCAL/name if name in ('execution.json','scope.json','job.sh') else ROOT/name,name)
            archive.write(LOCAL/'payload_manifest.json','payload_manifest.json')
        save(LOCAL/'payload_identity.json',dict(files=len(manifest),bytes=(LOCAL/'payload.zip').stat().st_size,
            sha256=sha(LOCAL/'payload.zip'), contains_credentials=False,contains_weights=False,
            original_train_instances=['r101','r201','rc101','rc201'], new_training_updates=0, 
            checkpoint_reused_readonly=plan['checkpoint_reference']['remote_directory']))
        # Manifest and exact commands are on disk before the first upload.
        print(json.dumps(dict(phase='upload_locked_payload',files=len(manifest),bytes=(LOCAL/'payload.zip').stat().st_size,target=REMOTE)),flush=True)
        sf = transport.open_sftp(client)
        try:
            base.ssh.parents(sf,REMOTE)
            sf.put(str(LOCAL/'payload.zip'),REMOTE+'/payload.zip')
        finally:sf.close()
        unpack='''from pathlib import Path
import hashlib,json,zipfile,shutil
r=Path(%r);assert hashlib.sha256((r/'payload.zip').read_bytes()).hexdigest()==%r
w=r/'workspace';w.mkdir();zipfile.ZipFile(r/'payload.zip').extractall(w)
m=json.loads((w/'payload_manifest.json').read_text());assert all(hashlib.sha256((w/n).read_bytes()).hexdigest()==h for n,h in m.items())
shutil.copyfile(w/'job.sh',r/'job.sh')
print(json.dumps(dict(status='PASS_SHA',files=len(m))))''' % (REMOTE,sha(LOCAL/'payload.zip'))
        save(LOCAL/'upload_verification.json',json.loads(transport.remote_exec(client,'exec taskset -c 3 '+base.PYTHON+' -B -c '+shlex.quote(unpack))))
        preflight='''import sys,json,os,traceback
from pathlib import Path
from unittest.mock import patch
sys.path[:0]=[%r,%r]
from project_paths import validate_layout
import economic_destroy_worker as worker, economic_destroy_selection as selection, profit_core
from experiment_scope import Scope,restricted_scope,checkpoint_metadata
report=Path(%r)
try:
 layout=validate_layout();plan=json.loads(Path(%r).read_text());policy=json.loads(Path(%r).read_text())
 worker.validate(plan,policy)
 with restricted_scope(Scope.from_dict(policy)),patch.object(worker,'load_frozen',side_effect=AssertionError('weight load in preflight')),patch.object(profit_core.PublicationModel,'route',side_effect=AssertionError('route evaluation in preflight')):
  cp=Path(plan['checkpoint_reference']['remote_directory']);metadata=checkpoint_metadata(cp)
  assert (metadata['steps'],metadata['model']['seed'],metadata['model']['variant'])==(1440,2000,'maskco_base')
  assert metadata['files']==plan['checkpoint_reference']['files'] and (cp/'weights.npz').is_file()
  tasks=[profit_core.ProfitTask(c,fold=0,role='train').identity() for c in selection.CASES]
  assert len(tasks)==4 and len(plan['warmup_context']['removed'])==10
  assert callable(selection.RemovalRNG.choice) and callable(selection.allocate)
 proof=dict(status='PASS_REAL_CONFIG_SCOPE_PREFLIGHT',layout=layout,tasks=tasks,checkpoint_metadata_only=True,
  weights_loaded=0,forwards=0,route_evaluations=0,searches=0,cpu_affinity=sorted(os.sched_getaffinity(0)),
  immutable_public_search_and_repair=True,selector='economic_destroy_selection.RemovalRNG.choice')
 report.write_text(json.dumps(proof));print(json.dumps(dict(status=proof['status'],cases=4,units=48)))
except BaseException as exc:
 report.write_text(json.dumps(dict(status='NOT_COMPLETE',phase='preflight',error=type(exc).__name__+': '+str(exc),retry=False)))
 (report.parent/'preflight_failure.log').write_text(traceback.format_exc());raise
''' % (ext+'/scripts',ext+'/scripts/static_profit',REMOTE+'/preflight.json',WORK+'/execution.json',WORK+'/scope.json')
        save(LOCAL/'preflight_attempt.json',dict(attempt=1,seconds_limit=120,retries=0))
        response=transport.remote_exec(client,'exec taskset -c 3 timeout 120s env JAX_PLATFORMS=cpu CUDA_VISIBLE_DEVICES=-1 OMP_NUM_THREADS=1 OPENBLAS_NUM_THREADS=1 MKL_NUM_THREADS=1 NUMEXPR_NUM_THREADS=1 '+base.PYTHON+' -B -c '+shlex.quote(preflight))
        (LOCAL/'preflight.log').write_text(response,encoding='utf-8')
        sf=transport.open_sftp(client)
        try:sf.get(REMOTE+'/preflight.json',str(LOCAL/'preflight.json'))
        finally:sf.close()
        if read(LOCAL/'preflight.json')['status']!='PASS_REAL_CONFIG_SCOPE_PREFLIGHT':
            raise ValueError('actual preflight failed; main not started')
        save(LOCAL/'start_attempt.json',dict(attempt=1,retries=0,command=read(LOCAL/'locked_commands.json')['start']))
        transport.remote_exec(client,read(LOCAL/'locked_commands.json')['start'])
        save(LOCAL/'started.json',dict(remote=REMOTE,session=SESSION,cpu=3,gpu_index=int(gpu[0]),gpu_uuid=gpu[2].strip(),once=True,
            utc=datetime.datetime.now(datetime.timezone.utc).isoformat()))
        print(json.dumps(dict(status='STARTED_ONCE',remote=REMOTE,cpu=3,gpu_index=int(gpu[0]))))
    except BaseException as exc:
        (LOCAL/'deployment_trace.log').write_text(traceback.format_exc(),encoding='utf-8')
        save(LOCAL/'deployment_failure.json',dict(status='NOT_COMPLETE',error=type(exc).__name__+': '+str(exc),retry=False,
            start_ack_uncertain=(LOCAL/'start_attempt.json').exists()))
        raise
    finally:
        if client is not None:client.close()


def status(pull=False):
    client,_=transport.connect(ROOT/'.vscode/sftp.json')
    try:
        command='''from pathlib import Path
import json
r=Path(%r)
print(json.dumps(dict(done=(r/'run.exit').exists(),exit=(r/'run.exit').read_text().strip() if (r/'run.exit').exists() else None,
started=(r/'started_utc.txt').exists(),tail=(r/'run.log').read_text()[-2400:] if (r/'run.log').exists() else '',completion=json.loads((r/'outputs/completion.json').read_text()) if (r/'outputs/completion.json').exists() else None)))''' % REMOTE
        value=json.loads(transport.remote_exec(client,'exec taskset -c 3 '+base.PYTHON+' -B -c '+shlex.quote(command)))
        print(json.dumps(value,ensure_ascii=False))
        if pull and value['done']:
            sf=transport.open_sftp(client)
            try:
                for name in ('run.log','run.exit','process.exit.original','started_utc.txt','finished_utc.txt','output_manifest.json','postrun_identity.json'):
                    sf.get(REMOTE+'/'+name,str(LOCAL/name))
                manifest=read(LOCAL/'output_manifest.json')
                for name,expected in manifest.items():
                    target=LOCAL/name;target.parent.mkdir(parents=True,exist_ok=True)
                    if not target.exists():sf.get(REMOTE+'/'+name,str(target))
                    if sha(target)!=expected:raise ValueError('download identity mismatch: '+name)
            finally:sf.close()
            save(LOCAL/'download_verification.json',dict(status='PASS_SHA',files=len(manifest),exit=int(value['exit'])))
    finally:client.close()


if __name__=='__main__':
    parser=argparse.ArgumentParser();parser.add_argument('action',choices=['prepare','execute','status','pull'])
    action=parser.parse_args().action
    {'prepare':prepare,'execute':execute,'status':status,'pull':lambda:status(True)}[action]()
