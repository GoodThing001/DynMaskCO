"""Register, preflight and launch the single authorized fixed-adaptation panel."""
import argparse
import copy
import datetime
import hashlib
import json
import os
from pathlib import Path
import shlex
import subprocess
import sys
import tempfile
import zipfile
import static_profit_remote as remote_base
from preference_collection_study import snapshot

E,ROOT=remote_base.EXT,remote_base.ROOT
sys.path.insert(0,str(E/'scripts/static_profit'))
O=E/'results/static_delivery/fixed_adapt_repeat_20261022'
PLAN=E/'configs/static_delivery/fixed_adapt_repeat_execution_v1.json'
REMOTE='/home/hzeng/project/MASKCO-Main/C-VRP_Cold-chainVehicleRoutingProblem/research/fixed_adapt_repeat_20261022/repeat01'
WORK=REMOTE+'/workspace';L=O/'remote/repeat01';SESSION='maskco_fixed_adapt_repeat_v1'


def read(p):return json.loads(Path(p).read_text(encoding='utf-8'))
def sha(p):return hashlib.sha256(Path(p).read_bytes()).hexdigest()
def save(p,x):
    p=Path(p);p.parent.mkdir(parents=True,exist_ok=True)
    with p.open('x',encoding='utf-8') as f:json.dump(x,f,indent=2,ensure_ascii=False,allow_nan=False)


