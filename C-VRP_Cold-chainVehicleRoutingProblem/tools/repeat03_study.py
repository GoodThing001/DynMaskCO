"""Register and single-start the explicitly authorized repeat03 recovery batch."""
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
O=E/'results/static_delivery/fixed_adapt_repeat03_20261022';L=O/'remote/repeat03'
PLAN=E/'configs/static_delivery/fixed_adapt_repeat03_execution_v1.json'
REMOTE=old.REMOTE.rsplit('/',1)[0]+'/repeat03';WORK=REMOTE+'/workspace'
SESSION='maskco_fixed_adapt_repeat03'
DIAG=E/'configs/static_delivery/fixed_train_compile_diagnostic_execution_v1.json'
read,save,sha=old.read,old.save,old.sha
NEW=['scripts/static_profit/staged_repeat.py','scripts/static_profit/compile_diagnostic.py',
     'scripts/tests/test_staged_repeat.py','scripts/tests/test_compile_diagnostic.py','tools/repeat03_study.py','scripts/static_profit/continued_repeat.py','scripts/static_profit/fixed_repeat.py','scripts/tests/test_continued_repeat.py']


def register():
    if PLAN.exists():raise ValueError('repeat03 already registered')
    previous=E/'configs/static_delivery/fixed_adapt_repeat02_execution_v1.json'
    prior=read(previous);previous_out=E/'results/static_delivery/fixed_adapt_repeat02_20261022'
    report=read(previous_out/'report_summary.json');catalog=read(previous_out/'checkpoint_catalog.json')['checkpoints']
    assert report['completed_models']==6 and report['completed_solves']==0 and len(catalog)==6
    registry=E/prior['registry'];assert sha(registry)==prior['registry_sha256']
    assert [read(registry)['reserved_or_spent'][str(f)]['maskco_base'] for f in range(4)]==[16,5,4,4]
    plan=copy.deepcopy(prior);newids=[s['id'] for s in prior['training'] if s['fold'] in (2,3)]
    plan.update(execution_batch='repeat03',continuation_authorized_utc=datetime.datetime.now(datetime.timezone.utc).isoformat(),
        previous_plan=previous.relative_to(E).as_posix(),previous_plan_sha256=sha(previous),
        previous_batch_state='FAILED_INCOMPLETE_RESOURCE_ADMISSION_PRESERVED',
        inherited_checkpoints=catalog,new_training_ids=newids,
        checkpoint_paths={c['id']:c['remote_directory'] for c in catalog},
        runtime_plan=WORK+'/'+PLAN.relative_to(ROOT).as_posix(),resource_runtime=REMOTE+'/resource_runtime.json',
        runtime=dict(prior['runtime'],active_allowance_s=120000,total_protection_s=163200,queue_limit_s=43200,queue_interval_s=60),
        resource_queue=dict(status='ACTIVE_USER_AUTHORIZED',before=['new_model','fold_search_process'],interval_s=60,
            cumulative_limit_s=43200,limit_status='WAITING_RESOURCE_LIMIT',running_failure='STOP_NO_RETRY',
            accounting='resource probing and waiting separately from child phases; active execution excluded'),
        cache_seed_source=prior['cache'],cache=REMOTE+'/persistent_cache',monitor='PAUSED',
        phase_accounting=dict(prior['phase_accounting'],cache='copy repeat02 persistent cache once; log actual target hit for each new model'),
        protection_calculation=dict(new_training_stage_total_s=6*4200,solve_unit_total_s=705*75,inference_loading_total_s=4*3*120,
            fold_process_allowance_s=4*30,independent_audit_s=7200,bounded_active_component_sum_s=86835,
            active_allowance_s=120000,cumulative_queue_allowance_s=43200,total_outer_protection_s=163200),
        continuation_budget=dict(new_configuration_charge=0,cumulative_base=[16,5,4,4],inherited_successful_trainings=6,
            existing_unstarted_training_reservations=6,new_run_attempts_max=6,validation_configurations_not_refunded=True),
        cost_sources=[str(p.relative_to(E)) for p in [old.O/'report_summary.json',
            E/'results/static_delivery/fixed_train_compile_diagnostic_20261022/report_summary.json',previous_out/'report_summary.json']])
    assert all('/repeat02/' in p['remote_path'] for p in plan['teachers'].values())
    assert plan['training']==prior['training'] and plan['cells']==prior['cells'] and len(plan['cells'])==705
    plan['new_source_sha256']={n:sha(E/n) for n in NEW}
    save(PLAN,plan)
    save(O/'execution_admission.json',dict(inherited_models=6,new_training=6,solves=705,new_budget_charge=0,
        cumulative_base=[16,5,4,4],original_results_preserved=True,automatic_retry=False,total_cap_s=163200,
        queue_limit_s=43200,registry=prior['registry'],registry_sha256=sha(registry)))
    print(json.dumps(dict(status='REPEAT03_REGISTERED',inherited=6,new_models=6,solves=705,cumulative_base=[16,5,4,4])))


