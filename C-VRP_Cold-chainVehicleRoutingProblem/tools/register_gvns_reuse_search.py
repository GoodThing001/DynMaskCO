"""Preregister the single32-cell, train-only exact-reuse comparison."""
import datetime
import hashlib
import json
from pathlib import Path
import sys
sys.path.insert(0,str(Path(__file__).resolve().parents[1]/'scripts'))
from project_paths import EXTENSION_ROOT as E,WORKSPACE_ROOT as ROOT
O=E/'results/static_delivery/gvns_reuse_search_20261022'
PLAN=E/'configs/static_delivery/gvns_reuse_search_execution_v1.json'
def read(p):return json.loads(p.read_text(encoding='utf-8'))
def sha(p):return hashlib.sha256(p.read_bytes()).hexdigest()
def save(p,x):
    with p.open('x',encoding='utf-8') as f:json.dump(x,f,ensure_ascii=False,indent=2);f.write('\n')
def main():
    tests=read(O/'tests_pass/result.json');assert tests['tests']==98 and tests['errors']==tests['failures']==0
    budget=E/'results/static_delivery/algorithm_crossfold_20261021/validation_configuration_registry_v4.json'
    assert read(budget)['reserved_or_spent']['0']['vns']==4
    prior=read(E/'configs/static_delivery/gvns_qualification_execution_v2.json')
    methods=('gvns_reuse','gvns_v2','vns','alns');runs=[]
    for case in ('r101','r201','rc101','rc201'):
        for seed in (1000,1001):
            block=len(runs)//4;shift=block%4;order=methods[shift:]+methods[:shift]
            for method in order:
                i=len(runs);runs.append(dict(case=case,seed=seed,method=method,pair=block,lane=i%3))
    blocks=[list(range(i,min(i+3,32))) for i in range(0,32,3)]
    policy=dict(schema='static-profit-scope-v1',status='ACTIVE_ACCESS_POLICY',scope_id='gvns-exact-reuse-train-v1',
        allowed=[dict(fold=0,role='train',case=c) for c in prior['cases']],operations=['initialize','search'],artifacts=[])
    policy_path=E/'configs/static_delivery/gvns_reuse_search_access_v1.json';save(policy_path,policy)
    plan=dict(protocol_id='GVNS-EXACT-REUSE-SEARCH-v1',status='ACTIVE_TRAIN_PAIRED_COMPARISON_ONLY',
        created_utc=datetime.datetime.now(datetime.timezone.utc).isoformat(),cases=prior['cases'],seeds=[1000,1001],methods=methods,
        runs=runs,blocks=blocks,expected_cells=32,gvns=prior['gvns'],legacy=prior['legacy'],
        access_policy=policy_path.relative_to(E).as_posix(),access_sha256=sha(policy_path),
        runtime=dict(seconds=60,cell_guard_s=90,job_cap_s=1800,max_processes=3,threads=1,gpu=False,primary_launches=1,primary_retries=0),
        resource_gate=dict(cpu_per_core_percent_below=10,memory_free_GiB_at_least=8,disk_free_GiB_at_least=10,distinct_physical_cores=3),
        balanced_order='Eight Latin-rotated four-arm case/seed pairs, contiguous global order grouped into waves of <=3; lanes rotate by global index modulo3',
        stop_rule='Any main-cell nonzero/failure/timeout stops subsequent waves. No retries. After32 cells stop. Mean paired U_reuse-U_v2 <=0 stops direction; improvement is engineering/performance evidence on these seen training cases only.',
        primary_endpoint='paired60s independent-audit-complete total net benefit U: reuse minus v2; mean over8 pairs',
        secondary_endpoints=['per-case/per-seed differences vs vns and alns','1/10/60s audited incumbent','N1..N4 scans/visits','outer accepts','candidate/route/cache counts','RSS and preparation/closing times'],
        native_sha256={p.name:sha(p) for p in (E/'scripts/static_profit').glob('*.py')},
        test_result_sha256=sha(O/'tests_pass/result.json'),
        worker_entry='scripts/static_profit/run_gvns_reuse_search.py',matrix_entry='tools/gvns_reuse_search_matrix.py',
        budget=dict(new_validation=0,vns_parent_used=4,vns_parent_remaining=8,maskco_fold0_used=12,configuration_parent='vns; no reset or refund'),
        WM='STOP',m1='STOP',formal_seeds=False,outer_test=False,training_steps=0,monitor='PAUSED')
    save(PLAN,plan);PLAN.with_suffix('.sha256').write_text(sha(PLAN)+'  '+PLAN.name+'\n',encoding='ascii')
    protected=read(E/'results/static_delivery/gvns_replay_profile_20261022/protected_before.json')
    for folder in ('gvns_replay_profile_20261022','algorithm_engineering_archives'):
        for p in (E/'results/static_delivery'/folder).rglob('*'):
            if p.is_file():protected[p.relative_to(ROOT).as_posix()]=sha(p)
    for name,h in prior['native_sha256'].items():
        p=E/'scripts/static_profit'/name;assert sha(p)==h;protected[p.relative_to(ROOT).as_posix()]=h
    save(O/'protected_before.json',protected)
    save(O/'budget_entry.json',dict(parent='vns',before=4,after=4,new_validation=0,maskco_fold0_before=12,maskco_fold0_after=12,plan_sha256=sha(PLAN)))
    print(json.dumps(dict(status='REGISTERED_32_CELLS',plan_sha256=sha(PLAN),waves=len(blocks),new_validation=0)))
if __name__=='__main__':main()
