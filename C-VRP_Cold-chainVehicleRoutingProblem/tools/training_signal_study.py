"""Fixed train-only teacher and supervision diagnostic; no search or training."""
import argparse
import csv
import hashlib
import io
import json
import os
from pathlib import Path
import shlex
import statistics
import sys
import unittest
from unittest.mock import patch
import zipfile
import datetime
sys.path.insert(0,str(Path(__file__).resolve().parents[1]/'scripts'))
from project_paths import EXTENSION_ROOT as E, WORKSPACE_ROOT as ROOT, configure_imports
configure_imports(('static_profit',))
O=E/'results/static_delivery/training_signal_20261022'
PLAN=E/'configs/static_delivery/training_signal_execution_v1.json'
LOCAL_POLICY=E/'configs/static_delivery/training_signal_access_local_v1.json'
REMOTE_POLICY=E/'configs/static_delivery/training_signal_access_remote_v1.json'
CASES=('r101','r201','rc101','rc201')
CONDITION=dict(profile='main_Product1',minimum_quality=0.8,value_multiplier=1)
REMOTE='/home/hzeng/project/MASKCO-Main/C-VRP_Cold-chainVehicleRoutingProblem/research/training_signal_20261022/signal01'
WORK=REMOTE+'/workspace'
L=O/'remote/signal01'
A=E/'results/static_delivery/algorithm_mechanism_archives/maskco_training_signal_v1'

def sha(p):return hashlib.sha256(Path(p).read_bytes()).hexdigest()
def read(p):return json.loads(Path(p).read_text(encoding='utf-8'))
def save(p,x):
    p=Path(p);p.parent.mkdir(parents=True,exist_ok=True)
    with p.open('x',encoding='utf-8') as f:json.dump(x,f,indent=2,ensure_ascii=False,allow_nan=False);f.write('\n')
def csvout(p,rows):
    with Path(p).open('x',encoding='utf-8-sig',newline='') as f:
        w=csv.DictWriter(f,fieldnames=list(rows[0]));w.writeheader();w.writerows(rows)

