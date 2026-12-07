"""Register and single-start the explicitly authorized repeat02 recovery batch."""
import argparse
import copy
import datetime
import json
import os
from pathlib import Path
import shlex
import subprocess
import sys
import zipfile
import fixed_repeat_study as old

E,ROOT=old.E,old.ROOT
O=E/'results/static_delivery/fixed_adapt_repeat02_20261022';L=O/'remote/repeat02'
PLAN=E/'configs/static_delivery/fixed_adapt_repeat02_execution_v1.json'
REMOTE=old.REMOTE.rsplit('/',1)[0]+'/repeat02';WORK=REMOTE+'/workspace'
SESSION='maskco_fixed_adapt_repeat02'
DIAG=E/'configs/static_delivery/fixed_train_compile_diagnostic_execution_v1.json'
read,save,sha=old.read,old.save,old.sha
NEW=['scripts/static_profit/staged_repeat.py','scripts/static_profit/compile_diagnostic.py',
     'scripts/tests/test_staged_repeat.py','scripts/tests/test_compile_diagnostic.py','tools/repeat02_study.py']


def register():
    if PLAN.exists():raise ValueError('repeat02 already registered')
    original=read(old.PLAN);diag=read(DIAG)
    prior=E/original['registry'];assert sha(prior)==original['registry_sha256']
    report=read(old.O/'report_summary.json')
    assert report['status']=='FAILED_INCOMPLETE_NO_PERFORMANCE_DATA' and report['completed_models']==report['completed_solves']==0
    registry=copy.deepcopy(read(prior));registry['previous_registry']=prior.relative_to(E).as_posix();registry['previous_sha256']=sha(prior)
    registry['status']='RESERVED_AUTHORIZED_EXPLICIT_RECOVERY_REPEAT02'
    registry['reserved_or_spent']['0']['maskco_base']+=1
    registry['one_time_exceptions']['0']['maskco_base']+=1
    registry['effective_cap_fold0_maskco_base']=16;registry['remaining']['0']['maskco_base']=0
    extra=dict(fold=0,method='maskco_base',charge=1,configuration_id='fixed_adapt_repeat02_f0_r0',train_seed=2000,
        parent_configuration_id='fixed_adapt_repeat_v1_f0_r0',steps=1440,state='RESERVED_NO_REFUND_ON_FAILURE',
        reason='explicit user-authorized retry after repeat01 failure; old attempt remains charged')
    registry['new_entries'].append(extra);registry['entries_added_this_batch']=[extra]
    registry['reused_unstarted_reservations']=[r['configuration_id'] for r in registry['new_entries'] if r.get('configuration_id','').startswith('fixed_adapt_repeat_v1_') and r['configuration_id']!='fixed_adapt_repeat_v1_f0_r0']
    assert len(registry['reused_unstarted_reservations'])==11
    assert [registry['reserved_or_spent'][str(f)]['maskco_base'] for f in range(4)]==[16,5,4,4]
    path=O/'validation_configuration_registry_v6.json';save(path,registry)
    plan=copy.deepcopy(original);plan.update(execution_batch='repeat02',recovery_authorized_utc=datetime.datetime.now(datetime.timezone.utc).isoformat(),
        previous_plan=old.PLAN.relative_to(E).as_posix(),previous_plan_sha256=sha(old.PLAN),
        previous_batch_state='FAILED_INCOMPLETE_NO_PERFORMANCE_DATA_PRESERVED',
        registry=path.relative_to(E).as_posix(),registry_sha256=sha(path),runtime_plan=WORK+'/'+PLAN.relative_to(ROOT).as_posix(),
        resource_runtime=REMOTE+'/resource_runtime.json',runtime=dict(original['runtime'],total_protection_s=120000,
            compile_prepare_cap_s=1800,compile_cpus_max=4,load_cap_s=300,train_cap_s=1800,export_cap_s=300),
        resource_gates=dict(shared_GPU=True,minimum_free_gpu_MiB=5120,cpu_utilization_below=10,
            minimum_available_ram_GB=8,minimum_disk_GB=15,threads=1,training_and_solving_cpu_count=1,
            preallocation=False,allocator_fraction=.125),
        cache_seed_source=diag['cache'],cache=REMOTE+'/persistent_cache',
        first_batch_reference={k:diag[k] for k in ('first_teacher_index','first_mask','original_plan_sha256')},
        phase_accounting=dict(training_definition='feature construction, transfer, original Trainer.step, synchronization, metrics and progress',
            cache='copy verified diagnostic persistent cache once; every model logs actual target hit in preparation and single-CPU load',
            require_actual_single_CPU_target_hit_before_training=True,updates=1440,extra_training_units=0),
        protection_calculation=dict(training_stage_total_s=12*(1800+300+1800+300),solve_unit_total_s=705*75,
            inference_loading_total_s=4*3*120,fold_process_allowance_s=4*30,independent_audit_s=7200,
            bounded_component_sum_s=112035,remaining_global_allowance_s=7965),
        monitor='PAUSED',main_retries=0)
    for row in plan['teachers'].values():row['remote_path']=WORK+'/'+(E/row['source']).relative_to(ROOT).as_posix()
    plan['new_source_sha256']={n:sha(E/n) for n in NEW}
    plan['original_payload']=dict(sha256=read(old.L/'payload_identity.json')['sha256'],remote=old.REMOTE+'/payload.zip',files=239)
    assert plan['cells']==original['cells'] and plan['training']==original['training'] and len(plan['cells'])==705
    save(PLAN,plan)
    save(O/'execution_admission.json',dict(training=12,solves=705,new_budget_charge=1,other11_reuse=True,
        cumulative_base=[16,5,4,4],original_results_preserved=True,automatic_retry=False,total_cap_s=120000))
    print(json.dumps(dict(status='REPEAT02_REGISTERED',models=12,solves=705,cumulative_base=[16,5,4,4])))


