"""One authorized mask20 collection on an idle5090, preserving prior studies."""
import argparse
import datetime
import hashlib
import json
from pathlib import Path
import shlex
import zipfile
import static_profit_remote as b
from heatmap_refresh_remote import probe

E,ROOT=b.EXT,b.ROOT
O=E/'results/static_delivery/profit_preference_collection_20261022'
PLAN=E/'configs/static_delivery/profit_preference_collection_execution_v1.json'
POLICY=E/'configs/static_delivery/profit_preference_collection_access_v1.json'
REMOTE='/home/hzeng/project/MASKCO-Main/C-VRP_Cold-chainVehicleRoutingProblem/research/profit_preference_collection_20261022/collect01'
WORK=REMOTE+'/workspace';L=O/'remote/collect01';SESSION='maskco_profit_preference_collect01'
CASES=('r101','r201','rc101','rc201');COND=dict(profile='main_Product1',minimum_quality=.8,value_multiplier=1)


def sha(p):return hashlib.sha256(Path(p).read_bytes()).hexdigest()
def read(p):return json.loads(Path(p).read_text(encoding='utf-8'))
def save(p,x):
    p=Path(p);p.parent.mkdir(parents=True,exist_ok=True)
    with p.open('x',encoding='utf-8') as f:json.dump(x,f,indent=2,ensure_ascii=False,allow_nan=False)


def register():
    if PLAN.exists():raise ValueError('already registered')
    context_file=E/'configs/static_delivery/profit_preference_collection_contexts_draft_v1.json'
    draft=read(context_file);source=E/draft['source'];assert sha(source)==draft['source_sha256']
    archived=read(E/'results/static_delivery/algorithm_mechanism_archives/maskco_profit_preference_preparation_v1/MANIFEST.json')
    assert sha(context_file)==archived[context_file.relative_to(E).as_posix()]
    contexts=draft['contexts'];assert len(contexts)==26
    assert {c:sum(r['case']==c for r in contexts) for c in CASES}==dict(zip(CASES,(6,7,6,7)))
    prior=read(E/'configs/static_delivery/training_signal_execution_v1.json')
    teachers=E/prior['teachers'];assert sha(teachers)==prior['teachers_sha256']
    records=read(teachers);old=read(E/'results/static_delivery/teacher4_pair_20261022/control_teachers.json')
    mapping=dict(zip((2,74,140,188),CASES))
    for idx,case in mapping.items():
        row=next(r for r in records if r['task']['case']==case)
        assert row==old[idx] and row['task']['condition']==COND
    meta=E/prior['checkpoint_local_metadata'];checkpoint=prior['checkpoint']
    assert sha(meta)==checkpoint['sha256']['checkpoint.json']
    assert read(meta)['steps']==1440
    allowed=[dict(case=c,fold=0,role='train') for c in CASES]
    policy=dict(schema='static-profit-scope-v1',status='ACTIVE_ACCESS_POLICY',scope_id='MASKCO-PREFERENCE-COLLECT-v1',
        allowed=allowed,operations=['infer','search'],artifacts=[
            dict(kind='checkpoint',path=checkpoint['path']+'/checkpoint.json',sha256=sha(meta),tasks=read(meta)['metadata']['training_tasks']),
            dict(kind='teachers',path=WORK+'/'+teachers.relative_to(ROOT).as_posix(),sha256=sha(teachers),tasks=allowed)])
    save(POLICY,policy)
    names=['scripts/static_profit/preference_collection.py','scripts/static_profit/run_preference_collection.py',
        'scripts/static_profit/profit_core.py','scripts/static_profit/profit_neural.py','scripts/static_profit/profit_search.py',
        'scripts/static_profit/profit_preference.py','scripts/static_profit/experiment_scope.py','tools/gvns_replay_engineering.py',
        'tools/preflight_publication_model_v1.py','comparisons/static_coldchain/adapters/publication_model_v1.py',
        'comparisons/static_coldchain/adapters/publication_model_v1_strict.py','scripts/tests/test_preference_collection.py']
    save(PLAN,dict(protocol='MASKCO-MASK20-PREFERENCE-COLLECTION-v1',status='ACTIVE_COLLECTION_ONLY',contexts=contexts,
        source_context_list=context_file.relative_to(E).as_posix(),source_context_list_sha256=sha(context_file),
        condition=COND,teachers=teachers.relative_to(E).as_posix(),teachers_sha256=sha(teachers),checkpoint=checkpoint,
        arms=['trained_top8','gumbel1','gumbel2','gumbel3','gumbel4','gumbel5','gumbel6','distance_top8'],
        sampler=dict(implementation='NumPy Generator PCG64(SeedSequence([1000,context_index,arm1to6,insertion_step0to19,customer_id]))',
            scores='heat[a,i]+heat[i,b]-heat[a,b]+Gumbel(0,1)',temperature=1,
            replacement=False,ties='route index then insertion position',eligible_positions='same capacity-pruned existing-route positions as InsertionIndex',
            singleton='always exact evaluated once per pending customer query, unchanged',fallback=False),
        repair='original vectorized regret2: true best2 gain difference, customer tie -id; no feedback',
        order='original26 CE exposure step order, then fixed arm order0..7; fresh candidate caches',
        counts=dict(max_attempts=208,max_complete_repairs=208,max_forwards=26,repair_s=10,exact_candidate_requests_per_repair=4096,
            route_requests_global=1100000,total_s=3600,
            exact_candidate_definition='each shortlisted insertion, singleton, and final complete-candidate evaluation; old-route baselines and audit route passes additionally count globally',
            global_definition='cached requests incl hits + independent raw routes + backward/forward audit route requests + independent money route rebuilds'),
        timing='first model forward includes JIT; shared feature/forward setup and checkpoint load charged to total3600; each repair cache-clear through independent audit within10; export charged to total',
        admission=dict(each_case_eligible_contexts_at_least=6,total_near10_eligible_contexts_at_least=8,
            sameK=True,distinct_complete_reconstructions=True,U_difference_EPS=1e-7,no_symmetric_energy_collision=True,
            pool_best='all distinct complete feasible audited reconstructed candidates; not source anchor',complete_run_required=True),
        diagnostics=dict(score='100 customer row normalized symmetric target logsoftmax energy; NumPyfloat64 from same saved model logits',
            score_tie_EPS=1e-9,accuracy='strict; ties separately and tie-half as secondary',
            aggregation='pairs within context; contexts within original case; original-case macro; no independent pair inference'),
        policy=POLICY.relative_to(E).as_posix(),source_sha256={n:sha(E/n) for n in names},
        training=False,performance_search=False,validation_added=0,parent='maskco_base',parent_used=12,
        retries=0,formal_seeds=[],outer_test=False,monitor='PAUSED',teacher4='STOP',refresh='STOP',WM='STOP',m1='STOP',GVNS='NO_MORE_PERFORMANCE_ITERATION'))
    PLAN.with_suffix('.sha256').write_text(sha(PLAN)+'\n',encoding='ascii')
    save(O/'budget_admission.json',dict(parent='maskco_base',before=12,after=12,validation_added=0,training_updates=0,
        performance_searches=0,collection_reconstructions_at_most=208,forwards_at_most=26,plan_sha256=sha(PLAN),retries=0))
    print(json.dumps(dict(status='REGISTERED_COLLECTION_ONLY',contexts=26,max_attempts=208)))


