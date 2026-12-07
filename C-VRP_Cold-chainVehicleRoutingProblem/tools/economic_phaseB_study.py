"""One-shot deployment and recovery of the authorized 48-cell phaseB study."""
import argparse
import datetime
import hashlib
import json
from pathlib import Path
import shlex
import zipfile

import static_profit_remote as base

E, ROOT = base.EXT, base.ROOT
PREP = ROOT / 'research/paper_preparation_20261023/economic_shortlist_phaseB_prepared_20261024'
O = E / 'results/static_delivery/economic_shortlist_phaseB_20261024/b01'
REMOTE = '/home/hzeng/project/MASKCO-Main/C-VRP_Cold-chainVehicleRoutingProblem/research/economic_shortlist_phaseB_20261024/b01'
WORK = REMOTE + '/workspace'
SESSION = 'maskco_economic_phaseB_b01'


def read(path):
    return json.loads(path.read_text(encoding='utf-8'))


def sha(path):
    return hashlib.sha256(path.read_bytes()).hexdigest()


def save(path, data):
    with path.open('x', encoding='utf-8') as f:
        json.dump(data, f, ensure_ascii=False, indent=2)


def execute():
    O.mkdir(parents=True, exist_ok=False)
    save(O / 'authorization.json', dict(status='AUTHORIZED_PHASE_B_ONCE',
        authorized_utc=datetime.datetime.now(datetime.timezone.utc).isoformat(),
        authority='direct user approval of prepared48 cells and9000 seconds, necessary upload and one preflight/start',
        prepared_package=str(PREP.relative_to(ROOT)), cells=48, outer_s=9000,
        main_budget_unchanged=[16, 5, 4, 4], validation_added=0, training_updates=0,
        retries=0, periodic_monitor='PAUSED', formal_test=False))
    assert read(PREP / 'TEST_RESULTS.json')['status'] == 'PASS'
    client, settings = base.ssh.connect(ROOT / '.vscode/sftp.json')
    try:
        # Device inventory selects identities only. Capacity admission occurs once in the frozen worker.
        inventory_code = '''import os,json,subprocess,psutil,shutil
x=dict(affinity=sorted(os.sched_getaffinity(0)),cpu_percent=psutil.cpu_percent(interval=.5,percpu=True),
 available_ram_gib=psutil.virtual_memory().available/2**30,disk_gib=shutil.disk_usage(%r).free/2**30)
x['gpu']=subprocess.run(['nvidia-smi','--query-gpu=index,name,uuid,memory.total,memory.free,utilization.gpu','--format=csv,noheader,nounits'],capture_output=True,text=True,check=True).stdout
print(json.dumps(x))''' % settings['remotePath']
        inventory = json.loads(base.ssh.execute(client, base.PYTHON + ' -B -c ' + shlex.quote(inventory_code)))
        save(O / 'selection_inventory.json', inventory)
        gpus = [row.split(', ') for row in inventory['gpu'].splitlines() if '5090' in row]
        cpu = min((i for i in inventory['affinity'] if i < 92), key=lambda i: inventory['cpu_percent'][i])
        gpu = max(gpus, key=lambda row: float(row[4]))
        plan = read(PREP / 'EXECUTION_DRAFT.json')
        scope = read(PREP / 'SCOPE_DRAFT.json')
        plan.update(status='AUTHORIZED_PHASE_B_ONCE', execution_authorized=True,
                    budget_registered=True, launch_authorized=True, upload_authorized=True,
                    source_registration='isolated train-only phaseB48; no base validation entry',
                    registered_utc=datetime.datetime.now(datetime.timezone.utc).isoformat())
        plan['runtime'].update(logical_cpu=cpu, gpu_index=int(gpu[0]), gpu_uuid=gpu[2])
        scope.update(status='ACTIVE_ACCESS_POLICY', execution_authorized=True, scope_id='economic-shortlist-phaseB-four-train-b01')
        assert len(plan['cells']) == 48 and plan['main_budget_unchanged'] == [16, 5, 4, 4]
        save(O / 'execution.json', plan)
        save(O / 'scope.json', scope)
        save(O / 'budget_admission.json', dict(study='economic_shortlist_phaseB_b01',
             train_mechanism_units=48, outer_seconds=9000, new_validation_configurations=0,
             base_before=[16,5,4,4], base_after=[16,5,4,4], retries=0,
             scope='separate authorization; not repeat03 or108-cell allocation'))

        names = ['scripts/project_paths.py', 'scripts/static_profit/economic_shortlist_phaseB.py',
                 'scripts/static_profit/economic_shortlist_phaseA.py', 'scripts/static_profit/profit_core.py',
                 'scripts/static_profit/profit_neural.py', 'scripts/static_profit/experiment_scope.py',
                 'scripts/tests/test_economic_shortlist_phaseB.py', 'tools/preflight_publication_model_v1.py',
                 'comparisons/static_coldchain/adapters/publication_model_v1.py',
                 'comparisons/static_coldchain/adapters/publication_model_v1_strict.py',
                 'configs/static_delivery/publication_model_v1.json',
                 'results/static_delivery/publication_protocol_v1_preflight_20261021/geometry_folds.json',
                 'results/static_delivery/publication_protocol_v1_scientific_freeze_20261021/FREEZE_LOCK.json']
        files = [E / n for n in names]
        files += list((ROOT / 'MASKCO_code').rglob('*.py'))
        config = read(E / 'configs/static_delivery/publication_model_v1.json')
        raw = E / config['dataset']['root']
        for case in ('r101','r201','rc101','rc201'):
            files.append(next(p for p in raw.glob('*.txt') if p.stem.lower() == case))
        files += [ROOT / 'research/paper_preparation_20261023/economic_shortlist_phaseB_plan_20261024/MATRIX_DRAFT.json']
        manifest = {p.relative_to(ROOT).as_posix(): sha(p) for p in files}
        manifest['execution.json'] = sha(O / 'execution.json')
        manifest['scope.json'] = sha(O / 'scope.json')
        save(O / 'payload_manifest.json', manifest)
        with zipfile.ZipFile(O / 'payload.zip', 'x', zipfile.ZIP_DEFLATED) as z:
            for name in manifest:
                z.write(O / name if name in ('execution.json','scope.json') else ROOT / name, name)
            z.write(O / 'payload_manifest.json', 'payload_manifest.json')
        save(O / 'payload_identity.json', dict(files=len(manifest), sha256=sha(O / 'payload.zip'),
             bytes=(O / 'payload.zip').stat().st_size, manifest=manifest,
             original_instances=['r101','r201','rc101','rc201'], teacher_pools_uploaded=False,
             checkpoints_uploaded=False, credentials_uploaded=False, gpu=gpu, cpu=cpu))
        sf = client.open_sftp()
        try:
            try:
                sf.lstat(REMOTE)
            except FileNotFoundError:
                base.ssh.parents(sf, REMOTE)
            else:
                raise ValueError('phaseB namespace already exists; no retry/overwrite')
            sf.put(str(O / 'payload.zip'), REMOTE + '/payload.zip')
        finally:
            sf.close()
        ext = WORK + '/' + E.name
        unpack = '''from pathlib import Path
import zipfile,hashlib,json
r=Path(%r);assert hashlib.sha256((r/'payload.zip').read_bytes()).hexdigest()==%r
w=r/'workspace';w.mkdir();zipfile.ZipFile(r/'payload.zip').extractall(w)
m=json.loads((w/'payload_manifest.json').read_text());assert all(hashlib.sha256((w/n).read_bytes()).hexdigest()==h for n,h in m.items())
print(json.dumps(dict(verified_files=len(m))))''' % (REMOTE, sha(O / 'payload.zip'))
        result = base.ssh.execute(client, 'exec taskset -c ' + str(cpu) + ' ' + base.PYTHON + ' -B -c ' + shlex.quote(unpack))
        save(O / 'upload_verification.json', json.loads(result))
        preflight = '''import sys,json,unittest,os
from pathlib import Path
from unittest.mock import patch
sys.path[:0]=[%r,%r,%r]
from project_paths import validate_layout
layout=validate_layout()
import economic_shortlist_phaseB as worker,profit_core,profit_neural,experiment_scope
plan=json.loads(Path(%r).read_text());scope=json.loads(Path(%r).read_text())
worker.validate_execution(plan,scope)
with patch.object(profit_core,'load_original',side_effect=AssertionError('preflight instance read forbidden')) as raw,patch.object(profit_neural,'load_checkpoint',side_effect=AssertionError('preflight weight load forbidden')) as weights,patch.object(profit_neural,'predict',side_effect=AssertionError('preflight forward forbidden')) as forward:
 import test_economic_shortlist_phaseB
 r=unittest.TextTestRunner(verbosity=2).run(unittest.defaultTestLoader.loadTestsFromTestCase(test_economic_shortlist_phaseB.PhaseBTests))
 assert raw.call_count==weights.call_count==forward.call_count==0
 proof=dict(status='PASS' if r.wasSuccessful() else 'FAIL',tests=r.testsRun,failures=len(r.failures),errors=len(r.errors),layout=layout,cpu_affinity=sorted(os.sched_getaffinity(0)),instance_reads=0,weight_loads=0,forwards=0,searches=0)
 Path(%r).write_text(json.dumps(proof))
 if not r.wasSuccessful():raise SystemExit(1)
print(json.dumps(proof))''' % (ext+'/scripts', ext+'/scripts/static_profit', ext+'/scripts/tests', WORK+'/execution.json', WORK+'/scope.json', REMOTE+'/preflight.json')
        save(O / 'preflight_attempt.json', dict(attempt=1, cap_s=120, no_auto_retry=True))
        command = ('exec taskset -c ' + str(cpu) + ' timeout 120s env JAX_PLATFORMS=cpu CUDA_VISIBLE_DEVICES= '
                   'OMP_NUM_THREADS=1 OPENBLAS_NUM_THREADS=1 MKL_NUM_THREADS=1 ' + base.PYTHON + ' -B -c ' + shlex.quote(preflight))
        output = base.ssh.execute(client, command)
        (O / 'preflight.log').write_text(output, encoding='utf-8')
        sf = client.open_sftp()
        sf.get(REMOTE+'/preflight.json', str(O/'preflight.json'))
        sf.close()
        assert read(O/'preflight.json')['status'] == 'PASS'

        worker = [base.PYTHON, '-B', ext+'/scripts/static_profit/economic_shortlist_phaseB.py',
                  '--execution', WORK+'/execution.json', '--scope', WORK+'/scope.json', '--out', REMOTE+'/outputs']
        collect = '''from pathlib import Path
import json,hashlib
r=Path(%r);m={p.relative_to(r).as_posix():hashlib.sha256(p.read_bytes()).hexdigest() for p in (r/'outputs').rglob('*') if p.is_file()}
(r/'output_manifest.json').write_text(json.dumps(m))''' % REMOTE
        job = ['#!/bin/bash','set -u','ulimit -c 0','unset STATIC_PROFIT_SCOPE_FILE',
               'export OMP_NUM_THREADS=1 OPENBLAS_NUM_THREADS=1 MKL_NUM_THREADS=1 NUMEXPR_NUM_THREADS=1',
               'export XLA_FLAGS=--xla_gpu_autotune_level=4', 'cd '+shlex.quote(WORK),
               'date -u +%FT%TZ > '+REMOTE+'/started_utc.txt',
               'timeout --signal=TERM --kill-after=10s 9000s '+shlex.join(worker)+' > '+REMOTE+'/run.log 2>&1',
               'code=$?', 'printf "%s\\n" "$code" > '+REMOTE+'/process.exit.original',
               'date -u +%FT%TZ > '+REMOTE+'/finished_utc.txt',
               base.PYTHON+' -B -c '+shlex.quote(collect),
               'printf "%s\\n" "$code" > '+REMOTE+'/run.exit', 'exit "$code"','']
        (O/'job.sh').write_bytes(('\n'.join(job)).encode())
        sf = client.open_sftp()
        sf.put(str(O/'job.sh'), REMOTE+'/job.sh')
        sf.close()
        guard = base.ssh.execute(client,'tmux has-session -t '+SESSION+' 2>/dev/null; echo $?').strip()
        if guard == '0':
            raise ValueError('owned phaseB tmux already exists')
        launch = 'exec taskset -c '+str(cpu)+' bash '+shlex.quote(REMOTE+'/job.sh')
        save(O/'start_attempt.json',dict(attempt=1,command=launch,CPU=cpu,gpu=gpu,cap_s=9000,
                                        sole_capacity_admission='prepared worker before weight load; no resource queue'))
        base.ssh.execute(client,'tmux new-session -d -s '+SESSION+' '+shlex.quote(launch))
        save(O/'started.json',dict(remote=REMOTE,session=SESSION,cpu=cpu,gpu_index=int(gpu[0]),gpu_uuid=gpu[2],
                                   worker=worker,started_utc=datetime.datetime.now(datetime.timezone.utc).isoformat(),
                                   main_retries=0,outer_seconds=9000))
        print(json.dumps(dict(status='STARTED_ONCE_AWAIT_WORKER_ADMISSION', cpu=cpu,gpu_index=int(gpu[0]),gpu_uuid=gpu[2],files=len(manifest),payload_bytes=(O/'payload.zip').stat().st_size)))
    except BaseException as exc:
        save(O/'deployment_failure.json',dict(status='STOP_NO_AUTOMATIC_RETRY',error=type(exc).__name__+': '+str(exc)))
        raise
    finally:
        client.close()


