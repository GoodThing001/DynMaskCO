"""One registered paired teacher-label training job, serial train-only evaluation."""
import argparse
import copy
import datetime
import io
import json
from pathlib import Path
import shlex
import sys
import unittest
from unittest.mock import patch
import zipfile
sys.path.insert(0,str(Path(__file__).resolve().parent))
from training_signal_study import E,ROOT,CASES,CONDITION,read,save,sha,csvout
O=E/'results/static_delivery/teacher4_pair_20261022'
PLAN=E/'configs/static_delivery/teacher4_pair_execution_v1.json'
TRAIN=E/'configs/static_delivery/teacher4_pair_train_access_v1.json'
FOUR=E/'configs/static_delivery/teacher4_pair_four_access_v1.json'
REMOTE='/home/hzeng/project/MASKCO-Main/C-VRP_Cold-chainVehicleRoutingProblem/research/teacher4_pair_20261022/pair01'
WORK=REMOTE+'/workspace'
L=O/'remote/pair01'
SESSION='maskco_teacher4_pair_20261022_pair01'

def register():
    from teacher4_pair import compare_teacher_rows,INDICES
    if O.exists() or PLAN.exists():raise ValueError('paired study already registered')
    draft=read(E/'configs/static_delivery/training_signal_next_teacher_draft_v1.json')
    source=E/draft['teacher_control']['source'];assert sha(source)==draft['teacher_control']['sha256']
    control=read(source);candidate=copy.deepcopy(control)
    for index,ref in zip(INDICES,draft['teacher_candidate']['replacements']):
        p=E/ref['source'];assert sha(p)==ref['sha256'];r=read(p)
        assert r['task']==control[index]['task'] and r['task']['condition']==CONDITION and r['seed']==1000
        candidate[index]['routes']=r['routes'];candidate[index]['evaluation']=r['final']
        candidate[index]['origin']='fixed m1 original_ALNS seed1000, strict60s audited incumbent'
        candidate[index]['replacement_source']=ref
    direct=compare_teacher_rows(control,candidate);assert len(control)==228
    gain=sum(candidate[i]['evaluation']['net_benefit_U']-control[i]['evaluation']['net_benefit_U'] for i in INDICES)/4
    assert abs(gain-306.768181)<1e-6
    O.mkdir(parents=True);files={}
    for arm,rows in (('control',control),('candidate',candidate)):
        file=O/(arm+'_teachers.json');save(file,rows);files[arm]=file.relative_to(E).as_posix()
    tasks=[r['task'] for r in control];cases=sorted({r['case'] for r in tasks});assert len(cases)==38
    assert all(r['fold']==0 and r['role']=='train' for r in tasks)
    train=dict(schema='static-profit-scope-v1',scope_id='teacher4-pair-train-v1',status='ACTIVE_ACCESS_POLICY',
        allowed=[dict(fold=0,role='train',case=c) for c in cases],operations=['train'],
        artifacts=[dict(kind='teachers',path=WORK+'/'+(E/name).relative_to(ROOT).as_posix(),sha256=sha(E/name),tasks=tasks) for name in files.values()])
    save(TRAIN,train)
    four=dict(schema='static-profit-scope-v1',scope_id='teacher4-pair-four-v1',status='ACTIVE_ACCESS_POLICY',
        allowed=[dict(fold=0,role='train',case=c) for c in CASES],operations=['initialize','warmup','infer','search'],artifacts=[])
    save(FOUR,four)
    prior=read(E/'configs/static_delivery/training_signal_execution_v1.json')
    manifest=read(E/'results/static_delivery/training_signal_20261022/remote/signal01/output_manifest.json')
    diag=[]
    for i,r in enumerate(prior['runs']):
        name=f'outputs/signal/forward_{i:02d}.npz';p=E/'results/static_delivery/training_signal_20261022/remote/signal01'/name
        assert sha(p)==manifest[name]
        diag.append(dict(case=r['case'],pair=r['pair'],mask=r['mask'],source=p.relative_to(E).as_posix(),sha256=manifest[name]))
    schedule_path=E/draft['paired_training']['original_sample_schedule'];assert sha(schedule_path)==draft['paired_training']['schedule_sha256']
    schedule=read(schedule_path)['teacher_indices'];assert [schedule.count(i) for i in INDICES]==[6,7,6,7]
    runs=[]
    for ci,c in enumerate(CASES):
        for si,seed in enumerate((1000,1001)):
            pair=2*ci+si
            for arm in (('control','candidate') if pair%2==0 else ('candidate','control')):
                runs.append(dict(case=c,seed=seed,model_arm=arm,pair=pair))
    names=['profit_core.py','profit_neural.py','profit_search.py','timed_search.py','heatmap_refresh.py',
           'training_signal.py','training_data.py','teacher4_pair.py','run_teacher4_pair.py','experiment_scope.py','crossfold.py']
    save(PLAN,dict(protocol='MASKCO-TEACHER4-PAIRED-EXEC-v1',status='ACTIVE_ONE_SHOT',draft= 'configs/static_delivery/training_signal_next_teacher_draft_v1.json',
        draft_sha256=sha(E/'configs/static_delivery/training_signal_next_teacher_draft_v1.json'),steps=1440,cases=CASES,training_cases=cases,
        teacher_files=files,teacher_file_sha256={arm:sha(E/name) for arm,name in files.items()},teacher_comparison=direct,
        label_mean_gain_U=gain,exposure=[6,7,6,7],schedule=schedule,train_policy=TRAIN.relative_to(E).as_posix(),four_policy=FOUR.relative_to(E).as_posix(),
        policies_sha256={p.name:sha(p) for p in (TRAIN,FOUR)},diagnostic_runs=diag,runs=runs,
        train=dict(initialization_seed=1000,steps_each=1440,arms=['control','candidate'],precision='default',
            mask20_seed=1000,sample_order='shuffled',learning_rate=1e-4,weight_decay=1e-4,loss='original uniform customer CE',
            checkpoints='final1440 only',cap_s_each=1800,training_data_preprocessing='common paired batches; setup/warmup separately charged to total cap'),
        diagnostic=dict(calls=128,common_input_and_labels='same64 immutable prior input/teacher-label arrays for both models',warmup_extra_calls=2),
        search=dict(cells=16,seconds=60,remove=10,topk=8,predictor='compiled',precision='highest',repair='vectorized exact regret2',
            fallback=False,accept='strict improvement after independent audit',implementation='existing base control execute_cell(initial_only); no heatmap refresh',order='AB/BA four pairs each'),
        runtime=dict(gpu=1,cpu=1,threads=1,serial=True,total_cap_s=5400,main_retries=0),
        gates=dict(mean_delta_U_strictly_greater_than=1,positive_case_means_at_least=3,integrity_required=True),
        source_sha256={n:sha(E/'scripts/static_profit'/n) for n in names},parent='maskco_base',parent_validation_used=12,new_validation=0,
        formal_test_open=False,formal_seeds=[],WM='STOP',m1='STOP',refresh5='STOP',GVNS='ENGINEERING_CANDIDATE_NO_PERFORMANCE_ITERATION',monitor='PAUSED'))
    PLAN.with_suffix('.sha256').write_text(sha(PLAN)+'\n',encoding='ascii')
    save(O/'budget_admission.json',dict(parent='maskco_base',before=12,after=12,new_validation=0,optimizer_updates=2880,diagnostic_forwards=128,search_cells=16,
        formal_seeds=[],outer_test=False,automatic_retry=False,plan_sha256=sha(PLAN)))
    print(json.dumps(dict(status='REGISTERED_TEACHER4_PAIR',records=direct,label_gain_U=gain,exposure=[6,7,6,7],search_cells=16)))