def preflight_code(ext,output):
    return '''import sys,json,unittest
from pathlib import Path
sys.path[:0]=[%r,%r,%r,%r]
from project_paths import validate_layout
validate_layout()
import profit_core,experiment_scope,profit_neural,staged_repeat,fixed_repeat
from unittest.mock import patch
with patch.object(profit_core,'load_original',side_effect=AssertionError('preflight raw read forbidden')) as raw,patch.object(profit_core,'nearest_neighbour_witness',side_effect=AssertionError('preflight initial solution forbidden')) as initial,patch.object(experiment_scope,'artifact_json',side_effect=AssertionError('preflight artifact read forbidden')) as artifact:
 result=unittest.TextTestRunner(verbosity=2).run(unittest.defaultTestLoader.loadTestsFromNames(['test_fixed_repeat','test_compile_diagnostic','test_staged_repeat']))
 assert raw.call_count==initial.call_count==artifact.call_count==0
 record=dict(status='PASS' if result.wasSuccessful() else 'FAIL',tests=result.testsRun,errors=len(result.errors),failures=len(result.failures),real_original_reads=0,real_weight_reads=0,real_initial_solutions=0,real_optimizer_updates=0,real_searches=0)
 Path(%r).write_text(json.dumps(record))
 if not result.wasSuccessful():raise SystemExit(1)
'''%(str(ext)+'/scripts',str(ext)+'/scripts/static_profit',str(ext)+'/scripts/tests',str(ext)+'/comparisons/static_coldchain/upstream/ALNS',str(output))