def register():
    from fixed_repeat import root_seed,schedule
    if PLAN.exists():raise ValueError('already registered; no second panel')
    folds=read(E/'results/static_delivery/publication_protocol_v1_preflight_20261021/geometry_folds.json')['folds']
    teachers={}
    for fold in range(4):
        name=('results/static_delivery/algorithm_dev_20261021/remote/dev09/outputs/upgraded_teachers/train/teachers.json' if fold==0 else
            f'results/static_delivery/algorithm_crossfold_20261021/teachers_3080_attempt03/outputs/fold{fold}/teachers.json')
        source=E/name;rows=read(source)
        assert len(rows)==6*len(folds[fold]['train'])
        assert all(r['task']['fold']==fold and r['task']['role']=='train' for r in rows)
        assert {r['task']['case'] for r in rows}==set(folds[fold]['train'])
        teachers[str(fold)]=dict(source=name,sha256=sha(source),remote_path=WORK+'/'+source.relative_to(ROOT).as_posix(),
            tasks=[r['task'] for r in rows],count=len(rows))
    previous=E/'results/static_delivery/algorithm_crossfold_20261021/validation_configuration_registry_v4.json'
    registry=copy.deepcopy(read(previous));registry['previous_registry']=previous.relative_to(E).as_posix()
    registry['previous_sha256']=sha(previous);registry['status']='RESERVED_AUTHORIZED_FIXED_REPETITION_V1'
    registry['one_time_exceptions']={'0':{'maskco_base':3}}
    registry['original_cap']=12
    registry['authorized_accounting']='one fresh final training weight = one configuration; three locked search seeds are repetitions; no refunds; no other allowance'
    entries=[];training=[]
    for fold in range(4):
        for repeat in range(3):
            seed=root_seed(fold,repeat);ident=f'f{fold}_r{repeat}'
            spec=dict(id=ident,fold=fold,repeat=repeat,train_seed=seed,mask_seed=seed,shuffle_seed=seed+1,cases=folds[fold]['train'])
            training.append(spec);entries.append(dict(fold=fold,method='maskco_base',charge=1,configuration_id='fixed_adapt_repeat_v1_'+ident,
                train_seed=seed,steps=1440,state='RESERVED_NO_REFUND_ON_FAILURE',search_repetitions=[3000,3001,3002]))
        registry['reserved_or_spent'][str(fold)]['maskco_base']+=3
        registry['remaining'][str(fold)]['maskco_base']=(15 if fold==0 else 12)-registry['reserved_or_spent'][str(fold)]['maskco_base']
    registry['new_entries']=entries
    registry_path=O/'validation_configuration_registry_v5.json';save(registry_path,registry)
    cells=schedule(folds);assert len(cells)==705
    names=['scripts/static_profit/'+n for n in ['fixed_repeat.py','crossfold.py','run.py','training_data.py','profit_core.py',
        'profit_neural.py','profit_search.py','timed_search.py','diagnostics.py','experiment_scope.py']]
    names+=['scripts/tests/test_fixed_repeat.py','tools/fixed_repeat_study.py']
    save(PLAN,dict(protocol='FIXED-COLD-CHAIN-MASKCO-CONDITIONAL-REPEAT-v1',status='ACTIVE_ONE_SHOT_CONDITIONAL_EVALUATION',
        authorized_utc=datetime.datetime.now(datetime.timezone.utc).isoformat(),folds=folds,teachers=teachers,training=training,cells=cells,
        runtime_plan=WORK+'/'+PLAN.relative_to(ROOT).as_posix(),registry=registry_path.relative_to(E).as_posix(),registry_sha256=sha(registry_path),
        recipe=dict(variant='maskco_base',profile='maskco_256',steps=1440,mask20=True,train_precision='default',
            inference_precision='highest',remove=10,topk=8,fallback=False,repair='exact regret2 vectorized',accept='strict improvement EPS1e-7',
            loss='original customer CE',optimizer='original AdamW lr1e-4 wd1e-4 clip1'),
        condition=dict(profile='main_Product1',minimum_quality=.8,value_multiplier=1),
        runtime=dict(cpu=1,threads=1,gpu=1,serial=True,train_cap_s=1800,model_loading_cap_s=120,solve_s=60,
            unit_protection_s=75,audit_cap_s=7200,total_protection_s=84000,main_retries=0),
        primary=dict(metric='60s base minus ALNS geometry-equally-weighted mean delta U',
            aggregation=['training repeats within case/search seed','search repeats within case','cases within geometry','four geometries'],
            incomplete='NOT_COMPLETE; no missing-to-zero; complete subset secondary only'),
        resource_gates=dict(gpu='5090 with no research compute residents',minimum_free_gpu_MiB=16000,max_gpu_utilization=30,
            cpu_utilization_below=10,minimum_available_ram_GB=8,minimum_disk_GB=15,exclude_only_identified_system_desktop=True),
        source_sha256={n:sha(E/n) for n in names},formal_seeds=[],outer_test=False,monitor='PAUSED',
        m1='STOP',WM='STOP',refresh='STOP',teacher4='STOP',preference_collection='STOP_COLLECTION_V1',preference_training='NOT_TRAINED',
        GVNS='ENGINEERING_CANDIDATE_NO_MORE_ITERATION',validation_only=True,historical_geometry_visibility=True))
    PLAN.with_suffix('.sha256').write_text(sha(PLAN)+'\n',encoding='ascii')
    save(O/'execution_admission.json',dict(training_jobs=12,solves=705,base_configurations_added_each_fold=3,
        fold0=dict(previous=12,one_time_exception=3,cumulative_reserved=15,cap=15),other_methods_extra_allowance=0,
        historical_registry_preserved=previous.relative_to(E).as_posix(),original_cap=12,main_retries=0))
    print(json.dumps(dict(status='REGISTERED_ONCE',training_seeds=[r['train_seed'] for r in training],training=12,solves=705)))