def preflight_code(ext,output):
    return '''import sys,json,unittest
from pathlib import Path
sys.path[:0]=[%r,%r,%r,%r]
from project_paths import validate_layout
validate_layout()
import profit_core,experiment_scope,profit_neural,staged_repeat,fixed_repeat,continued_repeat
from unittest.mock import patch
with patch.object(profit_core,'load_original',side_effect=AssertionError('preflight raw read forbidden')) as raw,patch.object(profit_core,'nearest_neighbour_witness',side_effect=AssertionError('preflight initial solution forbidden')) as initial,patch.object(experiment_scope,'artifact_json',side_effect=AssertionError('preflight artifact read forbidden')) as artifact:
 result=unittest.TextTestRunner(verbosity=2).run(unittest.defaultTestLoader.loadTestsFromNames(['test_fixed_repeat','test_compile_diagnostic','test_staged_repeat','test_continued_repeat']))
 assert raw.call_count==initial.call_count==artifact.call_count==0
 record=dict(status='PASS' if result.wasSuccessful() else 'FAIL',tests=result.testsRun,errors=len(result.errors),failures=len(result.failures),real_original_reads=0,real_weight_reads=0,real_initial_solutions=0,real_optimizer_updates=0,real_searches=0)
 Path(%r).write_text(json.dumps(record))
 if not result.wasSuccessful():raise SystemExit(1)
'''%(str(ext)+'/scripts',str(ext)+'/scripts/static_profit',str(ext)+'/scripts/tests',str(ext)+'/comparisons/static_coldchain/upstream/ALNS',str(output))


def stage_local():
    plan=read(PLAN);L.mkdir(parents=True,exist_ok=True)
    if (L/'payload.zip').exists():raise ValueError('repeat03 payload already prepared')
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
    target=ROOT/'tmp/repeat03_payload_preflight_ready';target.mkdir(parents=True,exist_ok=False)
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
            else:raise ValueError('repeat03 namespace exists; inspect before any action')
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
        verify="import sys,json;from pathlib import Path;sys.path[:0]=[%r,%r];from continued_repeat import verify_inherited;from fixed_repeat import read,save;receipt=verify_inherited(read(%r));save(Path(%r),receipt);print(receipt['status'])"%(WORK+'/'+E.name+'/scripts',WORK+'/'+E.name+'/scripts/static_profit',plan['runtime_plan'],REMOTE+'/inherited_preflight.json')
        receipt=b.ssh.execute(c,b.PYTHON+' -B -c '+shlex.quote(verify))
        sf=c.open_sftp();sf.get(REMOTE+'/inherited_preflight.json',str(L/'inherited_preflight.json'));sf.close()
        print('REPEAT03_REMOTE_PREFLIGHT_PASS '+receipt.strip())
    finally:c.close()


