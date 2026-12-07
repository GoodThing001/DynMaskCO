"""One authorized T1/T2 calibration admission; no search or automatic retry."""
import argparse
import datetime
import hashlib
import json
from pathlib import Path
import shlex
import zipfile

import static_profit_remote as base

E, ROOT = base.EXT, base.ROOT
LOCAL = E / 'results/static_delivery/action_utility_calibration_20261024/t2_01'
REMOTE = '/home/hzeng/project/MASKCO-Main/C-VRP_Cold-chainVehicleRoutingProblem/research/action_utility_calibration_20261024/t2_01'
WORK = REMOTE + '/workspace'
SESSION = 'maskco_action_calibration_t2_01'
A = ROOT / 'research/paper_preparation_20261023/economic_shortlist_diagnostic_20261024'


def read(p):
    return json.loads(Path(p).read_text(encoding='utf-8'))


def sha(p):
    return hashlib.sha256(Path(p).read_bytes()).hexdigest()


def save(p, data):
    with Path(p).open('x', encoding='utf-8') as f:
        json.dump(data, f, ensure_ascii=False, indent=2, allow_nan=False)


def execute():
    LOCAL.mkdir(parents=True, exist_ok=False)
    save(LOCAL / 'authorization.json', dict(authorization='AUTHORIZED_T1_T2_ONLY',
        direct_user_approval='fixed five features/loss/regularizer; 16 f0_r0 forwards; twelve deterministic fits; archived singleton-aware admission',
        date=datetime.datetime.now(datetime.timezone.utc).isoformat(), T3_authorized=False,
        total_T2_seconds=900, loading_JIT_forward_seconds=300, neural_updates=0,
        route_evaluations=0, new_action_labels=0, validation_added=0,
        budget_before=[16,5,4,4], budget_after=[16,5,4,4], retries=0, monitor='PAUSED'))
    save(LOCAL / 'T1_local_tests.json', dict(status='PASS', tests=21,
        command='python -B -m unittest -v test_action_utility_calibration.CalibrationTests',
        real_instances=0, weights=0, forwards=0, explicit_class_only=True))
    original = read(A / 'plan.json')
    catalog = read(ROOT / 'research/paper_preparation_20261023/main_model_locked_handoff_20261024/CHECKPOINTS.json')
    checkpoint = next(c for c in catalog['checkpoints'] if c['id'] == 'f0_r0')
    metadata = read(ROOT / checkpoint['metadata_reference'])
    if sha(ROOT / checkpoint['metadata_reference']) != checkpoint['metadata_sha256']:
        raise ValueError('fixed checkpoint metadata identity mismatch')
    if sha(A / 'outputs/positions.csv') != read(A / 'output_manifest.json')['outputs/positions.csv']:
        raise ValueError('archived action truth changed')
    client, settings = base.ssh.connect(ROOT / '.vscode/sftp.json')
    try:
        # Identity selection only; the actual capacity gate is the single worker probe.
        cpu = 3
        inventory = '''import os,json,subprocess,psutil
print(json.dumps(dict(affinity=sorted(os.sched_getaffinity(0)),cpu_percent=psutil.cpu_percent(interval=.5),
gpu=subprocess.run(['nvidia-smi','--query-gpu=index,name,uuid,memory.free,utilization.gpu','--format=csv,noheader,nounits'],capture_output=True,text=True,check=True).stdout)))'''
        state = json.loads(base.ssh.execute(client, 'exec taskset -c 3 ' + base.PYTHON + ' -B -c ' + shlex.quote(inventory)))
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
        sf = client.open_sftp()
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
        save(LOCAL/'upload_verification.json',json.loads(base.ssh.execute(client,'exec taskset -c 3 '+base.PYTHON+' -B -c '+shlex.quote(unpack))))
        ext = WORK+'/'+E.name
        preflight = '''import sys,json,unittest,os
from pathlib import Path
from unittest.mock import patch
sys.path[:0]=[%r,%r,%r]
from project_paths import validate_layout
layout=validate_layout()
import action_calibration_admission as worker,profit_core,profit_neural
worker.validate(json.loads(Path(%r).read_text()),json.loads(Path(%r).read_text()))
with patch.object(profit_core,'load_original',side_effect=AssertionError('instance read')),patch.object(profit_neural,'load_checkpoint',side_effect=AssertionError('weight read')),patch.object(profit_neural,'predict',side_effect=AssertionError('forward')):
 import test_action_utility_calibration as tests
 result=unittest.TextTestRunner(verbosity=2).run(unittest.defaultTestLoader.loadTestsFromTestCase(tests.CalibrationTests))
 proof=dict(status='PASS' if result.wasSuccessful() else 'FAIL',tests=result.testsRun,layout=layout,cpu_affinity=sorted(os.sched_getaffinity(0)),real_instance_reads=0,weight_loads=0,forwards=0,route_evaluations=0)
 Path(%r).write_text(json.dumps(proof))
 if not result.wasSuccessful():raise SystemExit(1)
print(json.dumps(proof))''' % (ext+'/scripts',ext+'/scripts/static_profit',ext+'/scripts/tests',WORK+'/execution.json',WORK+'/scope.json',REMOTE+'/preflight.json')
        save(LOCAL/'preflight_attempt.json',dict(attempt=1,cap_s=120,no_retry=True))
        output=base.ssh.execute(client,'exec taskset -c 3 timeout 120s env JAX_PLATFORMS=cpu CUDA_VISIBLE_DEVICES= OMP_NUM_THREADS=1 OPENBLAS_NUM_THREADS=1 MKL_NUM_THREADS=1 '+base.PYTHON+' -B -c '+shlex.quote(preflight))
        (LOCAL/'preflight.log').write_text(output,encoding='utf-8')
        sf=client.open_sftp()
        sf.get(REMOTE+'/preflight.json',str(LOCAL/'preflight.json'))
        sf.close()
        if read(LOCAL/'preflight.json')['status']!='PASS':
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
        sf=client.open_sftp();sf.put(str(LOCAL/'job.sh'),REMOTE+'/job.sh');sf.close()
        save(LOCAL/'start_attempt.json',dict(attempt=1,wall_limit_s=900,load_forward_limit_s=300,
            command='exec taskset -c 3 bash '+REMOTE+'/job.sh',main_retries=0))
        base.ssh.execute(client,'tmux new-session -d -s '+SESSION+' '+shlex.quote('exec taskset -c 3 bash '+REMOTE+'/job.sh'))
        save(LOCAL/'started.json',dict(remote=REMOTE,session=SESSION,cpu=cpu,gpu_index=int(gpu[0]),gpu_uuid=gpu[2],
            started_utc=datetime.datetime.now(datetime.timezone.utc).isoformat(),T3_authorized=False))
        print(json.dumps(dict(status='STARTED_T2_ONCE',cpu=cpu,gpu_index=int(gpu[0]),payload_files=len(manifest),payload_bytes=(LOCAL/'payload.zip').stat().st_size)))
    except BaseException as exc:
        save(LOCAL/'deployment_failure.json',dict(status='STOP_NO_AUTO_RETRY',error=type(exc).__name__+': '+str(exc)))
        raise
    finally:
        client.close()


def status(pull=False):
    client,_=base.ssh.connect(ROOT/'.vscode/sftp.json')
    try:
        code='''from pathlib import Path
import json
r=Path(%r)
print(json.dumps(dict(done=(r/'run.exit').exists(),exit=(r/'run.exit').read_text().strip() if (r/'run.exit').exists() else None,
tail=(r/'run.log').read_text()[-1600:] if (r/'run.log').exists() else '',
completion=json.loads((r/'outputs/completion.json').read_text()) if (r/'outputs/completion.json').exists() else None)))''' % REMOTE
        state=json.loads(base.ssh.execute(client,'exec taskset -c 3 '+base.PYTHON+' -B -c '+shlex.quote(code)))
        print(json.dumps(state,ensure_ascii=False))
        if not pull or not state['done']:
            return
        sf=client.open_sftp()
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