def stage_local():
    plan=read(PLAN);L.mkdir(parents=True,exist_ok=True)
    if (L/'payload.zip').exists():raise ValueError('repeat02 payload already prepared')
    for n,h in plan['new_source_sha256'].items():assert sha(E/n)==h,n
    assert sha(old.L/'payload.zip')==plan['original_payload']['sha256']
    with zipfile.ZipFile(old.L/'payload.zip') as z:
        prior=read(old.L/'payload_identity.json')['manifest']
        contents={n:z.read(n) for n in prior}
    added=[E/n for n in NEW]+[PLAN,E/plan['registry']]
    delta={p.relative_to(ROOT).as_posix():p.read_bytes() for p in added}
    contents.update(delta)
    import hashlib
    manifest={n:hashlib.sha256(v).hexdigest() for n,v in contents.items()}
    with zipfile.ZipFile(L/'payload.zip','x',zipfile.ZIP_DEFLATED) as z:
        for n,v in contents.items():z.writestr(n,v)
        z.writestr('payload_manifest.json',json.dumps(manifest))
    with zipfile.ZipFile(L/'code_delta.zip','x',zipfile.ZIP_DEFLATED) as z:
        for n,v in delta.items():z.writestr(n,v)
        z.writestr('payload_manifest.json',json.dumps(manifest))
    target=ROOT/'tmp/repeat02_payload_preflight';target.mkdir(parents=True,exist_ok=False)
    with zipfile.ZipFile(L/'payload.zip') as z:z.extractall(target)
    assert all(sha(target/n)==h for n,h in manifest.items())
    env=dict(os.environ,JAX_PLATFORMS='cpu',PYTHONIOENCODING='utf-8');env.pop('STATIC_PROFIT_SCOPE_FILE',None)
    result=subprocess.run([sys.executable,'-B','-c',preflight_code(target/E.name,L/'local_preflight.json')],env=env,capture_output=True,text=True,encoding='utf-8')
    (L/'local_preflight.log').write_text(result.stdout+result.stderr,encoding='utf-8')
    if result.returncode:raise RuntimeError('actual payload preflight failed; no remote launch')
    save(L/'payload_identity.json',dict(files=len(manifest),manifest=manifest,local_payload_sha256=sha(L/'payload.zip'),
        delta_files=list(delta),delta_sha256=sha(L/'code_delta.zip'),transfer_contains_teacher_or_raw_data=False,
        remote_base_reused=plan['original_payload'],credentials_transferred=False))
    print(json.dumps(dict(status='LOCAL_PAYLOAD_PASS',files=len(manifest),delta_files=len(delta),tests=read(L/'local_preflight.json'))))


def deploy():
    if (L/'stage.json').exists():raise ValueError('already deployed')
    plan=read(PLAN);identity=read(L/'payload_identity.json')
    assert sha(L/'code_delta.zip')==identity['delta_sha256']
    b=old.remote_base;c,_=b.ssh.connect(ROOT/'.vscode/sftp.json')
    try:
        sf=c.open_sftp()
        try:
            try:sf.lstat(REMOTE)
            except FileNotFoundError:b.ssh.parents(sf,REMOTE)
            else:raise ValueError('repeat02 namespace exists; inspect before any action')
            sf.put(str(L/'code_delta.zip'),REMOTE+'/code_delta.zip')
        finally:sf.close()
        code="""from pathlib import Path
import json,hashlib,zipfile,shutil
r=Path(%r);source=Path(%r);assert hashlib.sha256(source.read_bytes()).hexdigest()==%r
w=r/'workspace';w.mkdir();zipfile.ZipFile(source).extractall(w);zipfile.ZipFile(r/'code_delta.zip').extractall(w)
m=json.loads((w/'payload_manifest.json').read_text());assert all(hashlib.sha256((w/n).read_bytes()).hexdigest()==h for n,h in m.items())
assert not (r/'persistent_cache').exists();shutil.copytree(%r,r/'persistent_cache')
(r/'cache_provenance.json').write_text(json.dumps(dict(source=%r,copied_once=True,files=sum(p.is_file() for p in (r/'persistent_cache').rglob('*')),optimizer_updates=0)))
print(len(m))"""%(REMOTE,plan['original_payload']['remote'],plan['original_payload']['sha256'],plan['cache_seed_source'],plan['cache_seed_source'])
        count=int(b.ssh.execute(c,b.PYTHON+' -B -c '+shlex.quote(code)))
        output=b.ssh.execute(c,'JAX_PLATFORMS=cpu '+b.PYTHON+' -B -c '+shlex.quote(preflight_code(WORK+'/'+E.name,REMOTE+'/remote_preflight.json')))
        sf=c.open_sftp()
        for n in ('remote_preflight.json','cache_provenance.json'):sf.get(REMOTE+'/'+n,str(L/n))
        sf.close();save(L/'stage.json',dict(files_verified=count,remote_preflight=read(L/'remote_preflight.json'),output=output,main_started=False))
        print('REPEAT02_REMOTE_PREFLIGHT_PASS')
    finally:c.close()


def select_resources(first,latest):
    if latest['available_memory_GB']<8 or latest['disk_free_GB']<15:return None
    cpus=[i for i in latest['affinity'] if i<92 and first['cpu_percent'][i]<10 and latest['cpu_percent'][i]<10]
    gpus=[g.split(', ') for g in latest['gpu_summary'].splitlines() if '5090' in g and float(g.split(', ')[4])>=5120]
    if not cpus or not gpus:return None
    cpu=87 if 87 in cpus else min(cpus,key=lambda i:max(first['cpu_percent'][i],latest['cpu_percent'][i]))
    return max(gpus,key=lambda g:float(g[4])),cpu