def register():
    import numpy as np
    if O.exists() or PLAN.exists():raise ValueError('diagnostic already registered')
    old=read(E/'configs/static_delivery/heatmap_refresh_execution_v1.json')
    checkpoint=old['checkpoint']
    localmeta=E/'results/static_delivery/algorithm_dev_20261021/remote/dev09/outputs/upgraded_teachers/train/maskco_base/checkpoint/checkpoint.json'
    meta=read(localmeta);assert sha(localmeta)==checkpoint['sha256']['checkpoint.json'] and meta['steps']==1440
    source=localmeta.parent.parent.parent/'teachers.json'
    assert sha(source)==meta['metadata']['teacher_file_sha256']
    # Extract exact existing records by identity before evaluating or forming inputs.
    # Other entries in this packed historical artifact are not instantiated.
    packed=read(source)
    selected=[(i,r) for i,r in enumerate(packed) if r['task']['case'] in CASES and r['task']['fold']==0
              and r['task']['role']=='train' and r['task']['condition']==CONDITION]
    assert len(selected)==4 and {r['task']['case'] for _,r in selected}==set(CASES)
    O.mkdir(parents=True);teacher=O/'teachers_four_main_nominal.json';save(teacher,[r for _,r in selected])
    allowed=[dict(fold=0,role='train',case=c) for c in CASES]
    artifacts=[dict(kind='checkpoint',path=str(localmeta),sha256=sha(localmeta),tasks=meta['metadata']['training_tasks']),
               dict(kind='teachers',path=str(teacher),sha256=sha(teacher),tasks=allowed)]
    local=dict(schema='static-profit-scope-v1',scope_id='MASKCO-SIGNAL-FOLD0-TRAIN-v1',status='ACTIVE_ACCESS_POLICY',
               allowed=allowed,operations=['infer'],artifacts=artifacts)
    save(LOCAL_POLICY,local)
    remote=json.loads(json.dumps(local));remote['artifacts'][0]['path']=checkpoint['path']+'/checkpoint.json'
    remote['artifacts'][1]['path']=WORK+'/'+teacher.relative_to(ROOT).as_posix();save(REMOTE_POLICY,remote)
    with (E/'results/static_delivery/alns_mechanism_20261021/per_run.csv').open(encoding='utf-8-sig') as f:
        rows=list(csv.DictReader(f))
    refs=[dict(case=r['case'],seed=int(r['seed']),method=r['arm'],source=r['source'],sha256=r['sha256'])
          for r in rows if r['case'] in CASES and r['regime']=='wall' and r['arm'] in ('original_alns','base_maskco')]
    assert len(refs)==16
    for r in refs:assert sha(E/r['source'])==r['sha256']
    runs=[]
    for ci,case in enumerate(CASES):
        rng=np.random.default_rng(42000+ci)
        for pair in range(8):
            mask=[int(i) for i in rng.choice(np.arange(1,101),20,replace=False)]
            for size in (20,10):runs.append(dict(case=case,pair=pair,mask=size,removed=mask[:size]))
    sources=['scripts/static_profit/profit_core.py','scripts/static_profit/profit_neural.py','scripts/static_profit/experiment_scope.py',
             'scripts/static_profit/training_signal.py','scripts/static_profit/run_training_signal.py','scripts/tests/test_training_signal.py',
             'tools/preflight_publication_model_v1.py','comparisons/static_coldchain/adapters/publication_model_v1.py',
             'comparisons/static_coldchain/adapters/publication_model_v1_strict.py','configs/static_delivery/publication_model_v1.json']
    save(PLAN,dict(protocol='MASKCO-TRAINING-SIGNAL-v1',status='ACTIVE_FORWARD_ONLY',cases=CASES,condition=CONDITION,
        runs=runs,forward_calls=64,extra_warmup_forwards=0,backend='cuda',matmul_precision='highest',
        checkpoint=checkpoint,checkpoint_local_metadata=localmeta.relative_to(E).as_posix(),teachers=teacher.relative_to(E).as_posix(),
        teachers_sha256=sha(teacher),teacher_source=source.relative_to(E).as_posix(),teacher_source_sha256=sha(source),
        selected_teacher_indices=[i for i,_ in selected],reference_runs=refs,reference_selection='all m1 original_alns/base_maskco wall records, seeds1000/1001; no best selection',
        source_sha256={s:sha(E/s) for s in sources},access_local=LOCAL_POLICY.relative_to(E).as_posix(),access_remote=REMOTE_POLICY.relative_to(E).as_posix(),
        policy_sha256={p.name:sha(p) for p in (LOCAL_POLICY,REMOTE_POLICY)},
        row_groups='masked; visible boundary iff teacher target reaches a removed customer; visible internal otherwise; depot excluded',
        loss='uniform customer CE; contribution=sum(group weighted CE)/sum(all weights); recall fraction of distinct teacher neighbors in top2/top8, stable index ties',
        no_training=True,no_search=True,new_validation=0,parent='maskco_base',parent_budget_used=12,parent_budget_remaining=0,
        remote=REMOTE,total_process_cap_s=600,threads=1,WM='STOP',m1='STOP',refresh5='STOP',GVNS='ENGINEERING_CANDIDATE_NO_PERFORMANCE_ITERATION',monitor='PAUSED'))
    PLAN.with_suffix('.sha256').write_text(sha(PLAN)+'\n',encoding='ascii')
    save(O/'budget_admission.json',dict(parent='maskco_base',before=12,after=12,new_validation=0,new_training=0,new_searches=0,forward_calls=64,
        formal_seeds_used=[],outer_test=False,validation=False,next_training_authorized=False))
    print(json.dumps(dict(status='REGISTERED',forwards=64,teacher_indices=[i for i,_ in selected],references=len(refs))))

def tests():
    sys.path.insert(0,str(E/'scripts/tests'));os.environ.pop('STATIC_PROFIT_SCOPE_FILE',None)
    import profit_core
    suite=unittest.defaultTestLoader.loadTestsFromName('test_training_signal');stream=io.StringIO()
    with patch.object(profit_core,'load_original',side_effect=AssertionError('no real instance in tests')) as reader,patch.object(profit_core,'nearest_neighbour_witness',side_effect=AssertionError('no initialization')) as init:
        r=unittest.TextTestRunner(stream=stream,verbosity=2).run(suite)
        assert reader.call_count==init.call_count==0
    save(O/'tests/result.json',dict(tests=r.testsRun,failures=len(r.failures),errors=len(r.errors),original_instance_reads=0,initializations=0,network_forwards=0))
    (O/'tests/tests.log').write_text(stream.getvalue(),encoding='utf-8');print(stream.getvalue())
    if not r.wasSuccessful():raise SystemExit(1)