def snapshot(client,settings):
    x=probe(client,settings['remotePath']);pids=[int(r.split(',')[1]) for r in x['compute_apps'].splitlines() if r.strip()]
    code='import psutil,json;pids=%r;out=[]\nfor pid in pids:\n try:\n  p=psutil.Process(pid);out.append(dict(pid=pid,name=p.name(),exe=p.exe(),cmdline=p.cmdline()))\n except (psutil.NoSuchProcess,psutil.AccessDenied):out.append(dict(pid=pid,unresolved=True))\nprint(json.dumps(out))'%pids
    x['gpu_process_details']=json.loads(b.ssh.execute(client,b.PYTHON+' -B -c '+shlex.quote(code)))
    system={r['pid'] for r in x['gpu_process_details'] if r.get('exe')=='/usr/libexec/gnome-remote-desktop-daemon' and r.get('cmdline')==['/usr/libexec/gnome-remote-desktop-daemon']}
    gpus=[r.split(', ') for r in x['gpu_summary'].strip().splitlines()]
    available=[]
    for g in gpus:
        apps=[int(r.split(',')[1]) for r in x['compute_apps'].splitlines() if r.split(',')[0].strip()==g[2]]
        if '5090' in g[1] and float(g[4])>=16000 and float(g[5])<=30 and all(pid in system for pid in apps):available.append(g)
    cores=[i for i in x['affinity'] if i<92 and x['cpu_percent'][i]<10]
    x['qualified_gpus']=available;x['qualified_cpu']=cores[-1] if cores else None
    x['system_default_pids']=sorted(system);x['created_utc']=datetime.datetime.now(datetime.timezone.utc).isoformat()
    return x


