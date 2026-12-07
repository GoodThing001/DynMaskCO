"""Write-once TRAIN-only preregistration. Does not load any original instance."""
import datetime
import hashlib
import itertools
import json
from pathlib import Path
import random
import sys
sys.path.insert(0,str(Path(__file__).resolve().parents[1]/'scripts'))
from project_paths import EXTENSION_ROOT as E,WORKSPACE_ROOT as ROOT
O=E/'results/static_delivery/gvns_qualification_20261022'
def sha(p):return hashlib.sha256(p.read_bytes()).hexdigest()
def read(p):return json.loads(p.read_text(encoding='utf-8'))
def dump(p,v):
    if p.exists():raise ValueError('registration exists; never overwrite')
    p.write_text(json.dumps(v,indent=2,ensure_ascii=False,allow_nan=False)+'\n',encoding='utf-8')

def main():
    tests=read(O/'datafree_tests_v2/result.json');assert tests['tests']==41 and tests['failures']==tests['errors']==0
    for n,h in tests['source_sha256'].items():assert sha(E/n)==h
    assert read(E/'results/static_delivery/wm_mechanism_20261021/readiness.json')['candidate_stopped']
    assert read(E/'results/static_delivery/alns_mechanism_20261021/readiness.json')['candidate_stopped']
    cases=['r101','r201','rc101','rc201'];methods=['gvns','vns','alns'];seeds=[1000,1001]
    spec=E/'docs/static_delivery_research_20261021/强GVNS实现规格_v1.md'
    scopepath=E/'configs/static_delivery/gvns_qualification_access_v1.json'
    dump(scopepath,dict(schema='static-profit-scope-v1',scope_id='gvns-qualification-four-train-cases',status='ACTIVE_ACCESS_POLICY',
        allowed=[dict(fold=0,role='train',case=c) for c in cases],operations=['initialize','search'],artifacts=[]))
    runs=[];blocks=[];order=methods.copy();random.Random(1000).shuffle(order)
    for block,(case,seed) in enumerate(itertools.product(cases,seeds)):
        ordered=order[block%3:]+order[:block%3];indexes=[]
        for lane,method in enumerate(ordered):
            indexes.append(len(runs));runs.append(dict(case=case,seed=seed,method=method,block=block,lane=lane))
        blocks.append(indexes)
    budget=E/'results/static_delivery/algorithm_crossfold_20261021/validation_configuration_registry_v4.json'
    charge=ROOT/'CC_Compare/results/validation_baselines_20261021/validation_configuration_charge.json'
    assert read(budget)['reserved_or_spent']['0']['vns']==4 and read(charge)['methods']['vns']['total_count_including_this_study']==4
    plan=dict(protocol_id='GVNS-TRAIN-QUALIFICATION-v1',created_utc=datetime.datetime.now(datetime.timezone.utc).isoformat(),status='ACTIVE_TRAIN_QUALIFICATION_ONLY',
        cases=cases,seeds=seeds,methods=methods,runs=runs,blocks=blocks,expected_cells=24,fold=0,role='train',seconds=60,
        gvns=dict(neighborhoods=['relocate','swap','two_opt','two_opt_star'],best_improvement=True,epsilon_U=1e-7,
            k_max=4,rvns_initial_proposals=16,shake_retries_per_step=64,outer_safety_limit=100000,canonical='sort vehicle list only; never reverse a route'),
        legacy=dict(source='profit_search.py:vns_search/alns_search via unchanged timed_search.classical_search',iterations=1000000,remove_count_alns=10),
        runtime=dict(max_workers=3,logical_cpus_per_cell=1,threads=1,gpu=False,job_cap_s=900,cell_guard_s=90,primary_retries=0,
            scheduling='8 sequential case/seed blocks; 3 concurrent single-core fresh-process cells per block; method-to-core Latin rotation; same server',
            cpu_admission='3 idle cores below logical92, each usage<10%, distinct physical cores if available; RAM>=8GiB,disk>=10GiB; no task preemption'),
        failure_rule='Any cell nonzero/missing invalidates completeness; finish its already running siblings then stop future blocks; preserve failure and no automatic rerun.',
        qualification='Source/spec + data-free tests + independent money/constraints/incumbent/scan/cutoff audits. Complete scans required for any local optimum declaration.',
        performance='All paired differences vs fixed VNS/ALNS at case/seed level, no gate chosen from performance, no automatic validation admission.',
        budget=dict(parent='vns',fold0_used=4,fold0_remaining=8,new_validation=0,no_reset=True,
            sources={budget.relative_to(ROOT).as_posix():sha(budget),charge.relative_to(ROOT).as_posix():sha(charge)},
            merge='union of same historical configurations, not sum of ledger totals; future GVNS inherits vns'),
        specification=dict(path=spec.relative_to(E).as_posix(),sha256=sha(spec)),access_policy=scopepath.relative_to(E).as_posix(),access_sha256=sha(scopepath),
        native_sha256={p.name:sha(p) for p in (E/'scripts/static_profit').glob('*.py')},tests_sha256=sha(O/'datafree_tests_v2/result.json'),
        implementation_identity='Self-implemented GVNS generic-framework cold-chain adaptation; no claim of author routing-code reproduction; existing VNS unchanged.',
        project_native_license='No repository-level license found; no new distribution license granted or author-code license imputed.',
        m1='STOP',WM='STOP',outer_test=False,formal_seeds=False,training_steps=0,periodic_monitor='PAUSED')
    path=E/'configs/static_delivery/gvns_qualification_execution_v1.json';dump(path,plan)
    path.with_suffix('.sha256').write_text(sha(path)+'  '+path.name+'\n',encoding='ascii')
    protected={}
    for folder in ('algorithm_baselines','algorithm_mechanism_archives','wm_mechanism_20261021','alns_mechanism_20261021','method_identity_design_20261021'):
        for p in (E/'results/static_delivery'/folder).rglob('*'):
            if p.is_file():protected[p.relative_to(ROOT).as_posix()]=sha(p)
    for p in (spec,budget,charge,E/'configs/static_delivery/wm_mechanism_execution_v1.json',E/'configs/static_delivery/wm_mechanism_access_v1.json'):
        protected[p.relative_to(ROOT).as_posix()]=sha(p)
    dump(O/'protected_before.json',protected)
    print(json.dumps(dict(cells=24,tests=41,plan_sha256=sha(path),validation_new=0,parent_vns_used=4,parent_remaining=8)))

if __name__=='__main__':main()