def check_plan():
    p=read(PLAN);assert sha(PLAN)==PLAN.with_suffix('.sha256').read_text().split()[0]
    for n,h in p['source_sha256'].items():assert sha(E/n)==h,n
    return p

def references():
    from experiment_scope import restricted_scope,Scope,artifact_json
    from profit_core import ProfitTask
    from gvns_replay_engineering import independent_components
    p=check_plan();rows=[];details=[]
    with restricted_scope(Scope.from_dict(read(LOCAL_POLICY))),patch.object(ProfitTask,'initial',side_effect=AssertionError('no initial solution')):
        teachers=artifact_json(E/p['teachers'],'teachers');tasks={}
        def evaluate(task,routes,expected):
            score=task.evaluate(routes,audit=True);independent=independent_components(task,tuple(tuple(r) for r in routes))
            for k in ('net_benefit_U','quality_loss_value_U','distance_km','refrigeration_cost_U','minimum_quality','used_vehicles'):
                assert abs(score[k]-expected[k])<=1e-6 and abs(score[k]-independent[k])<=1e-7,k
            details.append(dict(case=task.ins['name'],routes=routes,evaluation=score,independent=independent))
            return {**score,'distance_cost_U':score['distance_km']*task.c['money']['distance_U_per_km']}
        for t in teachers:
            case=t['task']['case'];task=ProfitTask(case,fold=0,role='train',**p['condition']);tasks[case]=task
            assert task.identity()==t['task']
            rows.append(dict(case=case,method='upgraded_teacher',seed='',**evaluate(task,t['routes'],t['evaluation'])))
        for spec in p['reference_runs']:
            path=E/spec['source'];assert sha(path)==spec['sha256'];r=read(path);task=tasks[spec['case']]
            assert r['task']==task.identity() and r['failure'] is None and r['seed']==spec['seed'] and r['regime']=='wall'
            assert r['history'][-1]['elapsed_s']<=60
            assert r['selected_incumbent_in_budget']
            rows.append(dict(case=spec['case'],method=spec['method'],seed=spec['seed'],**evaluate(task,r['routes'],r['final'])))
    deltas=[]
    for r in rows:
        t=next(x for x in rows if x['case']==r['case'] and x['method']=='upgraded_teacher')
        if r['method']=='upgraded_teacher':continue
        deltas.append(dict(case=r['case'],method=r['method'],seed=r['seed'],
            **{k:r[k]-t[k] for k in ('net_benefit_U','quality_loss_value_U','distance_km','distance_cost_U','refrigeration_cost_U','used_vehicles')}))
    csvout(O/'teacher_comparison.csv',rows);csvout(O/'search_minus_teacher.csv',deltas)
    save(O/'reference_audit.json',dict(status='PASS_20_EXISTING_ROUTE_SETS',new_searches=0,initializations=0,rows=details))
    print(json.dumps(dict(status='PASS_20_EXISTING_ROUTE_SETS',mean_search_minus_teacher_U=statistics.mean(r['net_benefit_U'] for r in deltas))))

