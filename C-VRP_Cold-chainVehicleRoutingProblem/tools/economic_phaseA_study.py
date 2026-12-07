"""Single authorized fixed-state diagnostic; no search, training or queue."""
import argparse
import datetime
import hashlib
import json
from pathlib import Path
import shlex
import subprocess
import sys
import zipfile

import static_profit_remote as b
from preference_collection_study import snapshot

E,ROOT=b.EXT,b.ROOT
O=ROOT/'research/paper_preparation_20261023/economic_shortlist_diagnostic_20261024'
WM=E/'results/static_delivery/wm_mechanism_20261021/remote/wm01'
REMOTE='/home/hzeng/project/MASKCO-Main/C-VRP_Cold-chainVehicleRoutingProblem/research/economic_shortlist_diagnostic_20261024/phaseA01'
WME='/home/hzeng/project/MASKCO-Main/C-VRP_Cold-chainVehicleRoutingProblem/research/wm_mechanism_20261021/wm01/workspace/C-VRP_Cold-chainVehicleRoutingProblem'
SESSION='maskco_economic_shortlist_phaseA01'
FILES=['scripts/static_profit/economic_shortlist_phaseA.py','scripts/tests/test_economic_shortlist_phaseA.py']


def read(p):return json.loads(Path(p).read_text(encoding='utf-8'))
def sha(p):return hashlib.sha256(Path(p).read_bytes()).hexdigest()
def save(p,x):
    with Path(p).open('x',encoding='utf-8') as f:json.dump(x,f,ensure_ascii=False,indent=2,allow_nan=False)


def register():
    O.mkdir(parents=True,exist_ok=False)
    wm=read(E/'configs/static_delivery/wm_mechanism_execution_v1.json');manifest=read(WM/'output_manifest.json')
    contexts=[]
    for case in ['r101','r201','rc101','rc201']:
        for seed in (1000,1001):
            name=f'{case}_{seed}_wall_best_only_trained.json';path=WM/'outputs/wm'/name
            expected=manifest['outputs/wm/'+name];assert sha(path)==expected
            source=read(path)
            assert source['task']['condition']==dict(profile='main_Product1',minimum_quality=.8,value_multiplier=1)
            assert source['fold']==0 and source['role']=='train' and source['policy']=='best_only' and source['ranking']=='trained'
            for stage in (10,50):
                index,event=next((i,e) for i,e in enumerate(source['trace']) if e['started_s']>=stage)
                contexts.append(dict(id=f'{case}_{seed}_t{stage}',case=case,seed=seed,stage_s=stage,
                    source_path=str(path.relative_to(ROOT)).replace('\\','/'),source_sha256=expected,source_trace_index=index,
                    source_iteration=event['iteration'],source_started_s=event['started_s'],before_routes=event['before_routes'],removed=event['removed']))
    artifacts=[dict(kind='checkpoint',path=wm['checkpoint']['path']+'/checkpoint.json',sha256=wm['checkpoint']['sha256']['checkpoint.json'],
        tasks=[dict(fold=0,role='train',case=c) for c in sorted({r['case'] for r in wm['checkpoint_training_sources']})])]
    plan=dict(status='ACTIVE_PHASE_A_ONLY',authorized_utc=datetime.datetime.now(datetime.timezone.utc).isoformat(),
        contexts=contexts,checkpoint=wm['checkpoint'],scope=dict(schema='static-profit-scope-v1',status='ACTIVE_ACCESS_POLICY',scope_id='economic-shortlist-phaseA-train-four',
            allowed=[dict(fold=0,role='train',case=c) for c in wm['cases']],operations=['infer'],artifacts=artifacts),
        caps=dict(forwards=16,positions=28800,singletons=160,route_requests=70000,process_seconds=1800),
        budget=[16,5,4,4],new_validation_access=0,training_updates=0,searches=0,stage_B_authorized=False,
        source_files={n:sha(E/n) for n in FILES},instruction_sha256=sha(ROOT/'research/paper_preparation_20261023/bottleneck_plan/codex_phaseA_prompt_20261024.txt'))
    assert len(contexts)==16
    save(O/'plan.json',plan)
    command=[sys.executable,'-B','-c',"import sys,unittest;sys.path.insert(0,'C-VRP_Cold-chainVehicleRoutingProblem/scripts/tests');r=unittest.TextTestRunner(verbosity=2).run(unittest.defaultTestLoader.loadTestsFromNames(['test_economic_shortlist_phaseA']));raise SystemExit(not r.wasSuccessful())"]
    p=subprocess.run(command,cwd=ROOT,capture_output=True,text=True,encoding='utf-8');(O/'datafree_tests.log').write_text(p.stdout+p.stderr,encoding='utf-8')
    save(O/'datafree_tests.json',dict(exit_code=p.returncode,explicit_test_module='test_economic_shortlist_phaseA',source_files=plan['source_files'],real_instances_loaded=0,forwards=0,searches=0))
    if p.returncode:raise RuntimeError('data-free tests failed; no remote launch')
    with zipfile.ZipFile(O/'payload.zip','x',zipfile.ZIP_DEFLATED) as z:
        for n in FILES:z.write(E/n,'code/'+n)
        z.write(O/'plan.json','plan.json')
    save(O/'payload_identity.json',dict(files=3,bytes=(O/'payload.zip').stat().st_size,sha256=sha(O/'payload.zip'),teacher_routes_transferred=False,weights_transferred=False,credentials_transferred=False))
    print(json.dumps(dict(status='REGISTERED_PHASE_A_ONLY',contexts=16,customer_sets=160,forwards_cap=16,payload_bytes=(O/'payload.zip').stat().st_size)))