def stage():
    L.mkdir(parents=True,exist_ok=False);plan=read(PLAN)
    files=set((E/'scripts/static_profit').glob('*.py'))|set((ROOT/'MASKCO_code').rglob('*.py'))
    files.update(E/n for n in plan['source_sha256'])
    files.update([PLAN,PLAN.with_suffix('.sha256'),POLICY,E/'scripts/project_paths.py',E/plan['teachers'],
        E/'configs/static_delivery/publication_model_v1.json',E/'tools/preference_collection_study.py',
        E/'results/static_delivery/publication_protocol_v1_preflight_20261021/geometry_folds.json',
        E/'results/static_delivery/publication_protocol_v1_scientific_freeze_20261021/FREEZE_LOCK.json'])
    root=E/read(E/'configs/static_delivery/publication_model_v1.json')['dataset']['root']
    files.update(p for p in root.glob('*.txt') if p.stem.lower() in CASES)
    manifest={p.relative_to(ROOT).as_posix():sha(p) for p in sorted(files)}
    with zipfile.ZipFile(L/'payload.zip','x',zipfile.ZIP_DEFLATED) as z:
        for name in manifest:z.write(ROOT/name,name)
        z.writestr('payload_manifest.json',json.dumps(manifest))
    c,_=b.ssh.connect(ROOT/'.vscode/sftp.json')
    try:
        s=c.open_sftp()
        try:
            try:s.lstat(REMOTE)
            except FileNotFoundError:b.ssh.parents(s,REMOTE)
            else:raise ValueError('remote exists; no duplicate stage')
            s.put(str(L/'payload.zip'),REMOTE+'/payload.zip')
        finally:s.close()
        code="""import pathlib,zipfile,json,hashlib
r=pathlib.Path(%r);w=r/'workspace';w.mkdir()
with zipfile.ZipFile(r/'payload.zip') as z:z.extractall(w)
m=json.loads((w/'payload_manifest.json').read_text());assert all(hashlib.sha256((w/n).read_bytes()).hexdigest()==h for n,h in m.items());print(len(m))"""%REMOTE
        n=b.ssh.execute(c,b.PYTHON+' -B -c '+shlex.quote(code))
        save(L/'stage.json',dict(remote=REMOTE,manifest=manifest,files_verified=int(n)))
        ext=WORK+'/'+E.name
        test_code="""import sys,unittest,json
sys.path.insert(0,%r);sys.path.insert(0,%r);sys.path.insert(0,%r)
from project_paths import validate_layout
validate_layout()
from unittest.mock import patch
import profit_core,experiment_scope
with patch.object(profit_core,'load_original',side_effect=AssertionError('data-free only')) as reader,patch.object(experiment_scope,'artifact_json',side_effect=AssertionError('no artifact read')) as artifact:
 import run_preference_collection
 r=unittest.TextTestRunner(verbosity=2).run(unittest.defaultTestLoader.loadTestsFromName('test_preference_collection'))
 assert reader.call_count==artifact.call_count==0
 print(json.dumps(dict(tests=r.testsRun,failures=len(r.failures),errors=len(r.errors),original_reads=0,weight_reads=0,searches=0)))
 if not r.wasSuccessful():raise SystemExit(1)
"""%(ext+'/scripts',ext+'/scripts/static_profit',ext+'/scripts/tests')
        command='JAX_PLATFORMS=cpu OMP_NUM_THREADS=1 OPENBLAS_NUM_THREADS=1 MKL_NUM_THREADS=1 '+b.PYTHON+' -B -c '+shlex.quote(test_code)
        result=b.ssh.execute(c,command+' 2>&1')
        (L/'preflight_tests.log').write_text(result,encoding='utf-8');test=json.loads(result.strip().splitlines()[-1]);save(L/'preflight_tests.json',test)
        print(result)
    finally:c.close()