def remote_action(action,gpu_index=None,expected_uuid=None):
    import static_profit_remote as b
    from heatmap_refresh_remote import probe
    p=check_plan();client,settings=b.ssh.connect(ROOT/'.vscode/sftp.json');L.mkdir(parents=True,exist_ok=True)
    execution=read(L/'active_execution.json')['remote'] if (L/'active_execution.json').exists() else REMOTE
    try:
        if action=='probe':
            resources=probe(client,settings['remotePath']);save(O/'resource_preflight.json',resources)
            print(json.dumps({k:resources[k] for k in ('gpu_summary','compute_apps','available_memory_GB','disk_free_GB')}));return
        if action=='pull':
            sftp=client.open_sftp()
            for name in ('run.exit','run.log','job.sh','output_manifest.json'):
                sftp.get(execution+'/'+name,str(L/name))
            manifest=read(L/'output_manifest.json')
            for name,h in manifest.items():
                target=L/name;target.parent.mkdir(parents=True,exist_ok=True);sftp.get(execution+'/'+name,str(target));assert sha(target)==h,name
            sftp.close();save(O/'download.json',dict(exit_code=int((L/'run.exit').read_text()),verified_files=len(manifest)))
            print(json.dumps(read(O/'download.json')));return
        if action=='status':
            print(b.ssh.execute(client,'if test -f '+execution+'/run.exit; then cat '+execution+'/run.exit; else echo RUNNING; fi; tail -n 4 '+execution+'/run.log'));return
        if (L/'started.json').exists() or (L/'payload.zip').exists():raise ValueError('Already staged: no automatic retry')
        test=read(O/'tests/result.json');assert test['tests']==8 and test['failures']==test['errors']==0
        resources=probe(client,settings['remotePath'])
        gpu=next(r.split(', ') for r in resources['gpu_summary'].splitlines() if int(r.split(',')[0])==gpu_index)
        assert gpu[2]==expected_uuid and '5090' in gpu[1] and float(gpu[4])>=16000 and float(gpu[5])<=30
        assert not [r for r in resources['compute_apps'].splitlines() if r.split(',')[0].strip()==expected_uuid]
        cores=[i for i in resources['affinity'] if i<92 and resources['cpu_percent'][i]<10]
        assert cores and resources['available_memory_GB']>=8 and resources['disk_free_GB']>=10
        core=cores[-1];save(L/'resource_admission.json',dict(gpu=gpu,core=core,resources=resources,backend='cuda',cap_s=600))
        cfg=read(E/'configs/static_delivery/publication_model_v1.json')
        files=[E/n for n in p['source_sha256'] if not n.startswith('scripts/tests/')]
        files += [E/'scripts/project_paths.py',PLAN,PLAN.with_suffix('.sha256'),REMOTE_POLICY,E/p['teachers'],
            E/'results/static_delivery/publication_protocol_v1_scientific_freeze_20261021/FREEZE_LOCK.json',
            E/'results/static_delivery/publication_protocol_v1_preflight_20261021/geometry_folds.json']
        files+= [next((E/cfg['dataset']['root']).glob(c+'.txt')) for c in CASES]
        files+=list((ROOT/'MASKCO_code').rglob('*.py'))
        manifest={f.relative_to(ROOT).as_posix():sha(f) for f in sorted(set(files))}
        with zipfile.ZipFile(L/'payload.zip','x',zipfile.ZIP_DEFLATED) as z:
            for name in manifest:z.write(ROOT/name,name)
            z.writestr('payload_manifest.json',json.dumps(manifest))
        sftp=client.open_sftp()
        try:sftp.lstat(REMOTE)
        except FileNotFoundError:b.ssh.parents(sftp,REMOTE)
        else:raise ValueError('remote already exists')
        sftp.put(str(L/'payload.zip'),REMOTE+'/payload.zip');sftp.close()
        code="import pathlib,zipfile,json,hashlib;r=pathlib.Path(%r);w=r/'workspace';w.mkdir();zipfile.ZipFile(r/'payload.zip').extractall(w);m=json.loads((w/'payload_manifest.json').read_text());assert all(hashlib.sha256((w/n).read_bytes()).hexdigest()==h for n,h in m.items());print(len(m))"%REMOTE
        count=int(b.ssh.execute(client,b.PYTHON+' -B -c '+shlex.quote(code)));save(L/'stage.json',dict(files=count,manifest=manifest,only_four_raw_instances=True))
        runtime=WORK+'/'+PLAN.relative_to(ROOT).as_posix();policy=WORK+'/'+REMOTE_POLICY.relative_to(ROOT).as_posix()
        entry=WORK+'/C-VRP_Cold-chainVehicleRoutingProblem/scripts/static_profit/run_training_signal.py'
        collect="import pathlib,json,hashlib;r=pathlib.Path(%r);m={p.relative_to(r).as_posix():hashlib.sha256(p.read_bytes()).hexdigest() for p in (r/'outputs').rglob('*') if p.is_file()};(r/'output_manifest.json').write_text(json.dumps(m))"%REMOTE
        script='\n'.join(['#!/bin/bash','set -u','umask 077','ulimit -c 0',
            'export JAX_PLATFORMS=cuda CUDA_VISIBLE_DEVICES='+str(gpu_index)+' XLA_PYTHON_CLIENT_PREALLOCATE=false XLA_PYTHON_CLIENT_MEM_FRACTION=0.35',
            'export OMP_NUM_THREADS=1 OPENBLAS_NUM_THREADS=1 MKL_NUM_THREADS=1 XLA_FLAGS=--xla_gpu_autotune_level=4',
            'export STATIC_PROFIT_SCOPE_FILE='+shlex.quote(policy),'cd '+shlex.quote(WORK),
            'timeout 600s nice -n 10 taskset -c '+str(core)+' '+shlex.join([b.PYTHON,'-B',entry,'--plan',runtime,'--out',REMOTE+'/outputs/signal'])+' > '+REMOTE+'/run.log 2>&1',
            'code=$?','printf "%s\\n" "$code" > '+REMOTE+'/run.exit',b.PYTHON+' -B -c '+shlex.quote(collect),'exit "$code"',''])
        (L/'job.sh').write_bytes(script.encode('utf-8'));sftp=client.open_sftp();sftp.put(str(L/'job.sh'),REMOTE+'/job.sh');sftp.close()
        # Recheck residency immediately before launch, with the same resource gates.
        last=probe(client,settings['remotePath']);g=next(r.split(', ') for r in last['gpu_summary'].splitlines() if int(r.split(',')[0])==gpu_index)
        assert g[2]==expected_uuid and float(g[4])>=16000 and float(g[5])<=30 and last['cpu_percent'][core]<10 and last['available_memory_GB']>=8
        assert not [r for r in last['compute_apps'].splitlines() if r.split(',')[0].strip()==expected_uuid]
        save(L/'launch_resource_snapshot.json',last)
        session='maskco_training_signal_20261022_signal01'
        b.ssh.execute(client,'tmux new-session -d -s '+session+' '+shlex.quote('bash '+REMOTE+'/job.sh'))
        save(L/'started.json',dict(remote=REMOTE,tmux=session,gpu_index=gpu_index,gpu_uuid=expected_uuid,core=core,backend='cuda',forwards=64,total_cap_s=600,started_utc=datetime.datetime.now(datetime.timezone.utc).isoformat()))
        print(json.dumps(read(L/'started.json')))
    finally:client.close()