def start():
    if (L/'started.json').exists():raise ValueError('repeat02 already started; no retry')
    assert read(L/'stage.json')['remote_preflight']['status']=='PASS'
    plan=read(PLAN);b=old.remote_base;c,settings=b.ssh.connect(ROOT/'.vscode/sftp.json')
    try:
        guard="import pathlib;r=pathlib.Path(%r);print(int((r/'started_utc.txt').exists() or (r/'outputs/panel').exists()))"%REMOTE
        if b.ssh.execute(c,b.PYTHON+' -B -c '+shlex.quote(guard)).strip()!='0':raise ValueError('remote batch already attempted')
        if b.ssh.execute(c,'tmux has-session -t '+SESSION+' 2>/dev/null; echo $?').strip()=='0':raise ValueError('owned tmux exists')
        first=old.snapshot(c,settings);latest=old.snapshot(c,settings)
        stamp=datetime.datetime.now(datetime.timezone.utc).strftime('%Y%m%dT%H%M%S%fZ')
        save(L/'resource_snapshots'/(stamp+'.json'),dict(first=first,latest=latest))
        selected=select_resources(first,latest)
        if selected is None:print('NOT_STARTED_WAITING_FOR_RESOURCE_ADMISSION');return
        gpu,cpu=selected
        runtime=dict(host_affinity=latest['affinity'],gpu_uuid=gpu[2],single_cpu=cpu,shared_GPU=True,
            selected_utc=stamp,compile_cpu_max=4,training_and_search_cpu=1)
        runtimefile=L/'resource_runtime.json';save(runtimefile,runtime)
        command=[b.PYTHON,'-B',WORK+'/'+E.name+'/scripts/static_profit/staged_repeat.py','--phase','all',
            '--plan',plan['runtime_plan'],'--out',REMOTE+'/outputs/panel']
        collect="""import pathlib,json,hashlib
r=pathlib.Path(%r);plan=json.loads(pathlib.Path(%r).read_text());out=r/'outputs/panel'
models=[s['id'] for s in plan['training'] if (out/'training'/s['id']/'completion.json').exists()]
attempted=[s['id'] for s in plan['training'] if (out/'preparation'/s['id']).exists()]
cells=[s['id'] for s in plan['cells'] if (out/'cells'/('cell_%%04d.json'%%s['id'])).exists()]
inventory=dict(completed_models=models,attempted_models=attempted,not_started_models=[s['id'] for s in plan['training'] if s['id'] not in attempted],completed_cell_ids=cells,not_completed_cells=[s['id'] for s in plan['cells'] if s['id'] not in cells],all_search_not_started=not any(out.glob('identity_search*')),zero_automatic_retry=True)
(r/'outputs/batch_inventory.json').write_text(json.dumps(inventory))
m={}
for p in (r/'outputs').rglob('*'):
 if p.is_file():
  h=hashlib.sha256()
  with p.open('rb') as f:
   for chunk in iter(lambda:f.read(1048576),b''):h.update(chunk)
  m[p.relative_to(r).as_posix()]=h.hexdigest()
(r/'output_manifest.json').write_text(json.dumps(m))"""%(REMOTE,plan['runtime_plan'])
        lines=['#!/bin/bash','set -u','ulimit -c 0','unset STATIC_PROFIT_SCOPE_FILE',
            'export JAX_PLATFORMS=cuda CUDA_VISIBLE_DEVICES='+gpu[0]+' XLA_PYTHON_CLIENT_PREALLOCATE=false XLA_PYTHON_CLIENT_MEM_FRACTION=0.125',
            'export OMP_NUM_THREADS=1 OPENBLAS_NUM_THREADS=1 MKL_NUM_THREADS=1 XLA_FLAGS=--xla_gpu_autotune_level=4',
            'export JAX_LOG_COMPILES=1 JAX_EXPLAIN_CACHE_MISSES=1 JAX_COMPILATION_CACHE_DIR='+shlex.quote(plan['cache']),
            'cd '+shlex.quote(WORK),'mkdir -p '+REMOTE+'/outputs',
            'nvidia-smi --query-gpu=name,uuid,driver_version,memory.total,memory.free,utilization.gpu --format=csv > '+REMOTE+'/outputs/hardware_start.csv',
            'taskset -c '+str(cpu)+' nvidia-smi --query-gpu=timestamp,index,uuid,memory.used,memory.free,utilization.gpu,utilization.memory,power.draw --format=csv -l 5 > '+REMOTE+'/outputs/shared_gpu_load.csv 2>&1 &',
            'sampler=$!','date -u +%FT%TZ > '+REMOTE+'/started_utc.txt',
            'timeout 120000s nice -n 10 taskset -c '+str(cpu)+' '+shlex.join(command)+' > '+REMOTE+'/run.log 2>&1',
            'code=$?','printf "%s\\n" "$code" > '+REMOTE+'/process.exit.original',
            'kill "$sampler" 2>/dev/null || true','wait "$sampler" 2>/dev/null || true',
            'date -u +%FT%TZ > '+REMOTE+'/finished_main_utc.txt',b.PYTHON+' -B -c '+shlex.quote(collect),
            'printf "%s\\n" "$code" > '+REMOTE+'/run.exit','exit "$code"','']
        job=L/'job.sh';job.write_bytes(('\n'.join(lines)).encode());sf=c.open_sftp()
        sf.put(str(runtimefile),REMOTE+'/resource_runtime.json');sf.put(str(job),REMOTE+'/job.sh');sf.close()
        b.ssh.execute(c,'tmux new-session -d -s '+SESSION+' bash '+shlex.quote(REMOTE+'/job.sh'))
        save(L/'started.json',dict(remote=REMOTE,session=SESSION,gpu=gpu,cpu=cpu,total_cap_s=120000,
            created_utc=datetime.datetime.now(datetime.timezone.utc).isoformat(),zero_retry=True,command=command,
            plan_sha256=sha(PLAN),job_sha256=sha(job),models=12,solves=705,monitor='PAUSED'))
        print(json.dumps(dict(status='REPEAT02_STARTED_ONCE',GPU=gpu,CPU=cpu,training=12,solves=705,total_cap_s=120000)))
    finally:c.close()


