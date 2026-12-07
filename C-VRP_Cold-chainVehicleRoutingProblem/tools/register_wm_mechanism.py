"""Write-once activation of ONLY the authorized train mechanism, not validation."""
import hashlib
import itertools
import json
from pathlib import Path
import random
import sys
sys.path.insert(0,str(Path(__file__).resolve().parents[1]/'scripts'))
from project_paths import EXTENSION_ROOT as E,WORKSPACE_ROOT as ROOT

O=E/'results/static_delivery/wm_mechanism_20261021'
def read(p):return json.loads(p.read_text(encoding='utf-8'))
def sha(p):return hashlib.sha256(p.read_bytes()).hexdigest()
def dump(p,v):
    if p.exists():raise ValueError('write-once registration already exists: '+str(p))
    p.write_text(json.dumps(v,indent=2,ensure_ascii=False,allow_nan=False)+'\n',encoding='utf-8')

def main():
    draftpath=E/'configs/static_delivery/maskco_wm_protocol_draft_v1.json';draft=read(draftpath)
    assert draft['status']=='DRAFT_NOT_ACTIVE' and not draft['execute']
    tests=read(O/'datafree_tests/result.json');assert tests['tests']==36 and tests['errors']==tests['failures']==0
    for n,h in tests['source_sha256'].items():assert sha(E/n)==h
    budget=E/'results/static_delivery/algorithm_crossfold_20261021/validation_configuration_registry_v4.json'
    assert sha(budget)==draft['parent_budget_sha256']
    checkpoint=draft['checkpoint_identity']
    metadata=E/'results/static_delivery/algorithm_dev_20261021/remote/dev09/outputs/upgraded_teachers/train/maskco_base/checkpoint/checkpoint.json'
    assert sha(metadata)==checkpoint['sha256']['checkpoint.json']
    record=read(metadata);assert record['steps']==1440 and record['model']['variant']=='maskco_base'
    allowed_train=set(read(E/'results/static_delivery/publication_protocol_v1_preflight_20261021/geometry_folds.json')['folds'][0]['train'])
    sources=record['metadata']['training_tasks']
    assert all(r['fold']==0 and r['role']=='train' and r['case'] in allowed_train for r in sources)
    unique=sorted({(r['fold'],r['role'],r['case']) for r in sources})
    assert len(sources)==228 and len(unique)==38
    remote='/home/hzeng/project/MASKCO-Main/C-VRP_Cold-chainVehicleRoutingProblem/research/wm_mechanism_20261021/wm01'
    relative='configs/static_delivery/wm_mechanism_access_v1.json'
    scopepath=E/relative
    scope=dict(schema='static-profit-scope-v1',scope_id='wm01-fold0-train-only',status='ACTIVE_ACCESS_POLICY',
        allowed=[dict(fold=0,role='train',case=c) for c in draft['cases']],operations=['initialize','warmup','infer','search'],
        artifacts=[dict(path=checkpoint['path']+'/checkpoint.json',kind='checkpoint',sha256=checkpoint['sha256']['checkpoint.json'],
            tasks=[dict(fold=f,role=r,case=c) for f,r,c in unique])],
        authorization='User explicitly enabled only the96-cell train mechanism; no training operation, no validation/outer-test; m1 STOP.',
        checkpoint_training_conditions=sources,checkpoint_files_sha256=checkpoint['sha256'])
    dump(scopepath,scope)
    arms=[dict(policy=p,ranking=r) for p,r in itertools.product(draft['factors']['working_policy'],draft['factors']['ranking'])]
    random.Random(1000).shuffle(arms);runs=[];orders=[]
    for block,(case,seed) in enumerate(itertools.product(draft['cases'],draft['seeds'])):
        for ri,regime in enumerate(('fixed','wall')):
            offset=(block*2+ri)%6;order=arms[offset:]+arms[:offset]
            orders.append(dict(case=case,seed=seed,regime=regime,arms=order))
            runs.extend(dict(case=case,seed=seed,regime=regime,**arm) for arm in order)
    assert len(runs)==96
    plan=dict(protocol_id='WM-TRAIN-MECHANISM-EXECUTION-v1',status='ACTIVE_TRAIN_MECHANISM_ONLY',
        original_draft_sha256=sha(draftpath),original_draft=draftpath.relative_to(E).as_posix(),fold=0,role='train',
        cases=draft['cases'],seeds=draft['seeds'],condition=draft['condition'],runs=runs,balanced_orders=orders,
        order_rule='Seed1000 base permutation then cyclic offsets over16 blocks; each arm appears at each position2 or3 times. Fixed before wall within each case/seed.',
        checkpoint=checkpoint,checkpoint_training_sources=sources,access_policy=relative,access_policy_sha256=sha(scopepath),
        runtime_scope_path=remote+'/workspace/C-VRP_Cold-chainVehicleRoutingProblem/'+relative,
        primary_gate=draft['primary_gate'],job_cap_s=draft['job_cap_s'],primary_retries=0,
        resources=draft['resources'],parent_budget_used=12,parent_budget_sha256=sha(budget),new_validation_configurations=0,
        m1_status='STOP',outer_test=False,formal_seeds=False,training_updates=0,
        source_sha256={p.name:sha(p) for p in (E/'scripts/static_profit').glob('*.py')},
        tests_source_sha256=sha(O/'datafree_tests/result.json'),
        accounting='Counter exact_positions counts real insertion oracle requests, including infeasible/cache hits; singleton_checks counts actual singleton oracle requests; no padding. Truncated work included.',
        timing='Problem loading included; all complete candidates independently audited before work/best admission. Loading/JIT excluded from solve but recorded. All three ranking orders computed in every arm.',
        failure_rule='Stop matrix after first failed/incomplete fixed cell; retain exit/missing cells. No primary retries or additional seeds/steps/modules; gate failures stop WM.')
    path=E/'configs/static_delivery/wm_mechanism_execution_v1.json';dump(path,plan)
    path.with_suffix('.sha256').write_text(sha(path)+'  '+path.name+'\n',encoding='ascii')
    protected={}
    roots=[E/'results/static_delivery/algorithm_baselines',E/'results/static_delivery/algorithm_mechanism_archives',
           E/'results/static_delivery/alns_mechanism_20261021',E/'results/static_delivery/method_identity_design_20261021']
    for root in roots:
        for p in root.rglob('*'):
            if p.is_file():protected[p.relative_to(ROOT).as_posix()]=sha(p)
    for p in [draftpath,E/'docs/static_delivery_research_20261021/MASKCO工作解策略草案_WM_v1.md',budget]:protected[p.relative_to(ROOT).as_posix()]=sha(p)
    dump(O/'protected_before.json',protected)
    dump(O/'budget_admission.json',dict(parent_method='maskco_base',fold=0,used=12,remaining=0,new_validation=0,
        registry=budget.relative_to(E).as_posix(),sha256=sha(budget),train_only=True,m1='STOP'))
    print(json.dumps(dict(cells=96,plan_sha256=sha(path),training_sources=len(unique),source_conditions=len(sources),new_validation=0,training_updates=0)))

if __name__=='__main__':main()