def start():
    if (O/'started.json').exists() or (O/'WAITING_RESOURCE.json').exists():raise ValueError('start admission already attempted; no automatic retry')
    assert read(O/'datafree_tests.json')['exit_code']==0
    plan=read(O/'plan.json');assert all(sha(E/n)==h for n,h in plan['source_files'].items())
    c,settings=b.ssh.connect(ROOT/'.vscode/sftp.json')
    try:
        resources=snapshot(c,settings);save(O/'resource_admission.json',resources)
        gpus=[r.split(', ') for r in resources['gpu_summary'].splitlines() if '5090' in r]
        good=[g for g in gpus if float(g[4])>=5120]
        cpus=[i for i in resources['affinity'] if i<92 and resources['cpu_percent'][i]<10]
        if not good or not cpus or resources['available_memory_GB']<4 or resources['disk_free_GB']<5:
            save(O/'WAITING_RESOURCE.json',dict(status='WAITING_RESOURCE',started=False,queue_created=False));print('WAITING_RESOURCE_NO_QUEUE');return
        gpu=max(good,key=lambda g:float(g[4]));cpu=min(cpus,key=lambda i:resources['cpu_percent'][i])
        guard="from pathlib import Path;r=Path(%r);print(int(r.exists()))"%REMOTE
        if b.ssh.execute(c,b.PYTHON+' -B -c '+shlex.quote(guard)).strip()!='0':raise ValueError('remote output already exists')
        sf=c.open_sftp();b.ssh.parents(sf,REMOTE);sf.put(str(O/'payload.zip'),REMOTE+'/payload.zip');sf.close()
        code="from pathlib import Path;import hashlib,zipfile;r=Path(%r);assert hashlib.sha256((r/'payload.zip').read_bytes()).hexdigest()==%r;zipfile.ZipFile(r/'payload.zip').extractall(r);print('PAYLOAD_SHA_PASS')"%(REMOTE,sha(O/'payload.zip'))
        b.ssh.execute(c,b.PYTHON+' -B -c '+shlex.quote(code))
        test="import sys,unittest;sys.path.insert(0,%r);r=unittest.TextTestRunner(verbosity=2).run(unittest.defaultTestLoader.loadTestsFromNames(['test_economic_shortlist_phaseA']));raise SystemExit(not r.wasSuccessful())"%(REMOTE+'/code/scripts/tests')
        log=b.ssh.execute(c,b.PYTHON+' -B -c '+shlex.quote(test));(O/'remote_datafree_tests.log').write_text(log,encoding='utf-8')
        worker=REMOTE+'/code/scripts/static_profit/economic_shortlist_phaseA.py'
        cmd=[b.PYTHON,'-B',worker,'--plan',REMOTE+'/plan.json','--out',REMOTE+'/outputs','--extension',WME]
        collect="""from pathlib import Path
import hashlib,json
r=Path(%r);files={}
for p in (r/'outputs').rglob('*'):
 if p.is_file():files[p.relative_to(r).as_posix()]=hashlib.sha256(p.read_bytes()).hexdigest()
(r/'output_manifest.json').write_text(json.dumps(files))"""%REMOTE
        job=['#!/bin/bash','set -u','ulimit -c 0','unset STATIC_PROFIT_SCOPE_FILE',
            f'export JAX_PLATFORMS=cuda CUDA_VISIBLE_DEVICES={gpu[0]} XLA_PYTHON_CLIENT_PREALLOCATE=false XLA_PYTHON_CLIENT_MEM_FRACTION=0.125',
            'export OMP_NUM_THREADS=1 OPENBLAS_NUM_THREADS=1 MKL_NUM_THREADS=1 XLA_FLAGS=--xla_gpu_autotune_level=4',
            'date -u +%FT%TZ > '+REMOTE+'/started_utc.txt',
            'nvidia-smi --query-gpu=timestamp,index,uuid,memory.used,memory.free,utilization.gpu --format=csv -l 5 > '+REMOTE+'/shared_gpu_load.csv 2>&1 &',
            'sampler=$!',f'timeout 1800s nice -n 10 taskset -c {cpu} '+shlex.join(cmd)+' > '+REMOTE+'/run.log 2>&1',
            'code=$?','printf "%s\\n" "$code" > '+REMOTE+'/process.exit.original','kill "$sampler" 2>/dev/null || true','wait "$sampler" 2>/dev/null || true',
            'date -u +%FT%TZ > '+REMOTE+'/finished_utc.txt',b.PYTHON+' -B -c '+shlex.quote(collect),
            'printf "%s\\n" "$code" > '+REMOTE+'/run.exit','exit "$code"','']
        (O/'job.sh').write_bytes(('\n'.join(job)).encode());sf=c.open_sftp();sf.put(str(O/'job.sh'),REMOTE+'/job.sh');sf.close()
        if b.ssh.execute(c,'tmux has-session -t '+SESSION+' 2>/dev/null; echo $?').strip()=='0':raise ValueError('owned tmux already running')
        b.ssh.execute(c,'tmux new-session -d -s '+SESSION+' bash '+shlex.quote(REMOTE+'/job.sh'))
        save(O/'started.json',dict(remote=REMOTE,session=SESSION,cpu=cpu,GPU=gpu,command=cmd,cap_s=1800,started_utc=datetime.datetime.now(datetime.timezone.utc).isoformat(),main_retries=0))
        print(json.dumps(dict(status='STARTED_ONCE_PHASE_A',CPU=cpu,GPU=gpu,cap_s=1800)))
    finally:c.close()


