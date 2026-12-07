"""Preregister one32-cell heatmap-refresh mechanism study."""
import datetime
import hashlib
import json
from pathlib import Path
import sys
sys.path.insert(0,str(Path(__file__).resolve().parents[1]/'scripts'))
from project_paths import EXTENSION_ROOT as E,WORKSPACE_ROOT as ROOT
O=E/'results/static_delivery/heatmap_refresh_20261022'
def sha(p):return hashlib.sha256(p.read_bytes()).hexdigest()
def read(p):return json.loads(p.read_text(encoding='utf-8'))
def save(p,x):
    with p.open('x',encoding='utf-8') as f:json.dump(x,f,ensure_ascii=False,indent=2);f.write('\n')
def main():
    tests=read(O/'tests_pass/result.json');assert tests['tests']==33 and tests['errors']==tests['failures']==0
    old=read(E/'configs/static_delivery/wm_mechanism_execution_v1.json');checkpoint=old['checkpoint']
    metadata=E/'results/static_delivery/algorithm_dev_20261021/remote/dev09/outputs/upgraded_teachers/train/maskco_base/checkpoint/checkpoint.json'
    assert sha(metadata)==checkpoint['sha256']['checkpoint.json'] and read(metadata)['steps']==1440
    sources=read(metadata)['metadata']['training_tasks'];unique=sorted({(r['fold'],r['role'],r['case']) for r in sources})
    budget=E/'results/static_delivery/algorithm_crossfold_20261021/validation_configuration_registry_v4.json'
    assert sha(budget)==old['parent_budget_sha256']
    scopepath=E/'configs/static_delivery/heatmap_refresh_access_v1.json'
    scope=dict(schema='static-profit-scope-v1',scope_id='maskco-refresh5-fold0-train-only',status='ACTIVE_ACCESS_POLICY',
        allowed=[dict(fold=0,role='train',case=c) for c in old['cases']],operations=['initialize','warmup','infer','search'],
        artifacts=[dict(path=checkpoint['path']+'/checkpoint.json',kind='checkpoint',sha256=checkpoint['sha256']['checkpoint.json'],
            tasks=[dict(fold=f,role=r,case=c) for f,r,c in unique])])
    save(scopepath,scope);runs=[]
    for case in old['cases']:
        for seed in (1000,1001):
            for regime in ('fixed','wall'):
                pair=len(runs)//2;block=pair//2;regime_index=int(regime=='wall')
                order=('initial_only','refresh5') if (block+regime_index)%2==0 else ('refresh5','initial_only')
                runs.extend(dict(case=case,seed=seed,regime=regime,arm=arm,pair=pair) for arm in order)
    remote='/home/hzeng/project/MASKCO-Main/C-VRP_Cold-chainVehicleRoutingProblem/research/heatmap_refresh_20261022/refresh01'
    plan=dict(protocol_id='MASKCO-REFRESH5-TRAIN-v1',status='ACTIVE_TRAIN_MECHANISM_ONLY',created_utc=datetime.datetime.now(datetime.timezone.utc).isoformat(),
        fold=0,role='train',cases=old['cases'],seeds=[1000,1001],runs=runs,expected_cells=32,
        checkpoint=checkpoint,training_sources=sources,access_policy=scopepath.relative_to(E).as_posix(),access_policy_sha256=sha(scopepath),
        runtime_scope_path=remote+'/workspace/C-VRP_Cold-chainVehicleRoutingProblem/'+scopepath.relative_to(E).as_posix(),
        recipe=dict(steps=1440,remove=10,topk=8,repair='vectorized exact regret2',fallback=False,predictor='compiled',precision='highest',accept='strict improvement after independent audit',refresh_after_insertions=5),
        runtime=dict(fixed_rebuilds=32,fixed_guard_s=180,wall_s=60,core_budget_s=3840,job_cap_s=4500,cpu=1,gpu=1,serial=True,threads=1,primary_retries=0),
        gates=dict(fixed_mean_min_U=0,wall_mean_strictly_greater_U=1,wall_positive_cases_min=3,complete_and_scope_valid=True),
        order='AB/BA balanced within each regime (4 pairs each order); reverse by seed and regime; fixed before wall within case/seed; first-forward parity on common online initial state',
        failure_rule='First failed/incomplete main cell or parity failure stops remaining cells; no automatic retry or added cases/seeds/refresh settings',
        source_sha256={p.name:sha(p) for p in (E/'scripts/static_profit').glob('*.py')},tests_sha256=sha(O/'tests_pass/result.json'),
        parent='maskco_base',parent_budget_used=12,new_validation_configurations=0,WM='STOP',m1='STOP',GVNS='NO_FURTHER_PERFORMANCE_ITERATION',formal_seeds=False,outer_test=False,training_updates=0)
    path=E/'configs/static_delivery/heatmap_refresh_execution_v1.json';save(path,plan);path.with_suffix('.sha256').write_text(sha(path)+'  '+path.name+'\n',encoding='ascii')
    protected=read(E/'results/static_delivery/gvns_reuse_search_20261022/protected_before.json')
    for folder in ('gvns_reuse_search_20261022','algorithm_mechanism_archives'):
        for p in (E/'results/static_delivery'/folder).rglob('*'):
            if p.is_file():protected[p.relative_to(ROOT).as_posix()]=sha(p)
    save(O/'protected_before.json',protected)
    save(O/'budget_entry.json',dict(parent='maskco_base',before=12,after=12,new_validation=0,formal_test=False,plan_sha256=sha(path)))
    print(json.dumps(dict(status='REGISTERED_32_REFRESH_CELLS',plan_sha256=sha(path),new_validation=0)))
if __name__=='__main__':main()
