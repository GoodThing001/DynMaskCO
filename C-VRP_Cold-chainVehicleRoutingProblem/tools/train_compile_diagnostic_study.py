"""One authorized cold compilation and optional single-process cache check."""
import argparse
import datetime
import json
from pathlib import Path
import shlex
import sys
import zipfile
import fixed_repeat_study as base

E,ROOT=base.E,base.ROOT
O=E/'results/static_delivery/fixed_train_compile_diagnostic_20261022'
L=O/'remote/diag01'
PLAN=E/'configs/static_delivery/fixed_train_compile_diagnostic_execution_v1.json'
POLICY=E/'configs/static_delivery/fixed_train_compile_diagnostic_access_v1.json'
REMOTE='/home/hzeng/project/MASKCO-Main/C-VRP_Cold-chainVehicleRoutingProblem/research/fixed_train_compile_diagnostic_20261022/diag01'
WORK=REMOTE+'/workspace';SESSION='maskco_compile_diagnostic_v1'
read,save,sha=base.read,base.save,base.sha


def register():
    if PLAN.exists():raise ValueError('compile diagnostic already registered')
    original=base.read(base.L/'outputs/panel/training/f0_r0/training_plan.json')
    manifest=read(base.L/'output_manifest.json')
    oldfile=base.L/'outputs/panel/training/f0_r0/training_plan.json'
    assert sha(oldfile)==manifest[oldfile.relative_to(base.L).as_posix()]
    source=E/'results/static_delivery/algorithm_dev_20261021/remote/dev09/outputs/upgraded_teachers/train/teachers.json'
    assert sha(source)==original['teacher_file_sha256']
    rows=read(source);index=original['teacher_indices'][0];first=rows[index]
    assert index==180 and first['task']['case']=='rc108' and first['task']['role']=='train' and first['task']['fold']==0
    single=O/'first_teacher.json';save(single,[first])
    mask=original['masks'][0]
    assert len(mask)==len(set(mask))==20 and original['train_seed']==2000 and original['shuffle_seed']==2001
    teacher_remote=WORK+'/'+single.relative_to(ROOT).as_posix()
    save(POLICY,dict(schema='static-profit-scope-v1',status='ACTIVE_ACCESS_POLICY',scope_id='fixed-first-batch-compile-only-v1',
        allowed=[dict(case='rc108',fold=0,role='train')],operations=[],artifacts=[dict(kind='teachers',path=teacher_remote,
            sha256=sha(single),tasks=[first['task']])]))
    save(PLAN,dict(protocol='FIXED-ADAPT-TRAINING-COMPILATION-DIAGNOSTIC-v1',status='ACTIVE_COMPILE_ONLY',
        teacher=teacher_remote,teacher_local=single.relative_to(E).as_posix(),teacher_sha256=sha(single),
        teacher_original_pool=source.relative_to(E).as_posix(),teacher_original_pool_sha256=original['teacher_file_sha256'],
        source_teacher_records_in_extraction_file=len(rows),selected_teacher_records=1,
        policy=WORK+'/'+POLICY.relative_to(ROOT).as_posix(),first_teacher_index=index,first_mask=mask,
        original_plan=oldfile.relative_to(E).as_posix(),original_plan_sha256=sha(oldfile),seed=2000,
        profile='maskco_256',variant='maskco_base',train_precision='default',autotune_level=4,
        cache=REMOTE+'/persistent_cache',cold_cpu_count=4,warm_cpu_count=1,total_cap_s=2400,
        cold_prepare_and_lower_cap_s=250,cold_compile_cap_s=1800,cold_process_cap_s=2050,warm_process_cap_s=300,
        optimizer_updates=0,Trainer_step_calls=0,compiled_update_calls=0,checkpoints=0,training=False,searches=0,
        validation_added=0,budget_registry=base.read(base.PLAN)['registry'],budget_registry_sha256=base.read(base.PLAN)['registry_sha256'],
        retry=0,formal_test=False,monitor='PAUSED',sources={n:sha(E/n) for n in [
            'scripts/static_profit/compile_diagnostic.py','scripts/static_profit/profit_neural.py',
            'scripts/static_profit/profit_core.py','scripts/static_profit/experiment_scope.py',
            'scripts/tests/test_compile_diagnostic.py','tools/train_compile_diagnostic_study.py']}))
    print(json.dumps(dict(status='REGISTERED_COMPILE_ONLY',case='rc108',teacher_index=index,mask=mask,updates=0)))


