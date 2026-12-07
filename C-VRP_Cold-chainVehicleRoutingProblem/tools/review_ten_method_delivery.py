"""Read-only re-audit of run01. Write findings only to a new review directory."""
import argparse
from collections import Counter
import hashlib
import importlib.util
import json
from pathlib import Path
import sys

sys.path.insert(0,str(Path(__file__).resolve().parents[1]/'scripts'))
from project_paths import WORKSPACE_ROOT as ROOT,EXTENSION_ROOT as EXT,configure_imports
configure_imports(('comparison_methods','static_profit'))
from profit_core import ProfitTask,verify_research_freeze

RUN=ROOT/'CC_Compare/results/ten_methods_20261021/run01'
REVIEW=RUN.parent/'review01'
NEURAL=['AttentionModel','POMO','CaDA','DeepACO','RouteFinder','CaR']

def read(p):return json.loads(p.read_text(encoding='utf-8'))
def sha(p):return hashlib.sha256(p.read_bytes()).hexdigest()
def save(p,x):
    with p.open('x',encoding='utf-8') as f:json.dump(x,f,ensure_ascii=False,indent=2,allow_nan=False)

def full_review():
    REVIEW.mkdir(parents=True,exist_ok=False)
    manifest=read(RUN/'DELIVERY_SHA256.json')['files']
    mismatches=[]
    for name,digest in manifest.items():
        file=ROOT/name
        if not file.is_file() or sha(file)!=digest:mismatches.append(name)
    assert not mismatches,mismatches
    sys.path.insert(0,str(Path(__file__).parent))
    import audit_ten_methods as audit
    result=read(RUN/'comparison_v2.json')
    actual=[]
    for row in result['rows']+result['pilots']:
        actual.append(audit.audit_result(ROOT/row['evidence'],row['method'],row['batch']))
    assert len(actual)==52
    for ref in result['references']:
        audit.enrich(ProfitTask(ref['case'],fold=0,role='validation'),ref['routes'],ref['final'])
    for row in result['controls']:
        task=ProfitTask(row['case'],fold=0,role='validation')
        try:task.evaluate(row['routes'],audit=True)
        except ValueError:pass
        else:raise AssertionError('invalid distance control became feasible')
    event_count=sum(r['valid_history_events'] for r in actual)
    assert event_count==result['independent_replayed_history_events']==1310
    observed={}
    for method in NEURAL:
        folder=RUN/method/'train_full38';identity=read(folder/'identity.json')
        hist=read(folder/'training_history.json');complete=read(folder/'training_complete.json')
        assert len(hist)==38 and set(r['case'] for r in hist)==set(identity['train_cases'])
        assert sha(folder/'checkpoint.pt')==complete['checkpoint_sha256']
        for name,digest in identity['adapter_sha256'].items():assert sha(folder/'source_at_run'/name)==digest
        vals=[r for r in result['rows'] if r['method']==method]
        observed[method]=dict(training_steps=38,nonzero_gradient_steps=sum(r['grad_norm']>0 for r in hist),
             final_vehicle_counts=[r['final']['used_vehicles'] for r in vals],
             mean_net_benefit_U=sum(r['final']['net_benefit_U'] for r in vals)/4,
             condition_coverage='only default main_Product1/0.8; runner has no condition argument',
             checkpoint_sha256=sha(folder/'checkpoint.pt'))
    # Compute what the current registrar would do for a fresh next-study folder.
    old=read(EXT/'results/static_delivery/algorithm_diagnostics_20261021/validation_configuration_registry_v2.json')
    reset_example=dict(method='CaDA',already_spent=result['validation_budget_total']['CaDA'],
        prior_map_value=old['reserved_or_spent_fold0'].get('CaDA',0),
        fresh_study_receipts=0,current_formula_next_total=old['reserved_or_spent_fold0'].get('CaDA',0)+1,
        correct_minimum_next_total=result['validation_budget_total']['CaDA']+1,
        actual_receipt_created=False,validation_run_executed=False)
    report=dict(status='VERIFIED_DELIVERY_WITH_ADAPTER_AND_BUDGET_ISSUES',
        delivery_manifest_files_verified=len(manifest),delivery_manifest_sha256=sha(RUN/'DELIVERY_SHA256.json'),
        current_same_objective_routesets=32,reference_routesets=8,invalid_distance_controls=8,
        pilot_routesets=20,independent_history_events=event_count,neural=observed,
        budgets=result['validation_budget_total'],new_study_budget_reset_counterexample=reset_example,
        scientific_freeze=verify_research_freeze(),source_files_changed=False,
        new_training_steps=0,new_validation_configurations=0,outer_test_cases_used=0,
        scope='route replay and source/checkpoint bytes; numerical network diagnostics saved separately')
    assert all(sha(ROOT/n)==h for n,h in manifest.items())
    save(REVIEW/'delivery_review.json',report)
    print(json.dumps(report,ensure_ascii=True))