def status(pull=False):
    started = read(O/'started.json')
    client,_ = base.ssh.connect(ROOT/'.vscode/sftp.json')
    try:
        code = '''from pathlib import Path
import json
r=Path(%r);out=r/'outputs';completed=list((out/'cells').glob('*.json'))
print(json.dumps(dict(done=(r/'run.exit').exists(),exit=(r/'run.exit').read_text().strip() if (r/'run.exit').exists() else None,
 cells_saved=len(completed),tail=(r/'run.log').read_text()[-2200:] if (r/'run.log').exists() else '',
 admission=json.loads((out/'resource_admission.json').read_text()) if (out/'resource_admission.json').exists() else None,
 completion=json.loads((out/'completion.json').read_text()) if (out/'completion.json').exists() else None)))''' % REMOTE
        state=json.loads(base.ssh.execute(client,'exec taskset -c '+str(started['cpu'])+' '+base.PYTHON+' -B -c '+shlex.quote(code)))
        print(json.dumps(state,ensure_ascii=False))
        if not pull or not state['done']:
            return
        sf=client.open_sftp()
        try:
            for name in ('run.log','run.exit','process.exit.original','started_utc.txt','finished_utc.txt','output_manifest.json'):
                sf.get(REMOTE+'/'+name,str(O/name))
            manifest=read(O/'output_manifest.json')
            for name,h in manifest.items():
                path=O/name;path.parent.mkdir(parents=True,exist_ok=True)
                if not path.exists():
                    sf.get(REMOTE+'/'+name,str(path))
                if sha(path)!=h:
                    raise ValueError('download SHA mismatch: '+name)
        finally:
            sf.close()
        save(O/'download_verification.json',dict(status='PASS_SHA',files=len(manifest),exit_code=int(state['exit'])))
    finally:
        client.close()


if __name__ == '__main__':
    parser=argparse.ArgumentParser()
    parser.add_argument('action',choices=['execute','status','pull'])
    action=parser.parse_args().action
    {'execute':execute,'status':status,'pull':lambda:status(True)}[action]()