def stage():
    if (L/'stage.json').exists():raise ValueError('already staged')
    L.mkdir(parents=True,exist_ok=True);plan=read(PLAN)
    for n,h in plan['sources'].items():assert sha(E/n)==h,n
    files=set(E/n for n in plan['sources'])
    files.update(E/'scripts/static_profit'/n for n in ['profit_neural.py','profit_core.py','experiment_scope.py','crossfold.py'])
    files.update([E/'scripts/project_paths.py',PLAN,POLICY,E/plan['teacher_local'],E/'tools/preflight_publication_model_v1.py',
        E/'comparisons/static_coldchain/adapters/publication_model_v1.py',E/'comparisons/static_coldchain/adapters/publication_model_v1_strict.py',
        E/'configs/static_delivery/publication_model_v1.json',E/'results/static_delivery/publication_protocol_v1_preflight_20261021/geometry_folds.json'])
    cfg=read(E/'configs/static_delivery/publication_model_v1.json')
    raw=next(p for p in (E/cfg['dataset']['root']).glob('*.txt') if p.stem.lower()=='rc108');files.add(raw)
    files.update((ROOT/'MASKCO_code').rglob('*.py'))
    manifest={p.relative_to(ROOT).as_posix():sha(p) for p in sorted(files)}
    with zipfile.ZipFile(L/'payload.zip','x',zipfile.ZIP_DEFLATED) as z:
        for name in manifest:z.write(ROOT/name,name)
        z.writestr('payload_manifest.json',json.dumps(manifest))
    save(L/'payload_identity.json',dict(manifest=manifest,files=len(manifest),payload_sha256=sha(L/'payload.zip'),
        original_instances_staged=['rc108'],teacher_records_staged=1,validation_instances_staged=0,credentials_staged=False))
    b=base.remote_base;c,_=b.ssh.connect(ROOT/'.vscode/sftp.json')
    try:
        sf=c.open_sftp()
        try:
            try:sf.lstat(REMOTE)
            except FileNotFoundError:b.ssh.parents(sf,REMOTE)
            else:raise ValueError('remote diagnostic namespace exists')
            sf.put(str(L/'payload.zip'),REMOTE+'/payload.zip')
        finally:sf.close()
        code="import pathlib,zipfile,json,hashlib;r=pathlib.Path(%r);w=r/'workspace';w.mkdir();zipfile.ZipFile(r/'payload.zip').extractall(w);m=json.loads((w/'payload_manifest.json').read_text());assert all(hashlib.sha256((w/n).read_bytes()).hexdigest()==h for n,h in m.items());print(len(m))"%REMOTE
        count=int(b.ssh.execute(c,b.PYTHON+' -B -c '+shlex.quote(code)))
        ext=WORK+'/'+E.name
        preflight="""import sys,unittest,json
from pathlib import Path
sys.path[:0]=[%r,%r,%r]
from project_paths import validate_layout
validate_layout()
import profit_core,experiment_scope,profit_neural,compile_diagnostic
from unittest.mock import patch
with patch.object(profit_core,'load_original',side_effect=AssertionError('preflight data forbidden')) as reader,patch.object(experiment_scope,'artifact_json',side_effect=AssertionError('preflight teacher forbidden')) as artifact:
 r=unittest.TextTestRunner(verbosity=2).run(unittest.defaultTestLoader.loadTestsFromName('test_compile_diagnostic'))
 assert reader.call_count==artifact.call_count==0
 Path(%r).write_text(json.dumps(dict(tests=r.testsRun,failures=len(r.failures),errors=len(r.errors),original_reads=0,optimizer_updates=0,compilations=0)))
 if not r.wasSuccessful():raise SystemExit(1)
"""%(ext+'/scripts',ext+'/scripts/static_profit',ext+'/scripts/tests',REMOTE+'/preflight.json')
        output=b.ssh.execute(c,'JAX_PLATFORMS=cpu '+b.PYTHON+' -B -c '+shlex.quote(preflight))
        sf=c.open_sftp();sf.get(REMOTE+'/preflight.json',str(L/'preflight.json'));sf.close()
        save(L/'stage.json',dict(files_verified=count,preflight=read(L/'preflight.json'),output=output))
        print('DIAGNOSTIC_PAYLOAD_PREFLIGHT_PASS')
    finally:c.close()