def network_diagnostic(method):
    import os
    os.environ['CUDA_VISIBLE_DEVICES']=''
    for k in ('OMP_NUM_THREADS','OPENBLAS_NUM_THREADS','MKL_NUM_THREADS'):os.environ[k]='1'
    import torch
    import numpy as np
    from construct_policies import Policy
    from run_construct import rollout
    torch.set_num_threads(1);torch.set_num_interop_threads(1)
    torch.manual_seed(1000)
    cp=RUN/method/'train_full38/checkpoint.pt';before=sha(cp)
    model=Policy(method,torch.device('cpu'))
    data=torch.load(cp,map_location='cpu',weights_only=False)
    model.load_state_dict(data['model']);model.eval()
    task=ProfitTask('r101',fold=0,role='train')
    if method=='CaDA':
        # These are attention tensors, not generated routing/customer instances.
        q=torch.zeros(1,1,1,2);k=torch.zeros(1,1,3,2)
        v=torch.tensor([[[[1.,0.],[0.,100.],[0.,-1000.]]]])
        allowed=torch.tensor([[[True,False,False]]])
        additive=torch.where(allowed,0.,-torch.inf)
        native=model.native.multi_head_attention
        wrong=native(q,k,v,ninf_mask=allowed)
        expected=native(q,k,v,ninf_mask=additive)
        original=model.native.multi_head_attention
        captured=[]
        def observe(q,k,v,ninf_mask=None,sparse=False):
            if ninf_mask is not None:
                captured.append(dict(dtype=str(ninf_mask.dtype),shape=list(ninf_mask.shape),
                    false_entries=int((~ninf_mask).sum()) if ninf_mask.dtype==torch.bool else None))
            return original(q,k,v,ninf_mask=ninf_mask,sparse=sparse)
        model.native.multi_head_attention=observe
        from frozen_construct import ConstructState
        with torch.no_grad():
            model.encode(task)
            states=[ConstructState(task) for _ in range(4)]
            for s in states:s.step(1)
            lp=model.log_probs(states,np.stack([s.allowed() for s in states]))
            depot_prob=lp.exp()[:,0].tolist()
            entropy=(-(lp.exp()*torch.where(torch.isfinite(lp),lp,torch.zeros_like(lp))).sum(-1)).tolist()
        model.native.multi_head_attention=original
        report=dict(method=method,controlled_attention_fixture_not_customers=True,
            bool_mask_output=wrong.tolist(),additive_mask_output=expected.tolist(),
            actual_decoder_mask_calls=captured,train_case='r101',role='train',
            after_customer_1_depot_probabilities=depot_prob,after_customer_1_entropy=entropy,
            finding='Boolean allowed mask adds 1/0 to scores, rather than excluding forbidden keys. Final action mask still enforces legal choices.',
            causality='This proves mask semantics, not that it alone caused the training collapse.',
            new_training_steps=0,new_validation_configurations=0)
    elif method=='DeepACO':
        with torch.no_grad():routes,scores,ll,paths=rollout(model,task,starts=4,sample=False)
        sequence=torch.tensor(paths)
        missing=[]
        for ant,routeset in enumerate(routes):
            path=sequence[:,ant].tolist()
            raw=Counter(zip(path[:-1],path[1:]))
            expected=Counter((a,b) for r in routeset for a,b in zip((0,)+tuple(r),tuple(r)+(0,)))
            missing.append(dict(ant=ant,first_action=path[0],last_action=path[-1],
                missing_directed_edges=[dict(edge=list(edge),count=count) for edge,count in (expected-raw).items()]))
        report=dict(method=method,train_case='r101',role='train',ants=4,
            pheromone_path_missing_edges=missing,
            finding='rollout action tensor excludes initial depot and final depot; native update_pheronome only deposits consecutive edges, omitting these route-boundary edges.',
            new_training_steps=0,new_validation_configurations=0)
    else:raise ValueError(method)
    assert sha(cp)==before
    report.update(checkpoint_sha256=before,checkpoint_unchanged=True)
    save(REVIEW/(method+'_train_only_diagnostic.json'),report)
    print(json.dumps(report,ensure_ascii=True))

if __name__=='__main__':
    p=argparse.ArgumentParser();p.add_argument('--method',choices=['CaDA','DeepACO']);a=p.parse_args()
    if a.method:network_diagnostic(a.method)
    else:full_review()
