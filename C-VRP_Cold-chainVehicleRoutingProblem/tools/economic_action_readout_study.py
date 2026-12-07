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
LOCAL = E / 'results/static_delivery/economic_action_readout_20261025/run01'
REMOTE = '/home/hzeng/project/MASKCO-Main/C-VRP_Cold-chainVehicleRoutingProblem/research/economic_action_readout_20261025/run01'
WORK = REMOTE + '/workspace'
SESSION = 'maskco_economic_action_readout_20261025_run01'
PREPARED = ROOT / 'research/paper_preparation_20261023/economic_action_readout_prepared_20261025'
for name, value in (('LOCAL', LOCAL), ('REMOTE', REMOTE), ('WORK', WORK), ('SESSION', SESSION)):
    setattr(transport, name, value)
read, sha = transport.read, transport.sha


def save(path, value):
    with Path(path).open('x', encoding='utf-8') as stream:
        json.dump(value, stream, ensure_ascii=False, indent=2, allow_nan=False)


def prepare():
    if (LOCAL / 'authorization.json').exists():
        raise ValueError('run01 already prepared; no duplicate registration')
    LOCAL.mkdir(parents=True, exist_ok=True)
    tests = read(LOCAL / 'integration_tests.json')
    if tests['status'] != 'PASS' or tests['tests'] != 6:
        raise ValueError('new integration contracts must pass first')
    p0 = read(PREPARED / 'datafree_run01/tests.json')
    if p0['status'] != 'PASS_P0_DATAFREE_ONLY' or p0['pure_tensor_interface_tests'] != 16:
        raise ValueError('P0 preparation record missing')
    plan = read(PREPARED / 'recipe_and_request_DRAFT.json')
    plan.update(status='AUTHORIZED_ONCE', authorization='AUTHORIZED_ECONOMIC_READOUT_P1_CONDITIONAL_P2_ONCE',
        execution_authorized=True, P1_authorized=True, P2_authorized=True,
        P2_requires_all_P1_gates=True, budget_registered=False,
        runtime=dict(cpu=3, gpu_index=None, gpu_uuid=None))
    source = ROOT / 'research/paper_preparation_20261023/economic_shortlist_diagnostic_20261024'
    plan['contexts'] = read(source / 'plan.json')['contexts']
    positions = source / 'outputs/positions.csv'
    if sha(positions) != read(source / 'output_manifest.json')['outputs/positions.csv']:
        raise ValueError('archived action labels changed')
    plan['positions_path'] = WORK + '/' + positions.relative_to(ROOT).as_posix()
    matrix=[]
    with (PREPARED / 'matrix64_DRAFT.csv').open(encoding='utf-8-sig', newline='') as stream:
        for row in csv.DictReader(stream):
            fixed = row['regime'] == 'fixed32'
            matrix.append(dict(id=row['cell_id'], case=row['case'], seed=int(row['search_seed']),
                regime=row['regime'], arm=row['arm'], block=int(row['block']),
                seconds=180 if fixed else 60, iterations=32 if fixed else 1000000))
    plan['cells'], plan['locked_matrix_order'] = matrix, [r['id'] for r in matrix]
    prior = read(E / 'results/static_delivery/action_utility_calibration_20261024/t2_02/scope.json')
    policy={}
    for phase, ops in (('P1', ['infer','train']), ('P2', ['initialize','infer','search','warmup'])):
        policy[phase] = dict(prior, scope_id='economic-action-readout-run01-'+phase, operations=ops)
    save(LOCAL / 'authorization.json', dict(status='AUTHORIZED_P1_AND_CONDITIONAL_P2_ONCE',
        utc=datetime.datetime.now(datetime.timezone.utc).isoformat(), source='direct_user_approval',
        P1=dict(full_forwards=16, heads=6, updates_per_head=600), P2=dict(cells=64, conditional=True),
        monitor='PAUSED', validation_added=0, base_budget_before=[16,5,4,4], base_budget_after=[16,5,4,4],
        retries=0, target=REMOTE, optimizer_restoration=False, prior_failures_preserved=True))
    save(LOCAL / 'request_before_selection.json', plan)
    save(LOCAL / 'scope.json', policy)
    names = ['scripts/project_paths.py',
        'scripts/static_profit/economic_action_readout.py','scripts/static_profit/economic_action_readout_quota.py',
        'scripts/static_profit/economic_action_runtime.py','scripts/static_profit/economic_action_study_worker.py',
        'scripts/tests/test_economic_action_integration.py',
        'scripts/static_profit/action_utility_calibration.py','scripts/static_profit/action_calibration_search.py',
        'scripts/static_profit/action_calibration_vectorized.py','scripts/static_profit/action_calibration_quota_v2.py',
        'scripts/static_profit/action_calibration_mechanism_v2.py',
        'scripts/static_profit/profit_core.py','scripts/static_profit/profit_neural.py',
        'scripts/static_profit/profit_search.py','scripts/static_profit/timed_search.py',
        'scripts/static_profit/experiment_scope.py','scripts/static_profit/economic_shortlist_phaseA.py',
        'scripts/static_profit/economic_shortlist_phaseB.py','tools/preflight_publication_model_v1.py',
        'comparisons/static_coldchain/adapters/publication_model_v1.py',
        'comparisons/static_coldchain/adapters/publication_model_v1_strict.py',
        'configs/static_delivery/publication_model_v1.json',
        'results/static_delivery/publication_protocol_v1_preflight_20261021/geometry_folds.json',
        'results/static_delivery/publication_protocol_v1_scientific_freeze_20261021/FREEZE_LOCK.json']
    files = [E / name for name in names]
    for folder in ('models','modules','helpers'):
        files.extend((ROOT / 'MASKCO_code' / folder).rglob('*.py'))
    files.extend(ROOT / 'MASKCO_code' / name for name in ('training/train_cvrp.py','decoding/cvrp.py'))
    config = read(E / 'configs/static_delivery/publication_model_v1.json')
    for case in ('r101','r201','rc101','rc201'):
        files.append(next(p for p in (E / config['dataset']['root']).glob('*.txt') if p.stem.lower() == case))
    files.append(positions)
    save(LOCAL / 'source_files.json', sorted({p.relative_to(ROOT).as_posix() for p in files}))
    print(json.dumps(dict(status='PREPARED_AUTHORIZED_ONCE', project_source_files=len(set(files)), remote=REMOTE)))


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
                raise ValueError('target run01 already exists; stop without upload')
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
        save(LOCAL/'locked_commands.json', dict(local_prepare='python -B C-VRP_Cold-chainVehicleRoutingProblem/tools/economic_action_readout_study.py prepare',
            local_execute='python -B C-VRP_Cold-chainVehicleRoutingProblem/tools/economic_action_readout_study.py execute',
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
            original_train_instances=['r101','r201','rc101','rc201'], original_action_rows=20800,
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
import economic_action_study_worker as worker,profit_core,profit_neural
worker.validate(json.loads(Path(%r).read_text()),json.loads(Path(%r).read_text()))
spec=importlib.util.spec_from_file_location('readout_integration',%r);m=importlib.util.module_from_spec(spec);spec.loader.exec_module(m)
with patch.object(profit_core,'load_original',side_effect=AssertionError('raw instance read')),patch.object(profit_core.PublicationModel,'route',side_effect=AssertionError('route evaluation')):
 result=unittest.TextTestRunner(verbosity=2).run(unittest.defaultTestLoader.loadTestsFromTestCase(m.IntegrationTests))
 assert result.wasSuccessful() and result.testsRun==6
proof=dict(status='PASS_LIMITED_DATAFREE_PREFLIGHT',tests=6,layout=layout,cpu_affinity=sorted(os.sched_getaffinity(0)),real_instance_reads=0,real_weight_reads=0,complete_model_forwards=0,route_evaluations=0,P0_repeated=False)
Path(%r).write_text(json.dumps(proof));print(json.dumps(proof))''' % (ext+'/scripts',ext+'/scripts/static_profit',WORK+'/execution.json',WORK+'/scope.json',ext+'/scripts/tests/test_economic_action_integration.py',REMOTE+'/preflight.json')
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