def start():
    if (L/'started.json').exists():raise ValueError('diagnostic already started')
    assert read(L/'stage.json')['preflight']['errors']==read(L/'stage.json')['preflight']['failures']==0
    b=base.remote_base;c,settings=b.ssh.connect(ROOT/'.vscode/sftp.json')
    try:
        if b.ssh.execute(c,'tmux has-session -t '+SESSION+' 2>/dev/null; echo $?').strip()=='0':raise ValueError('diagnostic session exists')
        snap=base.snapshot(c,settings);save(L/'admission_resources.json',snap)
        cpus=[i for i in snap['affinity'] if i<92 and snap['cpu_percent'][i]<10]
        gpus=[g.split(', ') for g in snap['gpu_summary'].splitlines() if '5090' in g and float(g.split(', ')[4])>=5120]
        if len(cpus)<4 or not gpus or snap['available_memory_GB']<8 or snap['disk_free_GB']<15:raise RuntimeError('diagnostic resources unavailable; not started')
        cores=cpus[-4:];gpu=sorted(gpus,key=lambda g:(-float(g[4]),int(g[0])))[0]
        ext=WORK+'/'+E.name;command=[b.PYTHON,'-B',ext+'/scripts/static_profit/compile_diagnostic.py','--phase','all','--plan',ext+'/'+PLAN.relative_to(E).as_posix(),'--out',REMOTE+'/outputs/diagnostic']
        collect="import pathlib,json,hashlib;r=pathlib.Path(%r);m={p.relative_to(r).as_posix():hashlib.sha256(p.read_bytes()).hexdigest() for p in (r/'outputs').rglob('*') if p.is_file()};(r/'output_manifest.json').write_text(json.dumps(m))"%REMOTE
        lines=['#!/bin/bash','set -u','ulimit -c 0','unset STATIC_PROFIT_SCOPE_FILE',
            'export JAX_PLATFORMS=cuda CUDA_VISIBLE_DEVICES='+gpu[0]+' XLA_PYTHON_CLIENT_PREALLOCATE=false XLA_PYTHON_CLIENT_MEM_FRACTION=0.125',
            'export OMP_NUM_THREADS=1 OPENBLAS_NUM_THREADS=1 MKL_NUM_THREADS=1 XLA_FLAGS=--xla_gpu_autotune_level=4',
            'export JAX_COMPILATION_CACHE_DIR='+shlex.quote(REMOTE+'/persistent_cache'),
            'export JAX_LOG_COMPILES=1 JAX_EXPLAIN_CACHE_MISSES=1','cd '+shlex.quote(WORK),'mkdir -p '+shlex.quote(REMOTE+'/outputs'),
            'nvidia-smi --query-gpu=name,uuid,driver_version,memory.total,memory.free,utilization.gpu --format=csv > '+REMOTE+'/outputs/hardware_start.csv',
            'taskset -c '+str(cores[0])+' nvidia-smi --query-gpu=timestamp,index,uuid,memory.used,memory.free,utilization.gpu,utilization.memory,power.draw --format=csv -l 5 > '+REMOTE+'/outputs/shared_gpu_load.csv 2>&1 &',
            'sampler=$!','date -u +%FT%TZ > '+REMOTE+'/started_utc.txt',
            'timeout 2400s nice -n 10 taskset -c '+','.join(map(str,cores))+' '+shlex.join(command)+' > '+REMOTE+'/run.log 2>&1',
            'code=$?','printf "%s\\n" "$code" > '+REMOTE+'/process.exit.original',
            'kill "$sampler" 2>/dev/null || true','wait "$sampler" 2>/dev/null || true',
            'date -u +%FT%TZ > '+REMOTE+'/finished_main_utc.txt',b.PYTHON+' -B -c '+shlex.quote(collect),
            'printf "%s\\n" "$code" > '+REMOTE+'/run.exit','exit "$code"','']
        job=L/'job.sh';job.write_bytes(('\n'.join(lines)).encode());sf=c.open_sftp();sf.put(str(job),REMOTE+'/job.sh');sf.close()
        latest=base.snapshot(c,settings);save(L/'launch_resources.json',latest)
        match=next(g.split(', ') for g in latest['gpu_summary'].splitlines() if g.split(', ')[2]==gpu[2])
        if float(match[4])<5120 or any(latest['cpu_percent'][i]>=10 for i in cores):raise RuntimeError('resources changed; diagnostic not started')
        b.ssh.execute(c,'tmux new-session -d -s '+SESSION+' bash '+shlex.quote(REMOTE+'/job.sh'))
        save(L/'started.json',dict(remote=REMOTE,session=SESSION,gpu=gpu,cores=cores,command=command,total_cap_s=2400,
            started_utc=datetime.datetime.now(datetime.timezone.utc).isoformat(),optimizer_updates=0,attempts_allowed=dict(cold=1,warm=1),retry=False))
        print(json.dumps(read(L/'started.json')))
    finally:c.close()