def preflight_code(ext,output):
    return '''import sys,json,unittest
from pathlib import Path
sys.path.insert(0,%r);sys.path.insert(0,%r);sys.path.insert(0,%r)
from project_paths import validate_layout
validate_layout()
import profit_core,experiment_scope
from unittest.mock import patch
with patch.object(profit_core,'load_original',side_effect=AssertionError('preflight instance read forbidden')) as reader,patch.object(profit_core,'nearest_neighbour_witness',side_effect=AssertionError('preflight initializer forbidden')) as init,patch.object(experiment_scope,'artifact_json',side_effect=AssertionError('preflight artifact read forbidden')) as artifact:
 import fixed_repeat,crossfold,profit_neural
 import alns
 from alns.accept import SimulatedAnnealing
 from alns.select import RouletteWheel
 suite=unittest.defaultTestLoader.loadTestsFromName('test_fixed_repeat')
 result=unittest.TextTestRunner(verbosity=2).run(suite)
 assert reader.call_count==init.call_count==artifact.call_count==0
 record=dict(status='PASS' if result.wasSuccessful() else 'FAIL',tests=result.testsRun,failures=len(result.failures),errors=len(result.errors),original_reads=0,weight_reads=0,initializers=0,searches=0,optimizer_updates=0)
 Path(%r).write_text(json.dumps(record))
 if not result.wasSuccessful():raise SystemExit(1)
'''%(str(ext)+'/scripts',str(ext)+'/scripts/static_profit',str(ext)+'/scripts/tests',str(output))


def stage():
    if (L/'payload.zip').exists():raise ValueError('already packaged')
    L.mkdir(parents=True,exist_ok=True);plan=read(PLAN)
    for n,h in plan['source_sha256'].items():assert sha(E/n)==h,n
    lock=E/'results/static_delivery/publication_protocol_v1_scientific_freeze_20261021/FREEZE_LOCK.json'
    files=set(E/r['path'] for r in read(lock)['files'])
    files.update([lock,lock.with_suffix('.sha256'),PLAN,PLAN.with_suffix('.sha256'),E/plan['registry'],E/'scripts/project_paths.py',
        E/'tools/preflight_publication_model_v1.py',E/'scripts/tests/test_fixed_repeat.py'])
    files.update(E/n for n in plan['source_sha256']);files.update((E/'scripts/static_profit').glob('*.py'))
    files.update((ROOT/'MASKCO_code').rglob('*.py'))
    files.update((E/'comparisons/static_coldchain/upstream/ALNS/alns').rglob('*.py'))
    files.update(E/r['source'] for r in plan['teachers'].values())
    manifest={p.relative_to(ROOT).as_posix():sha(p) for p in sorted(files)}
    with zipfile.ZipFile(L/'payload.zip','x',zipfile.ZIP_DEFLATED) as z:
        for n in manifest:z.write(ROOT/n,n)
        z.writestr('payload_manifest.json',json.dumps(manifest))
    # The real packaged layout and dependencies, with no instance/weight read.
    target=L/'unpacked_preflight';target.mkdir(exist_ok=False)
    with zipfile.ZipFile(L/'payload.zip') as z:z.extractall(target)
    for n,h in manifest.items():assert sha(target/n)==h,n
    code=preflight_code(target/E.name,L/'local_payload_preflight.json')
    env=dict(os.environ,JAX_PLATFORMS='cpu',PYTHONIOENCODING='utf-8',PYTHONPATH=str(target/E.name/'comparisons/static_coldchain/upstream/ALNS'))
    env.pop('STATIC_PROFIT_SCOPE_FILE',None)
    test=subprocess.run([sys.executable,'-B','-c',code],capture_output=True,text=True,encoding='utf-8',env=env)
    (L/'local_payload_preflight.log').write_text(test.stdout+test.stderr,encoding='utf-8')
    if test.returncode:raise RuntimeError('actual ZIP data-free preflight failed; no remote launch')
    save(L/'payload_identity.json',dict(files=len(manifest),sha256=sha(L/'payload.zip'),manifest=manifest))
    print(json.dumps(dict(status='PACKAGED_AND_LOCAL_PREFLIGHT_PASS',files=len(manifest),tests=read(L/'local_payload_preflight.json'))))


