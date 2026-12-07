"""Single independent vectorized-v2 deployment and read-only result retrieval."""
import argparse
import datetime
import json
from pathlib import Path
import shlex
import subprocess
import sys
import time
import traceback
import zipfile

import action_calibration_t2_resume as transport

E, ROOT, base = transport.E, transport.ROOT, transport.base
LOCAL = E / 'results/static_delivery/action_utility_calibration_20261024/t3_vectorized_v2_01'
REMOTE = '/home/hzeng/project/MASKCO-Main/C-VRP_Cold-chainVehicleRoutingProblem/research/action_utility_calibration_20261024/t3_vectorized_v2_01'
WORK = REMOTE + '/workspace'
SESSION = 'maskco_action_calibration_vectorized_v2_01'
for name, value in (('LOCAL', LOCAL), ('REMOTE', REMOTE), ('WORK', WORK), ('SESSION', SESSION)):
    setattr(transport, name, value)
read, save, sha = transport.read, transport.save, transport.sha


def execute():
    LOCAL.mkdir(parents=True, exist_ok=False)
    save(LOCAL/'authorization.json', dict(id='MASKCO_ACTION_CALIBRATION_VECTORIZED_V2_ONCE_20261024',
        authorization='DIRECT_USER_APPROVED_ONCE', search_cells=64, total_s=13500,
        training_updates=0, fits=0, validation_added=0, budget_before=[16,5,4,4],
        budget_after=[16,5,4,4], monitor='PAUSED', automatic_retries=0,
        observed_t3_01_partial_results=True, reuse_old_results=False,
        UTC=datetime.datetime.now(datetime.timezone.utc).isoformat()))
    client = None
    try:
        # This explicit test file uses only mock states, fake oracles and abstract IDs.
        tests = [E/'scripts/tests'/n for n in ('test_action_calibration_vectorized.py','test_action_calibration_quota_v2.py')]
        for test in tests:
            run = subprocess.run([sys.executable, '-B', str(test), '-v'], capture_output=True, text=True, timeout=60)
            with (LOCAL/'interface_tests.log').open('a',encoding='utf-8') as log:
                log.write(run.stdout+run.stderr)
            if run.returncode:
                save(LOCAL/'interface_tests.json',dict(status='FAIL',file=test.name,retry=False))
                raise RuntimeError('data-free interface tests failed')
        save(LOCAL/'interface_tests.json',dict(status='PASS',tests=28,
            explicit_whitelist=[str(t.relative_to(ROOT)) for t in tests],real_instance_reads=0,
            checkpoint_loads=0,forwards=0,searches=0,actual_route_oracle_calls=0))
        sys.path.insert(0, str(E/'scripts/static_profit'))
        from action_calibration_search import matrix, models_by_target
        source = E/'results/static_delivery/action_utility_calibration_20261024/t2_02'
        inherited = read(source/'archive_manifest.json')
        parameters = source/'outputs/parameters.json'
        if sha(parameters) != inherited['outputs/parameters.json']:
            raise ValueError('sealed t2_02 parameters changed')
        models_by_target(read(parameters))
        prior = read(source/'execution.json')
        policy = read(source/'scope.json')
        draft=read(ROOT/'research/paper_preparation_20261023/action_calibration_vectorized_revision_20261024/执行申请_DRAFT.json')
        if draft['prospective_full_matrix']!=matrix():raise ValueError('approved matrix order changed')
        plan = dict(authorization='AUTHORIZED_VECTORIZED_V2_T3_T4_ONCE', cells=matrix(), checkpoint=prior['checkpoint'],
            parameters_path=WORK+'/parameters.json', parameters_sha256=sha(parameters),
            warmup_context=prior['contexts'][0],
            runtime=dict(cpu=3,gpu_index=None,gpu_uuid=None),
            budgets=dict(total_seconds=13500,load_JIT_warmup_seconds=300,warmup_forwards=1,
                search_forwards=59999,online_route_requests=90000000,per_cell_route_requests=3000000,
                all_route_requests=92000000,cell_closing_reserve=200,all_closing_reserve=12800,
                post_requests=1600000,post_states=8000,independent_routes=800000,post_seconds=1200),
            base_budget_unchanged=[16,5,4,4], validation_added=0, retries=0,
            inference='compiled/highest/vectorized/remove10/top8/no-fallback',
            ranking_cost_gate='wall60 unit mean feature-summary plus scoring/sorting C <= 1.25 * B',
            order='case/seed blocks; AB/BA regimes; cyclic B,C,N,A by case/seed/regime block',
            required_audit='all initial/incumbent/final states plus all fixed32 complete candidates',
            original_repair_and_loop='profit_search.repair; timed_search.guided_search',
            observed_t3_01_partial_results=True,reuse_old_scores=False,
            changes='vectorized fixed five features; prepared fixed parameters; reserved closing requests and durable failure records')
        policy.update(scope_id='action-calibration-vectorized-v2-four-train-once',
                      operations=['initialize','infer','search','warmup'])
        (LOCAL/'parameters.json').write_bytes(parameters.read_bytes())
        save(LOCAL/'T2_inheritance.json', dict(source=str(source.relative_to(ROOT)),
            parameters_sha256=sha(parameters), inherited_models=12, fits_rerun=0,
            checkpoint='f0_r0/seed2000/final1440', target_mapping=read(parameters)['target_mapping']))
        client, _ = transport.connect(ROOT/'.vscode/sftp.json')
        inventory = '''import os,json,subprocess,psutil
print(json.dumps(dict(affinity=sorted(os.sched_getaffinity(0)),cpu_percent=psutil.cpu_percent(interval=.5,percpu=True),
gpu=subprocess.run(['nvidia-smi','--query-gpu=index,name,uuid,memory.free,utilization.gpu','--format=csv,noheader,nounits'],capture_output=True,text=True,check=True).stdout)))'''
        selected = json.loads(transport.remote_exec(client, 'exec taskset -c 3 '+base.PYTHON+' -B -c '+shlex.quote(inventory)))
        save(LOCAL/'selection_inventory.json', selected)
        gpu = max((line.split(', ') for line in selected['gpu'].splitlines() if '5090' in line), key=lambda x:float(x[3]))
        plan['runtime'].update(gpu_index=int(gpu[0]),gpu_uuid=gpu[2])
        save(LOCAL/'execution.json',plan)
        save(LOCAL/'scope.json',policy)
        names = ['scripts/project_paths.py','scripts/static_profit/action_calibration_search.py',
            'scripts/static_profit/action_calibration_vectorized.py','scripts/static_profit/action_calibration_quota_v2.py',
            'scripts/static_profit/action_calibration_mechanism_v2.py',
            'scripts/tests/test_action_calibration_vectorized.py','scripts/tests/test_action_calibration_quota_v2.py',
            'scripts/static_profit/action_utility_calibration.py','scripts/static_profit/profit_core.py',
            'scripts/static_profit/profit_search.py','scripts/static_profit/timed_search.py',
            'scripts/static_profit/profit_neural.py','scripts/static_profit/experiment_scope.py',
            'scripts/static_profit/economic_shortlist_phaseA.py','scripts/static_profit/economic_shortlist_phaseB.py',
            'tools/preflight_publication_model_v1.py',
            'comparisons/static_coldchain/adapters/publication_model_v1.py',
            'comparisons/static_coldchain/adapters/publication_model_v1_strict.py',
            'configs/static_delivery/publication_model_v1.json',
            'results/static_delivery/publication_protocol_v1_preflight_20261021/geometry_folds.json',
            'results/static_delivery/publication_protocol_v1_scientific_freeze_20261021/FREEZE_LOCK.json']
        files = [E/n for n in names] + list((ROOT/'MASKCO_code').rglob('*.py'))
        config = read(E/'configs/static_delivery/publication_model_v1.json')
        for case in ('r101','r201','rc101','rc201'):
            files.append(next(p for p in (E/config['dataset']['root']).glob('*.txt') if p.stem.lower()==case))
        manifest = {p.relative_to(ROOT).as_posix():sha(p) for p in files}
        manifest.update({name:sha(LOCAL/name) for name in ('execution.json','scope.json','parameters.json')})
        save(LOCAL/'payload_manifest.json',manifest)
        with zipfile.ZipFile(LOCAL/'payload.zip','x',zipfile.ZIP_DEFLATED) as archive:
            for name in manifest:
                archive.write(LOCAL/name if name in ('execution.json','scope.json','parameters.json') else ROOT/name,name)
            archive.write(LOCAL/'payload_manifest.json','payload_manifest.json')
        save(LOCAL/'payload_identity.json',dict(files=len(manifest),bytes=(LOCAL/'payload.zip').stat().st_size,
            sha256=sha(LOCAL/'payload.zip'),contains_credentials=False,contains_weights=False,
            original_train_instances=['r101','r201','rc101','rc201'], teacher_pools_uploaded=0))
        sf=transport.open_sftp(client)
        try:
            try:sf.lstat(REMOTE)
            except FileNotFoundError:base.ssh.parents(sf,REMOTE)
            else:raise ValueError('T3 namespace exists; no duplicate deployment or start')
            sf.put(str(LOCAL/'payload.zip'),REMOTE+'/payload.zip')
        finally:sf.close()
        unpack='''from pathlib import Path
import hashlib,zipfile,json
r=Path(%r);assert hashlib.sha256((r/'payload.zip').read_bytes()).hexdigest()==%r
w=r/'workspace';w.mkdir();zipfile.ZipFile(r/'payload.zip').extractall(w)
m=json.loads((w/'payload_manifest.json').read_text());assert all(hashlib.sha256((w/n).read_bytes()).hexdigest()==h for n,h in m.items())
print(json.dumps(dict(status='PASS_SHA',files=len(m))))''' % (REMOTE,sha(LOCAL/'payload.zip'))
        save(LOCAL/'upload_verification.json', json.loads(transport.remote_exec(client,
            'exec taskset -c 3 '+base.PYTHON+' -B -c '+shlex.quote(unpack))))
        ext=WORK+'/'+E.name
        preflight='''import sys,json,os,unittest,importlib.util
from pathlib import Path
from unittest.mock import patch
sys.path[:0]=[%r,%r]
from project_paths import validate_layout
layout=validate_layout()
import action_calibration_mechanism_v2 as worker,profit_core,profit_neural
with patch.object(profit_core,'load_original',side_effect=AssertionError('raw instance read')) as raw,patch.object(profit_neural,'load_checkpoint',side_effect=AssertionError('weights read')) as weights,patch.object(profit_neural,'predict',side_effect=AssertionError('forward')) as forward,patch.object(profit_core.PublicationModel,'route',side_effect=AssertionError('real oracle')) as oracle:
 worker.validate(json.loads(Path(%r).read_text()),json.loads(Path(%r).read_text()))
 count=0
 for path,cls in %r:
  spec=importlib.util.spec_from_file_location('explicit_'+cls,path);m=importlib.util.module_from_spec(spec);spec.loader.exec_module(m)
  suite=unittest.defaultTestLoader.loadTestsFromTestCase(getattr(m,cls))
  result=unittest.TextTestRunner(verbosity=2).run(suite)
  assert result.wasSuccessful()
  count+=result.testsRun
 assert count==28 and raw.call_count==weights.call_count==forward.call_count==oracle.call_count==0
 proof=dict(status='PASS_DATA_FREE_PREFLIGHT',tests=count,layout=layout,cpu_affinity=sorted(os.sched_getaffinity(0)),real_instance_reads=0,weight_loads=0,forwards=0,real_searches=0,real_route_evaluations=0)
 Path(%r).write_text(json.dumps(proof))
print(json.dumps(proof))''' % (ext+'/scripts',ext+'/scripts/static_profit',WORK+'/execution.json',WORK+'/scope.json',
        [(ext+'/scripts/tests/test_action_calibration_vectorized.py','VectorizedTests'),
         (ext+'/scripts/tests/test_action_calibration_quota_v2.py','QuotaTests')],REMOTE+'/preflight.json')
        save(LOCAL/'preflight_attempt.json',dict(attempt=1,cap_s=120,retries=0))
        log=transport.remote_exec(client,'exec taskset -c 3 timeout 120s env JAX_PLATFORMS=cpu CUDA_VISIBLE_DEVICES= OMP_NUM_THREADS=1 OPENBLAS_NUM_THREADS=1 MKL_NUM_THREADS=1 '+base.PYTHON+' -B -c '+shlex.quote(preflight))
        (LOCAL/'preflight.log').write_text(log,encoding='utf-8')
        sf=transport.open_sftp(client);sf.get(REMOTE+'/preflight.json',str(LOCAL/'preflight.json'));sf.close()
        if read(LOCAL/'preflight.json')['status']!='PASS_DATA_FREE_PREFLIGHT':raise ValueError('remote preflight failed')
        worker=[base.PYTHON,'-B',ext+'/scripts/static_profit/action_calibration_mechanism_v2.py',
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
            'timeout --kill-after=5s 13500s '+' '.join(shlex.quote(x) for x in worker)+' > '+REMOTE+'/run.log 2>&1',
            'rc=$?','echo "$rc" > '+REMOTE+'/process.exit.original','echo "$rc" > '+REMOTE+'/run.exit',
            'date -u +%Y-%m-%dT%H:%M:%SZ > '+REMOTE+'/finished_utc.txt',
            base.PYTHON+' -B -c '+shlex.quote(collect),'exit "$rc"']
        (LOCAL/'job.sh').write_text('\n'.join(job)+'\n',encoding='utf-8',newline='\n')
        sf=transport.open_sftp(client);sf.put(str(LOCAL/'job.sh'),REMOTE+'/job.sh');sf.close()
        save(LOCAL/'start_attempt.json',dict(attempt=1,total_s=13500,retries=0,
            command='exec taskset -c 3 bash '+REMOTE+'/job.sh'))
        transport.remote_exec(client,'tmux new-session -d -s '+SESSION+' '+shlex.quote('exec taskset -c 3 bash '+REMOTE+'/job.sh'))
        save(LOCAL/'started.json',dict(remote=REMOTE,session=SESSION,cpu=3,gpu_index=int(gpu[0]),gpu_uuid=gpu[2],
            utc=datetime.datetime.now(datetime.timezone.utc).isoformat(),once=True))
        print(json.dumps(dict(status='STARTED_VECTORIZED_V2_ONCE',cells=64,payload_files=len(manifest),gpu_index=int(gpu[0]),cpu=3)))
    except BaseException as exc:
        (LOCAL/'deployment_trace.log').write_text(traceback.format_exc(),encoding='utf-8')
        if (LOCAL/'start_attempt.json').exists() and not (LOCAL/'started.json').exists():
            save(LOCAL/'start_ack_uncertain.json',dict(error=str(exc),second_start_forbidden=True))
            if client is not None:client.close()
            try:
                state=transport.start_confirmation()
                if state['started'] or state['done'] or state['tmux_present']:
                    save(LOCAL/'started.json',dict(remote=REMOTE,acknowledgment='READ_ONLY_CONFIRMED'))
                    print('STARTED_READ_ONLY_CONFIRMED');return
            except BaseException as error:
                save(LOCAL/'confirmation_failure.json',dict(error=str(error)))
        save(LOCAL/'deployment_failure.json',dict(status='NOT_COMPLETE',error=type(exc).__name__+': '+str(exc),retry=False))
        raise
    finally:
        if client is not None:client.close()


if __name__=='__main__':
    parser=argparse.ArgumentParser()
    parser.add_argument('action',choices=['execute','status','pull'])
    action=parser.parse_args().action
    {'execute':execute,'status':transport.status,'pull':lambda:transport.status(True)}[action]()
