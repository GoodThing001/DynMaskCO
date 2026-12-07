"""Bind ten declared data projections to the unchanged executed tail algorithms."""
from collections import Counter
import csv
import datetime as dt
import hashlib
import importlib.util
import json
import math
from pathlib import Path
import shutil
import time

HERE=Path(__file__).resolve().parent
OLD=HERE.parent/'xtw_n101_tail_labelled_case_20261111/attempt02'
ROOT=next(p for p in HERE.parents if (p/'C-VRP_Cold-chainVehicleRoutingProblem/scripts/project_paths.py').is_file())
REMOTE='/home/hzeng/project/MASKCO-Main/_xtwm01r'
ARMS=('OFS_C','TAIL_PAIR','TAIL_TRIPLE','TAIL_LABELLED','ALNS')
def read(p):return json.loads(p.read_text(encoding='utf-8'))
def save(p,v):
    with p.open('x',encoding='utf-8',newline='\n') as f:json.dump(v,f,ensure_ascii=False,indent=2);f.write('\n')
def sha(p):return hashlib.sha256(p.read_bytes()).hexdigest()
def changed(text,old,new):
    if text.count(old)!=1:raise ValueError('explicit integration location differs: '+old[:60])
    return text.replace(old,new)
def spectrum(nodes):
    ds=sorted(math.dist(a[1:3],b[1:3])**2 for i,a in enumerate(nodes) for b in nodes[i+1:])
    return [d/ds[-1] for d in ds]
