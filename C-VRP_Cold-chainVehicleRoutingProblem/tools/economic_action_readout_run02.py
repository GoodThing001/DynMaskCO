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
LOCAL = E / 'results/static_delivery/economic_action_readout_20261025/run02'
REMOTE = '/home/hzeng/project/MASKCO-Main/C-VRP_Cold-chainVehicleRoutingProblem/research/economic_action_readout_20261025/run02'
WORK = REMOTE + '/workspace'
SESSION = 'maskco_economic_action_readout_20261025_run02'
PREPARED = ROOT / 'research/paper_preparation_20261023/economic_action_readout_prepared_20261025'
for name, value in (('LOCAL', LOCAL), ('REMOTE', REMOTE), ('WORK', WORK), ('SESSION', SESSION)):
    setattr(transport, name, value)
read, sha = transport.read, transport.sha


def save(path, value):
    with Path(path).open('x', encoding='utf-8') as stream:
        json.dump(value, stream, ensure_ascii=False, indent=2, allow_nan=False)


def prepare():
    import copy
    import os
    import subprocess
    import sys
    import psutil
    LOCAL.mkdir(parents=True, exist_ok=False)
    prior = E / 'results/static_delivery/economic_action_readout_20261025/run01'
    if read(prior / 'outputs/completion.json')['status'] != 'NOT_COMPLETE':
        raise ValueError('preserved run01 failure identity required')
    # Only the single regression affected by the logging change is executed.
    before = psutil.Process().cpu_affinity(); psutil.Process().cpu_affinity([min(before)])
    env = dict(os.environ, OMP_NUM_THREADS='1', OPENBLAS_NUM_THREADS='1', MKL_NUM_THREADS='1',
        NUMEXPR_NUM_THREADS='1', JAX_PLATFORMS='cpu', CUDA_VISIBLE_DEVICES='',
        PYTHONPATH=str(E/'scripts')+os.pathsep+str(E/'scripts/static_profit'), PYTHONUTF8='1')
    command = [sys.executable, '-B', str(E/'scripts/tests/test_economic_action_progress.py')]
    with (LOCAL/'regression.log').open('x', encoding='utf-8') as log:
        result = subprocess.run(command, env=env, stdout=log, stderr=subprocess.STDOUT, timeout=300)
    save(LOCAL/'regression.json',dict(status='PASS' if result.returncode==0 else 'FAIL',tests=1,
        command=command,exit_code=result.returncode,P0_repeated=False,old_integration_tests_repeated=False,
        complete_backbone_forwards=0,head_updates=0,real_instance_reads=0,route_evaluations=0))
    if result.returncode:raise ValueError('actual progress writer regression failed')
    p0 = read(PREPARED / 'datafree_run01/tests.json')
    previous_tests = read(prior/'integration_tests.json')
    if p0['status']!='PASS_P0_DATAFREE_ONLY' or previous_tests['status']!='PASS':
        raise ValueError('inherited preparation evidence missing')
    plan = read(prior/'execution.json')
    original_request = read(PREPARED/'recipe_and_request_DRAFT.json')
    for field in ('fitting','prepared_heads','deterministic_rules','checkpoint_reference','stage_limits_seconds','request_pool_DRAFT'):
        if plan[field]!=original_request[field]:raise ValueError('locked recipe mismatch: '+field)
    manifest = read(prior/'output_manifest.json')
    inherited = ['outputs/P1/'+name for name in ('frozen_identity.json','identity_readout_checks.json',
        'cache_extraction.jsonl','extraction.json','supervision.json')]
    inherited += ['outputs/P1/cache/'+c['id']+'.npz' for c in plan['contexts']]
    hashes={name:manifest[name] for name in inherited}
    hashes['execution.json']=sha(prior/'execution.json')
    plan['cache_reuse']=dict(path=REMOTE.replace('/run02','/run01'),files=hashes,
        history_updates=1,new_updates=3600,cumulative_updates_if_complete=3601,
        inherited_backbone_forwards=16,new_P1_backbone_forwards=0,reextract_allowed=False)
    plan['runtime']=dict(cpu=3,gpu_index=None,gpu_uuid=None)
    plan['positions_path']=plan['positions_path'].replace('/run01/','/run02/')
    sys.path[:0]=[str(E/'scripts'),str(E/'scripts/static_profit')]
    from economic_action_cached_p1 import verify_cache_source
    local_plan=copy.deepcopy(plan);local_plan['cache_reuse']['path']=str(prior)
    _,cache_proof=verify_cache_source(local_plan)
    save(LOCAL/'cache_source_verification.json',cache_proof)
    policy=read(prior/'scope.json')
    for phase in policy:policy[phase]['scope_id']='economic-action-readout-run02-'+phase
    save(LOCAL/'authorization.json',dict(status='AUTHORIZED_RUN02_CACHED_P1_CONDITIONAL_P2_ONCE',
        utc=datetime.datetime.now(datetime.timezone.utc).isoformat(),direct_user_approval=True,
        source='run01 read-only cache, six identity initializations, fresh Adam; all original gates',
        new_P1_full_forwards=0,history_full_forwards=16,history_updates=1,new_updates=3600,
        P2_units=64,P2_requires_all_P1=True,target=REMOTE,automatic_retry=False,
        base_budget=[16,5,4,4],validation_added=0,monitor='PAUSED',history_immutable=True))
    save(LOCAL/'request_before_selection.json',plan);save(LOCAL/'scope.json',policy)
    files=read(prior/'source_files.json')
    files.remove(E.name+'/scripts/tests/test_economic_action_integration.py')
    files += [E.name+'/scripts/tests/test_economic_action_progress.py',
              E.name+'/scripts/static_profit/economic_action_cached_p1.py']
    save(LOCAL/'source_files.json',sorted(files))
    save(LOCAL/'inherited_test_records.json',dict(P0=p0,run01_integration=previous_tests,repeated=False))
    print(json.dumps(dict(status='PREPARED_RUN02_ONCE',source_files=len(files),cache_contexts=16,
        new_P1_backbone_forwards=0,regression_tests=1,target=REMOTE)))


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
                raise ValueError('target run02 already exists; stop without upload')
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
        worker = [base.PYTHON,'-B',ext+'/scripts/static_profit/economic_action_study_worker.py',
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
            'timeout --kill-after=5s 18000s '+' '.join(shlex.quote(x) for x in worker)+' > '+REMOTE+'/run.log 2>&1',
            'rc=$?','echo "$rc" > '+REMOTE+'/process.exit.original','echo "$rc" > '+REMOTE+'/run.exit',
            'date -u +%Y-%m-%dT%H:%M:%SZ > '+REMOTE+'/finished_utc.txt',
            base.PYTHON+' -B -c '+shlex.quote(collect),'exit "$rc"']
        (LOCAL/'job.sh').write_text('\n'.join(job)+'\n',encoding='utf-8',newline='\n')
        save(LOCAL/'locked_commands.json', dict(local_prepare='python -B C-VRP_Cold-chainVehicleRoutingProblem/tools/economic_action_readout_run02.py prepare',
            local_execute='python -B C-VRP_Cold-chainVehicleRoutingProblem/tools/economic_action_readout_run02.py execute',
            worker=worker, start='tmux new-session -d -s '+SESSION+' '+shlex.quote('exec taskset -c 3 bash '+REMOTE+'/job.sh'),
            target=REMOTE, gpu_index=int(gpu[0]),gpu_uuid=gpu[2].strip(),cpu=3, total_protection_seconds=18000))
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
            original_train_instances=['r101','r201','rc101','rc201'], original_action_rows=20800, cache_source_readonly=plan['cache_reuse']['path'],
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
        preflight='''import sys,json,os,unittest,importlib.util
from pathlib import Path
from unittest.mock import patch
sys.path[:0]=[%r,%r]
from project_paths import validate_layout
layout=validate_layout()
import economic_action_study_worker as worker, economic_action_cached_p1,profit_core,profit_neural
worker.validate(json.loads(Path(%r).read_text()),json.loads(Path(%r).read_text()))
spec=importlib.util.spec_from_file_location('readout_progress',%r);m=importlib.util.module_from_spec(spec);spec.loader.exec_module(m)
with patch.object(profit_core,'load_original',side_effect=AssertionError('raw instance read')),patch.object(profit_core.PublicationModel,'route',side_effect=AssertionError('route evaluation')):
 result=unittest.TextTestRunner(verbosity=2).run(unittest.defaultTestLoader.loadTestsFromTestCase(m.ProgressRegression))
 assert result.wasSuccessful() and result.testsRun==1
proof=dict(status='PASS_LIMITED_DATAFREE_PREFLIGHT',tests=1,layout=layout,cpu_affinity=sorted(os.sched_getaffinity(0)),real_instance_reads=0,real_weight_reads=0,complete_model_forwards=0,route_evaluations=0,P0_repeated=False)
Path(%r).write_text(json.dumps(proof));print(json.dumps(proof))''' % (ext+'/scripts',ext+'/scripts/static_profit',WORK+'/execution.json',WORK+'/scope.json',ext+'/scripts/tests/test_economic_action_progress.py',REMOTE+'/preflight.json')
        save(LOCAL/'preflight_attempt.json',dict(attempt=1,seconds_limit=120,retries=0))
        response = transport.remote_exec(client,'exec taskset -c 3 timeout 120s env JAX_PLATFORMS=cpu CUDA_VISIBLE_DEVICES= OMP_NUM_THREADS=1 OPENBLAS_NUM_THREADS=1 MKL_NUM_THREADS=1 '+base.PYTHON+' -B -c '+shlex.quote(preflight))
        (LOCAL/'preflight.log').write_text(response,encoding='utf-8')
        sf=transport.open_sftp(client)
        try:sf.get(REMOTE+'/preflight.json',str(LOCAL/'preflight.json'))
        finally:sf.close()
        if read(LOCAL/'preflight.json')['status']!='PASS_LIMITED_DATAFREE_PREFLIGHT':
            raise ValueError('remote preflight failed')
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