def status(pull=False):
    b=base.remote_base;c,_=b.ssh.connect(ROOT/'.vscode/sftp.json')
    try:
        code="""import pathlib,json
r=pathlib.Path(%r);out=r/'outputs/diagnostic';stages=[]
for mode in ('cold','warm'):
 p=out/mode/'events.jsonl'
 if p.exists():stages+=p.read_text().splitlines()[-2:]
logs={mode:(out/(mode+'.log')).read_text()[-1200:] for mode in ('cold','warm') if (out/(mode+'.log')).exists()}
print(json.dumps(dict(done=(r/'run.exit').exists(),exit=(r/'run.exit').read_text() if (r/'run.exit').exists() else None,stages=stages,logs=logs,root_tail=(r/'run.log').read_text()[-1800:] if (r/'run.log').exists() else '')))"""%REMOTE
        state=json.loads(b.ssh.execute(c,b.PYTHON+' -B -c '+shlex.quote(code)));print(json.dumps(state))
        if not pull or not state['done']:return
        sf=c.open_sftp()
        for name in ('run.log','run.exit','process.exit.original','started_utc.txt','finished_main_utc.txt','output_manifest.json'):
            sf.get(REMOTE+'/'+name,str(L/name))
        manifest=read(L/'output_manifest.json')
        for name,h in manifest.items():
            path=L/name;path.parent.mkdir(parents=True,exist_ok=True)
            if not path.exists():sf.get(REMOTE+'/'+name,str(path))
            assert sha(path)==h,name
        sf.close();save(L/'download_verification.json',dict(files=len(manifest),all_SHA_match=True,exit_code=int(state['exit'])))
    finally:c.close()


if __name__=='__main__':
    p=argparse.ArgumentParser();p.add_argument('action',choices=['register','stage','start','status','pull']);a=p.parse_args()
    status(a.action=='pull') if a.action in ('status','pull') else globals()[a.action]()