def main():
    activity=read(HERE/'activity_start.json')
    if time.perf_counter()-activity['started_monotonic_s']+activity['preclock_upper_bound_s']>3600:raise TimeoutError('preparation stage exhausted')
    from xtw_adapter import mapped_source
    origin=read(OLD/'plan.json');sources=read(HERE/'source_selection.json')['selected'];derived={};data=[]
    for row in sources:
        d=mapped_source(HERE/'originals'/(row['name']+'.vrp'));name=d['case']+'.json';save(HERE/name,d);data.append(d)
        derived[d['case']]=dict(file=name,sha256=sha(HERE/name),geometry_sha256=hashlib.sha256(json.dumps([r[1:3] for r in d['nodes']],separators=(',',':')).encode()).hexdigest(),source_name=row['name'])
    references=data+[read(OLD/'derived_instance.json')]
    sig=[spectrum(d['nodes']) for d in references]
    if any(max(abs(x-y) for x,y in zip(sig[i],sig[j]))<1e-9 for i in range(len(sig)) for j in range(i)):raise ValueError('new source geometries are not distinct up to scale and rigid transformation')
    save(HERE/'geometry_admission_static.json',dict(status='PASS',distinct_new_spaces=10,compared_with='XTW-n101 and every selected new projection',rule='normalized pairwise squared distance spectra; different spectra exclude scale/rigid/permutation equivalence',not_model_pretraining_exclusion=True,source_rows=[dict(case=d['case'],source_dimension=d['source_dimension'],capacity=d['source_capacity'],horizon=d['source_horizon']) for d in data]))
    cells=[]
    for i,d in enumerate(data):
        identity=dict(origin['cells'][0]['task_identity'],case=d['case'],source_sha256=derived[d['case']]['sha256'],geometry_sha256=derived[d['case']]['geometry_sha256'])
        for j,seed in enumerate(range(9000,9005)):
            shift=(i+j)%5
            for arm in ARMS[shift:]+ARMS[:shift]:
                cells.append(dict(id=f"XTWM_{d['source_name'].replace('-','_')}_{seed}_{arm}",case=d['case'],fold=0,role='validation',data_role='external_transfer_projection',geometry=d['source_name'],search_seed=seed,arm=arm,seconds=60,task_identity=identity))
    assert len(cells)==250 and len({c['id'] for c in cells})==250
    payload=['native_screen.py','native_tail.py','regroup.cpp','tail_kernel.py','kernel.py','round02_kernel.py','fixed_count_regroup.py','checkpoint_catalog.json']
    recorded=read(OLD/'launch_intent.json')['inputs']
    for name in payload:
        if sha(OLD/name)!=recorded[name]:raise ValueError('locked original differs: '+name)
        shutil.copyfile(OLD/name,HERE/name)
    worker=(OLD/'pilot_worker.py').read_text(encoding='utf-8')
    worker=changed(worker,'independent=1_000, forward_attempts=2','independent=2_000, forward_attempts=2')
    worker=changed(worker,"len(accounting['records']) != 2 + 2*len(plan['cells'])","len(accounting['records']) != 1 + len(plan['derived_instances']) + 2*len(plan['cells'])")
    old="""            with protection(120, deadline-len(plan['cells'])*CELL_OUTER-POST_SECONDS-600):
                admit(plan, quota, out)
            with protection(600, deadline-len(plan['cells'])*CELL_OUTER-POST_SECONDS):
                predictor = load(plan['checkpoints']['f0_r0'], quota, out, deadline, ledger)"""
    new="""            with protection(600, deadline-len(plan['cells'])*CELL_OUTER-POST_SECONDS):
                admit(plan, quota, out)
                predictor = load(plan['checkpoints']['f0_r0'], quota, out, deadline, ledger)"""
    worker=changed(worker,old,new)
    (HERE/'pilot_worker.py').write_text(worker,encoding='utf-8',newline='\n')
    screen=(OLD/'screen.py').read_text(encoding='utf-8').replace('15_000_000','75_000_000').replace('min(6000,','min(18800,').replace("'6000'","'18800'")
    (HERE/'screen.py').write_text(screen,encoding='utf-8',newline='\n')
    spec=importlib.util.spec_from_file_location('budget_reader',HERE/'pilot_worker.py');mod=importlib.util.module_from_spec(spec);spec.loader.exec_module(mod);mod.ARMS=ARMS
    budget=mod.budget(cells)
    plan=dict(cells=cells,dependencies=origin['dependencies'],frozen_root=origin['frozen_root'],checkpoints=origin['checkpoints'],paths=dict(root=REMOTE,workspace=REMOTE),scope_file=REMOTE+'/scope.json',worker_entry=REMOTE+'/screen.py',runtime=origin['runtime'],derived_instances=derived,**budget)
    scope=read(OLD/'scope.json');scope.update(scope_id='maskco_xtwm01r',allowed=[dict(fold=0,role='validation',case=c) for c in derived]+[dict(fold=0,role='train',case='r101')])
    save(HERE/'plan.json',plan);save(HERE/'scope.json',scope)
    with (HERE/'matrix.csv').open('x',encoding='utf-8-sig',newline='') as f:
        keys=['id','case','geometry','search_seed','arm','seconds'];w=csv.DictWriter(f,fieldnames=keys);w.writeheader();w.writerows([{k:c[k] for k in keys} for c in cells])
    save(HERE/'protocol_lock.json',dict(status='LOCKED_BEFORE_NUMERICAL_ACCESS',locked_utc=dt.datetime.now(dt.timezone.utc).isoformat(),method='TAIL_LABELLED',source_selection='source_selection.json',source_ids='depot1 plus customer IDs2..101',mapping='20000/Q;1440/H; exact Euclidean',geometries=10,seeds=list(range(9000,9005)),arms=ARMS,cells=250,total_guard_s=25200,stage_caps_s=dict(preparation=3600,remote_qualification=600,admission_loading=600,nominal_online=15000,cell_overhead=2000,post_audit=1200,recovery_report=1800,shared=400),native_prefixes=75_000_000,per_tail_native_prefixes=500_000,request_budget=budget,decision=dict(mean_L_C_ge25=True,improved_geometries_C_ge7=True,worst_geometry_C_ge_minus25=True,mean_L_PAIR_positive=True,mean_L_TRIPLE_ge_minus5=True,mean_L_ALNS_ge25=True,improved_geometries_ALNS_ge7=True,complete_audit_cost_recovery_required=True),statistic='within geometry mean across5 matched seeds, then equal weight of10 geometries; no old result pooling',automatic_retry=False,training_updates=0,formal_test=False))
    (HERE/'report_runtime').mkdir()
    report_bind=read(OLD/'report_runtime_binding.json')
    for row in report_bind['modules']:
        src=Path(row['source'])
        if sha(src)!=row['sha256']:raise ValueError('locked report runtime differs')
        shutil.copyfile(src,HERE/'report_runtime'/row['module'])
    save(HERE/'payload_binding.json',dict(algorithm_files_unchanged={n:sha(HERE/n) for n in payload},actual_executed_origin=str(OLD),entry_changes=['declared ten-case mapping','250-cell control and integer pool scaling','shared600-second admission/load deadline'],new_algorithm_parameters=0))
    save(HERE/'authorization.json',dict(authorization='AUTHORIZED_TAIL_LABELLED_XTW_MULTIGEOMETRY_ONCE',status='AUTHORIZED',source='2026-11-11 user explicitly approved public multi-geometry derived tasks and locked mapping/matrix/independent budget before execution',utc=dt.datetime.now(dt.timezone.utc).isoformat()))
    print(json.dumps(dict(status='BUILT',cells=len(cells),limits=budget['limits'],source_names=[d['source_name'] for d in data])))
if __name__=='__main__':main()