def status(pull=False):
    b=old.remote_base;c,_=b.ssh.connect(ROOT/'.vscode/sftp.json')
    try:
        code="""import pathlib,json
r=pathlib.Path(%r);out=r/'outputs/panel';stages=[]
for root in ('preparation','training'):
 for p in sorted((out/root).glob('*/events.jsonl')):
  lines=p.read_text().splitlines()
  if lines:stages.append(dict(path=str(p.relative_to(r)),latest=json.loads(lines[-1])))
print(json.dumps(dict(done=(r/'run.exit').exists(),exit=(r/'run.exit').read_text() if (r/'run.exit').exists() else None,models=len(list((out/'training').glob('*/completion.json'))),cells=len(list((out/'cells').glob('cell_*.json'))),stages=stages,tail=(r/'run.log').read_text()[-1800:] if (r/'run.log').exists() else '')))"""%REMOTE
        state=json.loads(b.ssh.execute(c,b.PYTHON+' -B -c '+shlex.quote(code)));print(json.dumps(state))
        if not pull or not state['done']:return
        sf=c.open_sftp()
        for n in ('run.exit','run.log','process.exit.original','started_utc.txt','finished_main_utc.txt','output_manifest.json'):sf.get(REMOTE+'/'+n,str(L/n))
        manifest=read(L/'output_manifest.json');large=[]
        for n,h in manifest.items():
            if n.endswith(('/weights.npz','/optimizer.npz')):large.append(dict(remote=REMOTE+'/'+n,sha256=h));continue
            p=L/n;p.parent.mkdir(parents=True,exist_ok=True)
            if not p.exists():sf.get(REMOTE+'/'+n,str(p))
            assert sha(p)==h,n
        sf.close();save(L/'download_verification.json',dict(downloaded=len(manifest)-len(large),all_SHA_match=True,checkpoints_retained_remote=large,exit_code=int(state['exit'])))
    finally:c.close()


if __name__=='__main__':
    p=argparse.ArgumentParser();p.add_argument('action',choices=['register','stage-local','deploy','start','status','pull']);a=p.parse_args()
    {'register':register,'stage-local':stage_local,'deploy':deploy,'start':start,'status':status,'pull':lambda:status(True)}[a.action]()