def status(pull=False):
    c,_=b.ssh.connect(ROOT/'.vscode/sftp.json')
    try:
        code="""from pathlib import Path
import json
r=Path(%r);out=r/'outputs'
print(json.dumps(dict(done=(r/'run.exit').exists(),exit=(r/'run.exit').read_text() if (r/'run.exit').exists() else None,
contexts_completed=len(list(out.glob('context_*_complete.json'))),tail=(r/'run.log').read_text()[-1400:] if (r/'run.log').exists() else '')))"""%REMOTE
        state=json.loads(b.ssh.execute(c,b.PYTHON+' -B -c '+shlex.quote(code)));print(json.dumps(state))
        if not pull or not state['done']:return
        sf=c.open_sftp()
        for name in ['run.log','run.exit','process.exit.original','started_utc.txt','finished_utc.txt','output_manifest.json','shared_gpu_load.csv']:
            sf.get(REMOTE+'/'+name,str(O/name))
        for name,h in read(O/'output_manifest.json').items():
            p=O/name;p.parent.mkdir(parents=True,exist_ok=True)
            if not p.exists():sf.get(REMOTE+'/'+name,str(p))
            assert sha(p)==h,name
        sf.close();save(O/'download_verification.json',dict(status='PASS_SHA',files=len(read(O/'output_manifest.json')),exit_code=int(state['exit'])))
    finally:c.close()


if __name__=='__main__':
    p=argparse.ArgumentParser();p.add_argument('action',choices=['register','start','status','pull']);a=p.parse_args()
    {'register':register,'start':start,'status':status,'pull':lambda:status(True)}[a.action]()