def tests():
    import os
    os.environ.pop('STATIC_PROFIT_SCOPE_FILE',None);sys.path.insert(0,str(E/'scripts/tests'))
    import profit_core
    stream=io.StringIO();suite=unittest.defaultTestLoader.loadTestsFromName('test_teacher4_pair')
    with patch.object(profit_core,'load_original',side_effect=AssertionError('no real data')) as reader,patch.object(profit_core,'nearest_neighbour_witness',side_effect=AssertionError('no initialization')) as init:
        r=unittest.TextTestRunner(stream=stream,verbosity=2).run(suite);assert reader.call_count==init.call_count==0
    save(O/'tests/result.json',dict(tests=r.testsRun,failures=len(r.failures),errors=len(r.errors),real_instance_reads=0,real_initializations=0,real_training_updates=0))
    (O/'tests/tests.log').write_text(stream.getvalue(),encoding='utf-8');print(stream.getvalue())
    if not r.wasSuccessful():raise SystemExit(1)

def remote_action(action,gpu=None,uuid=None):
    import static_profit_remote as b
    from heatmap_refresh_remote import probe
    plan=read(PLAN);assert sha(PLAN)==PLAN.with_suffix('.sha256').read_text().split()[0]
    c,settings=b.ssh.connect(ROOT/'.vscode/sftp.json');L.mkdir(parents=True,exist_ok=True)
    try:
        if action=='status':
            print(b.ssh.execute(c,'if test -f '+REMOTE+'/run.exit; then cat '+REMOTE+'/run.exit; else echo RUNNING; fi; tail -n 5 '+REMOTE+'/run.log'));return
        if action=='pull':
            sftp=c.open_sftp()
            for n in ('run.exit','run.log','job.sh','output_manifest.json'):sftp.get(REMOTE+'/'+n,str(L/n))
            m=read(L/'output_manifest.json');large=[]
            for n,h in m.items():
                # Keep newly trained weight/optimizer bytes on server, with fixed identities.
                if n.endswith('/weights.npz') or n.endswith('/optimizer.npz'):large.append(dict(path=n,sha256=h));continue
                t=L/n;t.parent.mkdir(parents=True,exist_ok=True);sftp.get(REMOTE+'/'+n,str(t));assert sha(t)==h,n
            sftp.close();save(O/'download.json',dict(exit_code=int((L/'run.exit').read_text()),verified_files=len(m)-len(large),remote_checkpoints=large));print(json.dumps(read(O/'download.json')));return
        resources=probe(c,settings['remotePath'])
        if action in ('probe','resource-snapshot'):
            path=O/'resource_preflight.json' if action=='probe' else O/'resource_snapshots'/(datetime.datetime.now(datetime.timezone.utc).strftime('%Y%m%dT%H%M%S%fZ')+'.json')
            save(path,resources);print(json.dumps({k:resources[k] for k in ('gpu_summary','compute_apps','available_memory_GB','disk_free_GB')}));return
        if (L/'started.json').exists() or (L/'payload.zip').exists():raise ValueError('already staged; main retry forbidden')
        test=read(O/'tests/result.json');assert test['tests']==6 and test['failures']==test['errors']==0
        for n,h in plan['source_sha256'].items():assert sha(E/'scripts/static_profit'/n)==h,n
        system_residents=[]
        def qualify(r):
            g=next(x.split(', ') for x in r['gpu_summary'].splitlines() if int(x.split(',')[0])==gpu)
            assert g[2]==uuid and '5090' in g[1] and float(g[4])>=16000 and float(g[5])<=30
            for x in r['compute_apps'].splitlines():
                fields=[s.strip() for s in x.split(',')]
                if fields[0]!=uuid:continue
                pid=int(fields[1])
                code='import psutil;print(psutil.Process(%d).name())'%pid
                name=b.ssh.execute(c,b.PYTHON+' -B -c '+shlex.quote(code)).strip()
                assert name=='gnome-remote-desktop-daemon', 'resident compute task on selected GPU: '+name
                system_residents.append(dict(pid=pid,name=name,gpu_uuid=uuid,gpu_MiB=float(fields[2]),classification='system remote desktop service; not a research task'))
            assert r['available_memory_GB']>=8 and r['disk_free_GB']>=10
            return g
        g=qualify(resources);cores=[i for i in resources['affinity'] if i<92 and resources['cpu_percent'][i]<10];assert cores;core=cores[-1]
        save(L/'resource_admission.json',dict(resources=resources,gpu=g,core=core,system_residents=system_residents.copy()))
        files=[E/'scripts/static_profit'/n for n in plan['source_sha256']]
        files += [E/'scripts/project_paths.py',PLAN,PLAN.with_suffix('.sha256'),TRAIN,FOUR,E/'tools/preflight_publication_model_v1.py',
            E/'comparisons/static_coldchain/adapters/publication_model_v1.py',E/'comparisons/static_coldchain/adapters/publication_model_v1_strict.py',
            E/'configs/static_delivery/publication_model_v1.json',E/'results/static_delivery/publication_protocol_v1_scientific_freeze_20261021/FREEZE_LOCK.json',
            E/'results/static_delivery/publication_protocol_v1_preflight_20261021/geometry_folds.json']
        files += [E/name for name in plan['teacher_files'].values()]+[E/x['source'] for x in plan['diagnostic_runs']]
        cfg=read(E/'configs/static_delivery/publication_model_v1.json')
        files += [next(p for p in (E/cfg['dataset']['root']).glob('*.txt') if p.stem.lower()==case) for case in plan['training_cases']]
        files += list((ROOT/'MASKCO_code').rglob('*.py'))
        manifest={p.relative_to(ROOT).as_posix():sha(p) for p in sorted(set(files))}
        with zipfile.ZipFile(L/'payload.zip','x',zipfile.ZIP_DEFLATED) as z:
            for n in manifest:z.write(ROOT/n,n)
            z.writestr('payload_manifest.json',json.dumps(manifest))
        sftp=c.open_sftp()
        try:sftp.lstat(REMOTE)
        except FileNotFoundError:b.ssh.parents(sftp,REMOTE)
        else:raise ValueError('remote directory exists')
        sftp.put(str(L/'payload.zip'),REMOTE+'/payload.zip');sftp.close()
        code="import pathlib,zipfile,json,hashlib;r=pathlib.Path(%r);w=r/'workspace';w.mkdir();zipfile.ZipFile(r/'payload.zip').extractall(w);m=json.loads((w/'payload_manifest.json').read_text());assert all(hashlib.sha256((w/n).read_bytes()).hexdigest()==h for n,h in m.items());print(len(m))"%REMOTE
        count=int(b.ssh.execute(c,b.PYTHON+' -B -c '+shlex.quote(code)));save(L/'stage.json',dict(verified_files=count,manifest=manifest,training_raw_cases=38,validation_data_staged=False))
        # Actual staged entry import does not construct data, models, optimizer or search.
        preflight="import sys;sys.path.insert(0,%r);sys.path.insert(0,%r);from project_paths import validate_layout;validate_layout();import run_teacher4_pair;print('PASS_PAYLOAD_IMPORT_NO_EXECUTION')"%(WORK+'/C-VRP_Cold-chainVehicleRoutingProblem/scripts',WORK+'/C-VRP_Cold-chainVehicleRoutingProblem/scripts/static_profit')
        result=b.ssh.execute(c,'JAX_PLATFORMS=cpu '+b.PYTHON+' -B -c '+shlex.quote(preflight));save(L/'payload_import.json',dict(status=result.strip(),data_reads=0,training_updates=0,searches=0))
        entry=WORK+'/C-VRP_Cold-chainVehicleRoutingProblem/scripts/static_profit/run_teacher4_pair.py';runtime=WORK+'/'+PLAN.relative_to(ROOT).as_posix()
        collect="import pathlib,json,hashlib;r=pathlib.Path(%r);m={p.relative_to(r).as_posix():hashlib.sha256(p.read_bytes()).hexdigest() for p in (r/'outputs').rglob('*') if p.is_file()};(r/'output_manifest.json').write_text(json.dumps(m))"%REMOTE
        script='\n'.join(['#!/bin/bash','set -u','umask 077','ulimit -c 0','unset STATIC_PROFIT_SCOPE_FILE',
            'export JAX_PLATFORMS=cuda CUDA_VISIBLE_DEVICES='+str(gpu)+' XLA_PYTHON_CLIENT_PREALLOCATE=false XLA_PYTHON_CLIENT_MEM_FRACTION=0.50',
            'export OMP_NUM_THREADS=1 OPENBLAS_NUM_THREADS=1 MKL_NUM_THREADS=1 XLA_FLAGS=--xla_gpu_autotune_level=4',
            'cd '+shlex.quote(WORK),'timeout 5400s nice -n 10 taskset -c '+str(core)+' '+shlex.join([b.PYTHON,'-B',entry,'--plan',runtime,'--out',REMOTE+'/outputs/pair'])+' > '+REMOTE+'/run.log 2>&1',
            'code=$?','printf "%s\\n" "$code" > '+REMOTE+'/run.exit',b.PYTHON+' -B -c '+shlex.quote(collect),'exit "$code"',''])
        assert '\r' not in script;(L/'job.sh').write_bytes(script.encode());sftp=c.open_sftp();sftp.put(str(L/'job.sh'),REMOTE+'/job.sh');sftp.close()
        latest=probe(c,settings['remotePath']);qualify(latest);assert latest['cpu_percent'][core]<10
        save(L/'launch_resource_snapshot.json',latest)
        b.ssh.execute(c,'tmux new-session -d -s '+SESSION+' '+shlex.quote('bash '+REMOTE+'/job.sh'))
        save(L/'started.json',dict(remote=REMOTE,tmux=SESSION,gpu=gpu,gpu_uuid=uuid,core=core,cap_s=5400,
            started_utc=datetime.datetime.now(datetime.timezone.utc).isoformat(),primary_retries=0))
        print(json.dumps(read(L/'started.json')))
    finally:c.close()

def main():
    p=argparse.ArgumentParser();p.add_argument('action',choices=['register','tests','probe','resource-snapshot','start','status','pull']);p.add_argument('--gpu-index',type=int);p.add_argument('--gpu-uuid');a=p.parse_args()
    if a.action in ('register','tests'):globals()[a.action]()
    else:remote_action(a.action,a.gpu_index,a.gpu_uuid)
if __name__=='__main__':main()