def select_resources(first,latest):
    cpus=[i for i in latest['affinity'] if i<92]
    gpus=[g.split(', ') for g in latest['gpu_summary'].splitlines() if '5090' in g]
    if not cpus or not gpus:return None
    cpu=min(cpus,key=lambda i:max(first['cpu_percent'][i],latest['cpu_percent'][i]))
    return max(gpus,key=lambda g:float(g[4])),cpu


def start():
    if (L/'started.json').exists():raise ValueError('repeat03 already started; no retry')
    assert read(L/'stage.json')['remote_preflight']['status']=='PASS'
    assert read(L/'inherited_preflight.json')['status']=='PASS_INHERITED_SIX_READ_ONLY'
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
        command=[b.PYTHON,'-B',WORK+'/'+E.name+'/scripts/static_profit/continued_repeat.py','--phase','all',
            '--plan',plan['runtime_plan'],'--out',REMOTE+'/outputs/panel']
        collect="""import pathlib,json,hashlib
r=pathlib.Path(%r);plan=json.loads(pathlib.Path(%r).read_text());out=r/'outputs/panel'
models=[s['id'] for s in plan['training'] if (out/'training'/s['id']/'completion.json').exists()]
attempted=[s['id'] for s in plan['training'] if (out/'preparation'/s['id']).exists()]
cells=[s['id'] for s in plan['cells'] if (out/'cells'/('cell_%%04d.json'%%s['id'])).exists()]
inventory=dict(inherited_models=plan['checkpoint_paths'],completed_models=models,attempted_models=attempted,not_started_models=[s['id'] for s in plan['training'] if s['id'] in plan['new_training_ids'] and s['id'] not in attempted],completed_cell_ids=cells,not_completed_cells=[s['id'] for s in plan['cells'] if s['id'] not in cells],all_search_not_started=not any(out.glob('identity_search*')),zero_automatic_retry=True)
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
            'timeout 163200s nice -n 10 taskset -c '+str(cpu)+' '+shlex.join(command)+' > '+REMOTE+'/run.log 2>&1',
            'code=$?','printf "%s\\n" "$code" > '+REMOTE+'/process.exit.original',
            'kill "$sampler" 2>/dev/null || true','wait "$sampler" 2>/dev/null || true',
            'date -u +%FT%TZ > '+REMOTE+'/finished_main_utc.txt',b.PYTHON+' -B -c '+shlex.quote(collect),
            'printf "%s\\n" "$code" > '+REMOTE+'/run.exit','exit "$code"','']
        job=L/'job.sh';job.write_bytes(('\n'.join(lines)).encode());sf=c.open_sftp()
        sf.put(str(runtimefile),REMOTE+'/resource_runtime.json');sf.put(str(job),REMOTE+'/job.sh');sf.close()
        b.ssh.execute(c,'tmux new-session -d -s '+SESSION+' bash '+shlex.quote(REMOTE+'/job.sh'))
        save(L/'started.json',dict(remote=REMOTE,session=SESSION,gpu=gpu,cpu=cpu,total_cap_s=163200,
            created_utc=datetime.datetime.now(datetime.timezone.utc).isoformat(),zero_retry=True,command=command,
            plan_sha256=sha(PLAN),job_sha256=sha(job),inherited_models=6,new_models=6,models=12,solves=705,monitor='PAUSED'))
        print(json.dumps(dict(status='REPEAT03_STARTED_ONCE',GPU=gpu,CPU=cpu,inherited=6,new_training=6,solves=705,total_cap_s=163200)))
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
print(json.dumps(dict(done=(r/'run.exit').exists(),exit=(r/'run.exit').read_text() if (r/'run.exit').exists() else None,inherited_models=6,new_models=len(list((out/'training').glob('*/completion.json'))),models=6+len(list((out/'training').glob('*/completion.json'))),cells=len(list((out/'cells').glob('cell_*.json'))),stages=stages,queue=(out/'resource_queue.jsonl').read_text().splitlines()[-1] if (out/'resource_queue.jsonl').exists() else None,tail=(r/'run.log').read_text()[-1800:] if (r/'run.log').exists() else '')))"""%REMOTE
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