def analyze():
    import numpy as np
    from experiment_scope import Scope, restricted_scope, artifact_json
    from profit_core import ProfitTask
    from training_signal import diagnostic_batch, GROUPS
    p=check_plan();D=L/'outputs/signal';complete=read(D/'completion.json')
    assert int((L/'run.exit').read_text())==0 and complete['status']=='COMPLETE_64_FROZEN_FORWARDS' and complete['calls']==64
    assert complete['training_updates']==complete['new_searches']==complete['initialization_calls']==complete['warmup_extra_forwards']==0
    assert complete['steps_before']==complete['steps_after']==1440 and complete['parameters_before']==complete['parameters_after']
    for name,h in read(L/'output_manifest.json').items():assert sha(L/name)==h,name
    rows=[];forwards=[];all_arrays={}
    with restricted_scope(Scope.from_dict(read(LOCAL_POLICY))),patch.object(ProfitTask,'initial',side_effect=AssertionError('no initialization')):
        teachers=artifact_json(E/p['teachers'],'teachers')
        tasks={r['task']['case']:ProfitTask(r['task']['case'],fold=0,role='train',**p['condition']) for r in teachers}
        routes={r['task']['case']:r['routes'] for r in teachers}
        for i,spec in enumerate(p['runs']):
            r=read(D/f'metrics_{i:02d}.json')
            for k,v in spec.items():assert r[k]==v
            with np.load(D/f'forward_{i:02d}.npz') as z:arrays={k:z[k].copy() for k in z.files}
            inp,targets,weights,groups=diagnostic_batch(tasks[spec['case']],routes[spec['case']],spec['removed'])
            for k,v in inp.items():np.testing.assert_array_equal(v,arrays[k])
            np.testing.assert_array_equal(arrays['targets'],targets);np.testing.assert_array_equal(arrays['row_weights'],weights)
            # Independent row loss and distinct-neighbor recall from saved raw logits.
            logit=arrays['logits'].astype(np.float64);lp=logit-np.logaddexp.reduce(logit,axis=1)[:,None]
            ce=-(targets*lp).sum(axis=1);loss=float(np.sum(ce[1:])/100)
            np.testing.assert_allclose(ce,r['row_ce'],atol=1e-10,rtol=0)
            assert abs(loss-r['total_loss'])<1e-10 and abs(loss-r['training_float32_loss'])<=1e-5
            recall={k:np.zeros(101) for k in (2,8)}
            for j in range(1,101):
                truth=set(np.flatnonzero(targets[j]>0))
                ranked=sorted(range(101),key=lambda c:(-logit[j,c],c))
                for k in recall:recall[k][j]=len(truth.intersection(ranked[:k]))/len(truth)
                masked=j in spec['removed'];boundary=not masked and bool(truth.intersection(spec['removed']))
                expected='masked' if masked else 'visible_boundary' if boundary else 'visible_internal'
                assert groups[expected][j]
            for group,g in groups.items():
                np.testing.assert_array_equal(g,arrays[group]);actual=next(x for x in r['groups'] if x['group']==group)
                contribution=float(ce[g].sum()/100)
                assert actual['rows']==int(g.sum()) and abs(actual['total_loss_contribution']-contribution)<1e-10
                for k in recall:assert abs(actual[f'recall_at{k}_sum']-recall[k][g].sum())<1e-10
                rows.append(dict(case=spec['case'],pair=spec['pair'],mask=spec['mask'],**actual))
            forwards.append(dict(index=i,case=spec['case'],pair=spec['pair'],mask=spec['mask'],
                                 total_loss=r['total_loss'],training_float32_loss=r['training_float32_loss'],feature_s=r['feature_s'],forward_s=r['forward_s']))
            all_arrays[(spec['case'],spec['pair'],spec['mask'])]=(ce,recall)
    summary=[]
    for case in (*CASES,'ALL'):
        for mask in (20,10):
            total=statistics.mean(r['total_loss'] for r in forwards if r['mask']==mask and (case=='ALL' or r['case']==case))
            for group in GROUPS:
                selected=[r for r in rows if r['mask']==mask and r['group']==group and (case=='ALL' or r['case']==case)]
                n=sum(r['rows'] for r in selected);contribution=statistics.mean(r['total_loss_contribution'] for r in selected)
                summary.append(dict(case=case,mask=mask,group=group,forward_count=len(selected),row_observations=n,
                    mean_rows=n/len(selected),mean_ce=sum(r['ce_sum'] for r in selected)/n,
                    total_loss=total,total_loss_contribution=contribution,loss_share=contribution/total,
                    recall_at2=sum(r['recall_at2_sum'] for r in selected)/n,
                    recall_at8=sum(r['recall_at8_sum'] for r in selected)/n))
    nested=[]
    for case in CASES:
        for pair in range(8):
            a20,b20=all_arrays[(case,pair,20)];a10,b10=all_arrays[(case,pair,10)]
            spec20=next(r for r in p['runs'] if (r['case'],r['pair'],r['mask'])==(case,pair,20))
            spec10=next(r for r in p['runs'] if (r['case'],r['pair'],r['mask'])==(case,pair,10))
            assert spec20['removed'][:10]==spec10['removed'];g=spec10['removed']
            nested.append(dict(case=case,pair=pair,common_masked_rows=10,ce_mask20=float(a20[g].mean()),ce_mask10=float(a10[g].mean()),
                ce20_minus10=float((a20[g]-a10[g]).mean()),
                recall2_mask20=float(b20[2][g].mean()),recall2_mask10=float(b10[2][g].mean()),
                recall8_mask20=float(b20[8][g].mean()),recall8_mask10=float(b10[8][g].mean())))
    csvout(O/'row_groups.csv',rows);csvout(O/'forward_metrics.csv',forwards)
    csvout(O/'group_summary.csv',summary);csvout(O/'nested_common10.csv',nested)
    save(O/'signal_audit.json',dict(status='PASS_64_FROZEN_FORWARDS_INDEPENDENT_METRICS',forward_calls=64,
        inputs_rebuilt_and_equal=64,row_losses_recomputed=6400,group_partitions_recomputed=64,
        nested_pairs=32,extra_forwards=0,training_updates=0,searches=0,new_validation=0,
        summary=[r for r in summary if r['case']=='ALL'],completion=complete,
        nested_summary={k:statistics.mean(r[k] for r in nested) for k in nested[0] if k not in ('case','pair','common_masked_rows')}))
    print(json.dumps(read(O/'signal_audit.json'),ensure_ascii=False))

def main():
    parser=argparse.ArgumentParser();parser.add_argument('action',choices=['register','tests','references','probe','start','status','pull','analyze'])
    parser.add_argument('--gpu-index',type=int);parser.add_argument('--gpu-uuid');a=parser.parse_args()
    if a.action in ('register','tests','references','analyze'):globals()[a.action]()
    else:remote_action(a.action,a.gpu_index,a.gpu_uuid)
if __name__=='__main__':main()
