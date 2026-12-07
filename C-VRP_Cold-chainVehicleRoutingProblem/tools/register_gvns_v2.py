"""New explicit correction authorization. Preserve v1 entirely, no refunds."""
import copy
import datetime
import hashlib
import json
from pathlib import Path
import sys
sys.path.insert(0,str(Path(__file__).resolve().parents[1]/'scripts'))
from project_paths import EXTENSION_ROOT as E,WORKSPACE_ROOT as ROOT
O=E/'results/static_delivery/gvns_qualification_v2_20261022'
def read(p):return json.loads(p.read_text(encoding='utf-8'))
def sha(p):return hashlib.sha256(p.read_bytes()).hexdigest()
def dump(p,v):
    if p.exists():raise ValueError('write-once registry exists')
    p.write_text(json.dumps(v,indent=2,ensure_ascii=False)+'\n',encoding='utf-8')
def main():
    priorpath=E/'configs/static_delivery/gvns_qualification_execution_v1.json';prior=read(priorpath)
    assert prior['runtime']['primary_retries']==0 and prior['expected_cells']==24
    tests=read(O/'datafree_tests_v2/result.json');assert tests['tests']==60 and tests['failures']==tests['errors']==0
    for n,h in tests['source_sha256'].items():assert sha(E/n)==h
    budget=E/'results/static_delivery/algorithm_crossfold_20261021/validation_configuration_registry_v4.json'
    assert read(budget)['reserved_or_spent']['0']['vns']==4
    plan=copy.deepcopy(prior);plan.update(protocol_id='GVNS-TRAIN-QUALIFICATION-v2',created_utc=datetime.datetime.now(datetime.timezone.utc).isoformat(),
        correction_authorization='User explicitly authorized this corrected24-cell matrix once; v1 remains incomplete with3 failed/21 unstarted, no reuse/refund/rule change.',
        prior_registration_sha256=sha(priorpath),prior_study='results/static_delivery/gvns_qualification_20261022',
        worker_entry='scripts/static_profit/run_gvns_qualification_v2.py',matrix_entry='tools/gvns_qualification_matrix_v2.py',
        corrected_engine='gvns_framework_v2.GVNS subclasses the tested DeadlineCheckedGVNS; only completion-time/counter boundary fixes.',
        native_sha256={p.name:sha(p) for p in (E/'scripts/static_profit').glob('*.py')},tests_sha256=sha(O/'datafree_tests_v2/result.json'),
        packaging_preflight='Actual ZIP unpack+SHA+layout+worker/3-method imports in fresh local workspace and remote actual workspace; import-phase file/function tripwires; no solve.')
    scopepath=E/'configs/static_delivery/gvns_qualification_access_v2.json'
    scope=read(E/'configs/static_delivery/gvns_qualification_access_v1.json');scope['scope_id']='gvns-correction-v2-same-four-train-cases'
    dump(scopepath,scope);plan.update(access_policy=scopepath.relative_to(E).as_posix(),access_sha256=sha(scopepath))
    assert plan['runs']==prior['runs'] and plan['gvns']==prior['gvns'] and plan['legacy']==prior['legacy'] and plan['runtime']==prior['runtime'] and plan['budget']==prior['budget']
    path=E/'configs/static_delivery/gvns_qualification_execution_v2.json';dump(path,plan);path.with_suffix('.sha256').write_text(sha(path)+'  '+path.name+'\n',encoding='ascii')
    protected={}
    folders=('algorithm_baselines','algorithm_mechanism_archives','wm_mechanism_20261021','alns_mechanism_20261021','method_identity_design_20261021','gvns_qualification_20261022')
    for folder in folders:
        for p in (E/'results/static_delivery'/folder).rglob('*'):
            if p.is_file():protected[p.relative_to(ROOT).as_posix()]=sha(p)
    for p in (priorpath,E/'configs/static_delivery/gvns_qualification_access_v1.json',budget):protected[p.relative_to(ROOT).as_posix()]=sha(p)
    dump(O/'protected_before.json',protected)
    dump(O/'correction_diff.json',dict(v1_unchanged=True,v1_failures_retained=3,v1_unstarted_retained=21,v1_rules_unchanged=True,
        reused_cells=0,new_expected_cells=24,same_parameters=True,same_matrix=True,same_parent_budget=True,new_validation=0,
        changes=['Corrected engine integrated in real worker','Completion-time counters/budget boundaries corrected','Actual payload local/remote import-only preflight mandatory']))
    print(json.dumps(dict(status='REGISTERED_V2',cells=24,tests=60,plan_sha256=sha(path),validation_new=0)))
if __name__=='__main__':main()