def remote_action(action):
    c,settings=remote_base.ssh.connect(ROOT/'.vscode/sftp.json')
    try:
        if action=='probe':
            resources=snapshot(c,settings);save(O/'resource_snapshots'/(datetime.datetime.now(datetime.timezone.utc).strftime('%Y%m%dT%H%M%S%fZ')+'.json'),resources)
            print(json.dumps({k:resources[k] for k in ['gpu_summary','compute_apps','qualified_gpus','qualified_cpu','available_memory_GB','disk_free_GB']}));return
        if action in ('status','pull'):
            code="import pathlib,json;r=pathlib.Path(%r);print(json.dumps(dict(done=(r/'run.exit').exists(),exit=(r/'run.exit').read_text() if (r/'run.exit').exists() else None,cells=len(list((r/'outputs/panel/cells').glob('cell_*.json'))),models=len(list((r/'outputs/panel/training').glob('*/completion.json'))),tail=(r/'run.log').read_text()[-2500:] if (r/'run.log').exists() else '')))"%REMOTE
            state=json.loads(remote_base.ssh.execute(c,remote_base.PYTHON+' -B -c '+shlex.quote(code)));print(json.dumps(state))
            if action=='status' or not state['done']:return
            s=c.open_sftp()
            for name in ('run.exit','run.log','job.sh','output_manifest.json'):
                s.get(REMOTE+'/'+name,str(L/name))
            manifest=read(L/'output_manifest.json');large=[]
            for n,h in manifest.items():
                if n.endswith(('/weights.npz','/optimizer.npz')):large.append(dict(path=n,sha256=h));continue
                dest=L/n;dest.parent.mkdir(parents=True,exist_ok=True)
                if not dest.exists():s.get(REMOTE+'/'+n,str(dest))
                assert sha(dest)==h,n
            s.close()
            save(L/'download_verification.json',dict(exit_code=int(state['exit']),verified_files=len(manifest)-len(large),remote_checkpoints=large));return
        if action=='upload':
            if (L/'stage.json').exists():raise ValueError('already remotely staged')
            identity=read(L/'payload_identity.json');assert sha(L/'payload.zip')==identity['sha256']
            s=c.open_sftp()
            try:
                try:s.lstat(REMOTE)
                except FileNotFoundError:remote_base.ssh.parents(s,REMOTE)
                else:raise ValueError('remote namespace already exists')
                s.put(str(L/'payload.zip'),REMOTE+'/payload.zip')
            finally:s.close()
            code="import pathlib,zipfile,json,hashlib;r=pathlib.Path(%r);w=r/'workspace';w.mkdir();zipfile.ZipFile(r/'payload.zip').extractall(w);m=json.loads((w/'payload_manifest.json').read_text());assert all(hashlib.sha256((w/n).read_bytes()).hexdigest()==h for n,h in m.items());print(len(m))"%REMOTE
            count=int(remote_base.ssh.execute(c,remote_base.PYTHON+' -B -c '+shlex.quote(code)))
            ext=WORK+'/'+E.name;testcode=preflight_code(ext,REMOTE+'/remote_payload_preflight.json')
            env='JAX_PLATFORMS=cpu PYTHONPATH='+shlex.quote(ext+'/comparisons/static_coldchain/upstream/ALNS')
            output=remote_base.ssh.execute(c,env+' '+remote_base.PYTHON+' -B -c '+shlex.quote(testcode))
            s=c.open_sftp();s.get(REMOTE+'/remote_payload_preflight.json',str(L/'remote_payload_preflight.json'));s.close()
            save(L/'stage.json',dict(files=count,remote_preflight=read(L/'remote_payload_preflight.json'),output=output));print('REMOTE_PREFLIGHT_PASS');return
        if (L/'started.json').exists():raise ValueError('already started; zero retry')
        assert read(L/'stage.json')['remote_preflight']['status']=='PASS'
        if remote_base.ssh.execute(c,'tmux has-session -t '+SESSION+' 2>/dev/null; echo $?').strip()=='0':raise ValueError('owned tmux exists')
        resources=snapshot(c,settings)
        stamp=datetime.datetime.now(datetime.timezone.utc).strftime('%Y%m%dT%H%M%S%fZ')
        save(L/'resource_snapshots'/('admission_'+stamp+'.json'),resources)
        if not resources['qualified_gpus'] or resources['qualified_cpu'] is None or resources['available_memory_GB']<8 or resources['disk_free_GB']<15:
            print(json.dumps(dict(status='WAITING_RESOURCE_NOT_STARTED',qualified_gpus=resources['qualified_gpus'],cpu=resources['qualified_cpu'])));return
        gpu=resources['qualified_gpus'][0];cpu=resources['qualified_cpu']
        ext=WORK+'/'+E.name;command=[remote_base.PYTHON,'-B',ext+'/scripts/static_profit/fixed_repeat.py','--phase','all',
            '--plan',ext+'/'+PLAN.relative_to(E).as_posix(),'--out',REMOTE+'/outputs/panel']
        manifest_code="import pathlib,json,hashlib;r=pathlib.Path(%r);m={};\nfor p in (r/'outputs').rglob('*'):\n if p.is_file():\n  h=hashlib.sha256();\n  with p.open('rb') as f:\n   for chunk in iter(lambda:f.read(1048576),b''):h.update(chunk)\n  m[p.relative_to(r).as_posix()]=h.hexdigest()\n(r/'output_manifest.json').write_text(json.dumps(m))"%REMOTE
        script='\n'.join(['#!/bin/bash','set -u','ulimit -c 0','unset STATIC_PROFIT_SCOPE_FILE',
            'export JAX_PLATFORMS=cuda CUDA_VISIBLE_DEVICES='+gpu[0]+' XLA_PYTHON_CLIENT_PREALLOCATE=false XLA_PYTHON_CLIENT_MEM_FRACTION=0.50',
            'export OMP_NUM_THREADS=1 OPENBLAS_NUM_THREADS=1 MKL_NUM_THREADS=1 XLA_FLAGS=--xla_gpu_autotune_level=4',
            'export JAX_COMPILATION_CACHE_DIR='+shlex.quote(REMOTE+'/compile_cache'),'cd '+shlex.quote(WORK),
            'date -u +%FT%TZ > '+REMOTE+'/started_utc.txt',
            'timeout 84000s nice -n 10 taskset -c '+str(cpu)+' '+shlex.join(command)+' > '+REMOTE+'/run.log 2>&1',
            'code=$?','printf "%s\\n" "$code" > '+REMOTE+'/process.exit.original',
            remote_base.PYTHON+' -B -c '+shlex.quote(manifest_code),
            'printf "%s\\n" "$code" > '+REMOTE+'/run.exit','date -u +%FT%TZ > '+REMOTE+'/finished_utc.txt',''])
        (L/'job.sh').write_bytes(script.encode());s=c.open_sftp();s.put(str(L/'job.sh'),REMOTE+'/job.sh');s.close()
        latest=snapshot(c,settings);save(L/'resource_snapshots'/('launch_'+stamp+'.json'),latest)
        if not any(g[2]==gpu[2] for g in latest['qualified_gpus']) or latest['cpu_percent'][cpu]>=10:raise RuntimeError('resources changed; not launched')
        remote_base.ssh.execute(c,'tmux new-session -d -s '+SESSION+' bash '+shlex.quote(REMOTE+'/job.sh'))
        save(L/'started.json',dict(remote=REMOTE,session=SESSION,gpu=gpu,cpu=cpu,threads=1,command=command,total_protection_s=84000,
            created_utc=datetime.datetime.now(datetime.timezone.utc).isoformat(),plan_sha256=sha(PLAN),zero_retry=True))
        print(json.dumps(dict(status='STARTED_ONCE',gpu=gpu,cpu=cpu,training=12,solves=705,total_cap_s=84000)))
    finally:c.close()


if __name__=='__main__':
    p=argparse.ArgumentParser();p.add_argument('action',choices=['register','stage','probe','upload','start','status','pull']);a=p.parse_args()
    globals()[a.action]() if a.action in ('register','stage') else remote_action(a.action)