def start():
    if (L/'started.json').exists():raise ValueError('already started; zero retries')
    assert read(L/'preflight_tests.json')['failures']==read(L/'preflight_tests.json')['errors']==0
    for name,h in read(PLAN)['source_sha256'].items():assert sha(E/name)==h,name
    c,s=b.ssh.connect(ROOT/'.vscode/sftp.json')
    try:
        snap=snapshot(c,s);save(L/('resources_'+datetime.datetime.now().strftime('%H%M%S%f')+'.json'),snap)
        if not snap['qualified_gpus'] or snap['qualified_cpu'] is None or snap['available_memory_GB']<8 or snap['disk_free_GB']<10:
            print(json.dumps(dict(status='WAITING_NOT_STARTED',gpu=snap['gpu_summary'],processes=snap['gpu_process_details'])));return
        if b.ssh.execute(c,'tmux has-session -t '+SESSION+' 2>/dev/null; echo $?').strip()=='0':raise ValueError('owned session exists')
        gpu=snap['qualified_gpus'][0];cpu=snap['qualified_cpu'];ext=WORK+'/'+E.name
        command=[b.PYTHON,'-B',ext+'/scripts/static_profit/run_preference_collection.py','--plan',ext+'/'+PLAN.relative_to(E).as_posix(),'--out',REMOTE+'/outputs/collection']
        collect="import pathlib,json,hashlib;r=pathlib.Path(%r);m={p.relative_to(r).as_posix():hashlib.sha256(p.read_bytes()).hexdigest() for p in (r/'outputs').rglob('*') if p.is_file()};(r/'output_manifest.json').write_text(json.dumps(m))"%REMOTE
        script='\n'.join(['#!/bin/bash','set -u','ulimit -c 0',
            'export JAX_PLATFORMS=cuda XLA_PYTHON_CLIENT_PREALLOCATE=false OMP_NUM_THREADS=1 OPENBLAS_NUM_THREADS=1 MKL_NUM_THREADS=1',
            'export CUDA_VISIBLE_DEVICES='+gpu[0]+' XLA_PYTHON_CLIENT_MEM_FRACTION=0.35',
            'export XLA_FLAGS=--xla_gpu_autotune_level=4',
            'export STATIC_PROFIT_SCOPE_FILE='+shlex.quote(ext+'/'+POLICY.relative_to(E).as_posix()),
            'export JAX_COMPILATION_CACHE_DIR='+shlex.quote(REMOTE+'/compile_cache'),'cd '+shlex.quote(WORK),
            'date -u +%FT%TZ > '+REMOTE+'/started_utc.txt',
            'timeout 3600s nice -n 10 taskset -c '+str(cpu)+' '+shlex.join(command)+' > '+REMOTE+'/run.log 2>&1',
            'code=$?','printf "%s\\n" "$code" > '+REMOTE+'/process.exit.original',
            b.PYTHON+' -B -c '+shlex.quote(collect),
            'printf "%s\\n" "$code" > '+REMOTE+'/run.exit','date -u +%FT%TZ > '+REMOTE+'/finished_utc.txt',''])
        (L/'job.sh').write_bytes(script.encode())
        sftp=c.open_sftp();sftp.put(str(L/'job.sh'),REMOTE+'/job.sh');sftp.close()
        final=snapshot(c,s);save(L/'launch_resources.json',final)
        assert any(g[2]==gpu[2] for g in final['qualified_gpus']) and final['cpu_percent'][cpu]<10,'resources changed; no launch'
        b.ssh.execute(c,'tmux new-session -d -s '+SESSION+' bash '+shlex.quote(REMOTE+'/job.sh'))
        save(L/'started.json',dict(remote=REMOTE,session=SESSION,cpu=cpu,gpu=gpu,command=command,cap_s=3600,
             created_utc=datetime.datetime.now(datetime.timezone.utc).isoformat(),plan_sha256=sha(PLAN),zero_retries=True))
        print(json.dumps(dict(status='STARTED_ONCE',gpu=gpu,cpu=cpu,cap_s=3600)))
    finally:c.close()


def status(pull=False):
    c,_=b.ssh.connect(ROOT/'.vscode/sftp.json')
    try:
        code="""import pathlib,json
r=pathlib.Path(%r);done=(r/'run.exit').exists();p=r/'run.log';text=p.read_text() if p.exists() else ''
print(json.dumps(dict(done=done,exit=(r/'run.exit').read_text().strip() if done else None,tail=text[-4000:])))"""%REMOTE
        state=json.loads(b.ssh.execute(c,b.PYTHON+' -B -c '+shlex.quote(code)));print(json.dumps(state))
        if not pull or not state['done']:return
        s=c.open_sftp();s.get(REMOTE+'/output_manifest.json',str(L/'output_manifest.json'));m=read(L/'output_manifest.json')
        for name in ['run.log','run.exit','process.exit.original','started_utc.txt','finished_utc.txt']+list(m):
            target=L/name;target.parent.mkdir(parents=True,exist_ok=True)
            if not target.exists():s.get(REMOTE+'/'+name,str(target))
            if name in m:assert sha(target)==m[name],name
        s.close();save(L/'download_verification.json',dict(files=len(m),all_SHA_match=True))
    finally:c.close()


def verify():
    """Independent readback audit, charged to the same global route and wall caps."""
    assert (L/'run.exit').read_text().strip()=='0'
    record=read(L/'started.json');c,settings=b.ssh.connect(ROOT/'.vscode/sftp.json');remote=REMOTE+'/audit01'
    try:
        resources=b.resource_probe(c);cpu=record['cpu']
        if resources['cpu_percent'][cpu]>=10:
            cpu=next(i for i in resources['affinity'] if i<92 and resources['cpu_percent'][i]<10)
        save(L/'audit_resources.json',dict(cpu=cpu,resources=resources,gpu=False))
        s=c.open_sftp()
        try:
            try:s.lstat(remote)
            except FileNotFoundError:b.ssh.parents(s,remote)
            else:raise ValueError('audit namespace exists; no duplicate audit')
            s.put(str(E/'tools/verify_preference_collection.py'),remote+'/verify_preference_collection.py')
        finally:s.close()
        ext=WORK+'/'+E.name
        remaining_code="import pathlib,datetime,time;r=pathlib.Path(%r);start=datetime.datetime.fromisoformat((r/'started_utc.txt').read_text().strip().replace('Z','+00:00')).timestamp();print(max(0,int(start+3600-time.time())))"%REMOTE
        remaining=int(b.ssh.execute(c,b.PYTHON+' -B -c '+shlex.quote(remaining_code)));assert remaining>30
        cmd=[b.PYTHON,'-B',remote+'/verify_preference_collection.py','--remote',REMOTE,'--plan',ext+'/'+PLAN.relative_to(E).as_posix(),'--out',remote+'/outputs']
        manifest="import pathlib,json,hashlib;r=pathlib.Path(%r);m={p.relative_to(r).as_posix():hashlib.sha256(p.read_bytes()).hexdigest() for p in (r/'outputs').glob('*') if p.is_file()};(r/'output_manifest.json').write_text(json.dumps(m))"%remote
        script='\n'.join(['#!/bin/bash','export JAX_PLATFORMS=cpu OMP_NUM_THREADS=1 OPENBLAS_NUM_THREADS=1 MKL_NUM_THREADS=1',
            'export PYTHONPATH='+shlex.quote(ext+'/scripts:'+ext+'/scripts/static_profit:'+ext+'/tools'),
            'timeout '+str(remaining)+'s nice -n 10 taskset -c '+str(cpu)+' '+shlex.join(cmd)+' > '+remote+'/audit.log 2>&1',
            'code=$?',b.PYTHON+' -B -c '+shlex.quote(manifest),'printf "%s\\n" "$code" > '+remote+'/audit.exit',''])
        (L/'audit.sh').write_bytes(script.encode());s=c.open_sftp();s.put(str(L/'audit.sh'),remote+'/audit.sh');s.close()
        b.ssh.execute(c,'tmux new-session -d -s maskco_preference_readback_audit bash '+shlex.quote(remote+'/audit.sh'))
        save(L/'audit_started.json',dict(remote=remote,cpu=cpu,threads=1,gpu=False,remaining_original_wall_cap_s=remaining,
            source_sha256=sha(E/'tools/verify_preference_collection.py'),route_requests_before=read(L/'outputs/collection/completion.json')['requests']['route_requests'],
            route_request_limit=1100000,new_candidate_generation=0,model_forwards=0))
        print(json.dumps(dict(status='READBACK_AUDIT_STARTED',cpu=cpu,remaining_s=remaining)))
    finally:c.close()


def pull_audit():
    c,_=b.ssh.connect(ROOT/'.vscode/sftp.json');remote=REMOTE+'/audit01'
    try:
        code="import pathlib,json;r=pathlib.Path(%r);print(json.dumps(dict(done=(r/'audit.exit').exists(),exit=(r/'audit.exit').read_text() if (r/'audit.exit').exists() else None,log=(r/'audit.log').read_text()[-7000:] if (r/'audit.log').exists() else '')))"%remote
        result=json.loads(b.ssh.execute(c,b.PYTHON+' -B -c '+shlex.quote(code)));print(json.dumps(result))
        if not result['done']:return
        target=L/'audit01';target.mkdir(exist_ok=True);s=c.open_sftp();s.get(remote+'/output_manifest.json',str(target/'output_manifest.json'))
        m=read(target/'output_manifest.json')
        for name in ['audit.log','audit.exit']+list(m):
            p=target/name;p.parent.mkdir(parents=True,exist_ok=True)
            if not p.exists():s.get(remote+'/'+name,str(p))
            if name in m:assert sha(p)==m[name]
        s.close();save(target/'download_verification.json',dict(files=len(m),all_SHA_match=True))
    finally:c.close()


if __name__=='__main__':
    p=argparse.ArgumentParser();p.add_argument('action',choices=['register','stage','start','status','pull','verify','pull_audit']);a=p.parse_args()
    status(a.action=='pull') if a.action in ('status','pull') else globals()[a.action]()
