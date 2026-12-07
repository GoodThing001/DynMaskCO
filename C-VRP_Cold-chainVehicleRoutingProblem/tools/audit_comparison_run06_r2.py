"""Strict independent replay and delivery summary of run06 outputs only."""
import argparse
import collections
import functools
import json
import math
from pathlib import Path
import sys
import time


def main():
    ap=argparse.ArgumentParser();ap.add_argument('--root',type=Path,required=True);ap.add_argument('--parent-run',type=Path,required=True);a=ap.parse_args()
    sys.path.insert(0,str(Path(__file__).resolve().parents[1]/'scripts'))
    from project_paths import configure_imports
    configure_imports(('comparison_methods_v2','comparison_methods','static_profit'))
    import torch
    torch.set_num_threads(1);torch.set_num_interop_threads(1)
    from profit_core import ProfitTask,verify_research_freeze,fold_definition
    from train_v2 import sha,dump
    from validate_routefinder_run06_r2 import load_module
    access=load_module('run06_replay_access',Path(__file__).with_name('current_validation_scope.py'))
    allowed=frozenset((0,'train',c) for c in fold_definition(0)['train'])
    if (a.root/'validation_inputs/RouteFinder/receipt.json').exists():
        allowed|=frozenset((0,'validation',c) for c in ['c205','c206','c207','c208'])
    context=access.restricted_scope(access.Scope('run06-independent-replay',allowed,frozenset(['infer'])))
    context.__enter__();counts=collections.Counter();began=time.monotonic()
    @functools.lru_cache(maxsize=232)
    def task(case,role,profile,q,value):
        access.require_case(case,0,role);access.require_operation('infer')
        return ProfitTask(case,fold=0,role=role,profile=profile,minimum_quality=q,value_multiplier=value)
    def replay(routes,score,identity,kind):
        c=identity['condition'];t=task(identity['case'],identity.get('role','train'),c['profile'],c['minimum_quality'],c['value_multiplier'])
        actual=t.evaluate(routes,audit=True)
        for key in ['net_benefit_U','equivalent_loss_cost_U','quality_loss_value_U','distance_km','refrigeration_cost_U','minimum_quality','used_vehicles']:
            if not math.isclose(actual[key],score[key],abs_tol=1e-7,rel_tol=0):raise ValueError((identity,key,actual[key],score[key]))
        counts[kind]+=1
    def row_replay(row,kind):
        if len(row['routes'])!=len(row['scores']):raise ValueError('Route/score count differs')
        for rr,ss in zip(row['routes'],row['scores']):replay(rr,ss,row['case'],kind)
    def read(p):return json.loads(p.read_text()) if p.exists() else None
    summary=dict(methods=[],validation=[],condition_rows=[],train_panels=[],replay_counts={},
        formal_test_enabled=False,convergence_claim=False,freeze=verify_research_freeze())
    for method in ['RouteFinder','CaDA']:
        folder=a.root/'outputs'/method;groups=collections.defaultdict(list)
        for history in sorted(folder.rglob('training.jsonl')):
            with history.open() as f:
                for line in f:
                    r=json.loads(line);row_replay(r,'new_train_solutions')
                    c=r['case']['condition'];groups[(str(history.relative_to(folder).parent),r['epoch'],c['profile'],c['minimum_quality'])].append(r)
        for (branch,epoch,profile,q),rs in sorted(groups.items()):
            ds=[r['diagnostic'] for r in rs]
            summary['condition_rows'].append(dict(method=method,branch=branch,epoch=epoch,profile=profile,quality=q,tasks=len(rs),
                nonzero_gradients=sum(d['policy_grad_norm_before_clipping_and_weight_decay']>1e-10 for d in ds),
                zero_advantage_fraction=sum(d['advantage_abs_mean']<=1e-10 for d in ds)/len(ds),
                native_active={g:sum(d['gradient_groups'].get(g,{}).get('norm_before_weight_decay',0)>1e-10 for d in ds) for g in ['encoder_or_gnn','decoder','prompt']},
                mean_profit_U=sum(s['net_benefit_U'] for r in rs for s in r['scores'])/sum(len(r['scores']) for r in rs)))
        for name in ['restore_probe_routes.json','original_gradient_chain.json']:
            r=read(folder/name)
            if r:row_replay(r.get('update',r),'discarded_probe_solutions')
        for path in sorted(folder.rglob('train_panel_*.json')):
            data=read(path)
            for r in data['records']:
                ident=dict(r['item'],role='train')
                replay(r['initial_routes'],r['initial_score'],ident,'fixed_panel_solutions')
                for k in ['greedy','sampled','gradient']:
                    for rr,ss in zip(r[k+'_routes'],r[k+'_scores']):replay(rr,ss,ident,'fixed_panel_solutions')
                summary['train_panels'].append(dict(method=method,panel=path.stem,cursor=data['cursor'],item=r['item'],
                    initial_U=r['initial_score']['net_benefit_U'],greedy_U=max(s['net_benefit_U'] for s in r['greedy_scores']),
                    sampled_U=sum(s['net_benefit_U'] for s in r['sampled_scores'])/len(r['sampled_scores']),
                    conditional_entropy=r['conditional_entropy_mean'],canonical_distinct=r['canonical_distinct_solutions'],
                    policy_gradient=r['policy_grad_norm_before_clipping_and_weight_decay'],
                    gradient_groups={g:v['norm_before_weight_decay'] for g,v in r['gradient_groups'].items()},
                    sampled_minus_initial_U=r['sampled_mean_minus_initial_U']))
        checkpoints=[]
        for path in sorted(folder.rglob('*.pt')):
            st=torch.load(path,map_location='cpu',weights_only=False)
            checkpoints.append(dict(path=str(path),sha256=sha(path),cursor=st['cursor'],recipe=st['recipe'],
                optimizer_present=bool(st['optimizer']['state']),rng_present=bool(st['rng']),order_count=len(st['order'])))
        names=['identity.json','next_update_resume.json','training50_review.json','training50_complete.json','resource_accounting.json',
            'chain_cause.json','selected_recipe.json','complete.json','failure.json','timeout.json','degeneration_stop.json',
            'acceptance/train_acceptance_review.json','acceptance/acceptance.json','acceptance/next_update_resume.json']
        records={n:read(folder/n) for n in names if (folder/n).exists()}
        if method=='CaDA':
            for n in ['chain_cause.json','selected_recipe.json']:
                records[n]=read(a.parent_run/'outputs/CaDA'/n)
            records['identity.json']=read(folder/'acceptance/identity.json')
            records['resource_accounting.json']=read(folder/'acceptance/resource_accounting.json')
            records['complete.json']=read(folder/'acceptance/complete.json')
            records['failure.json']=read(folder/'acceptance/failure.json')
            records={k:v for k,v in records.items() if v is not None}
        original_fail=read(a.parent_run/'outputs'/method/'failure.json')
        if original_fail:records['historical_incident_failure.json']=original_fail
        summary['methods'].append(dict(method=method,records=records,checkpoints=checkpoints,
            launch=read(a.root/(method+'_started.json')),not_started=read(a.root/(method+'_not_started.json')),
            exit=(a.root/(method+'.exit')).read_text() if (a.root/(method+'.exit')).exists() else None))
    parent_cada=a.parent_run/'outputs/CaDA'
    for path in sorted(parent_cada.glob('pilot_*/training.jsonl')):
        for line in path.read_text().splitlines():row_replay(json.loads(line),'parent_incident_pilot_solutions')
    original_probe=read(parent_cada/'original_gradient_chain.json')
    if original_probe:row_replay(original_probe['update'],'parent_incident_cause_probe_solutions')
    first_history=parent_cada/'acceptance/training.jsonl'
    if first_history.exists():
        for line in first_history.read_text().splitlines():row_replay(json.loads(line),'parent_incident_formal_step1_solutions')
    original_panel=read(parent_cada/'acceptance/train_panel_before.json')
    if original_panel:
        for r in original_panel['records']:
            ident=dict(r['item'],role='train');replay(r['initial_routes'],r['initial_score'],ident,'parent_incident_fixed_panel_solutions')
            for k in ['greedy','sampled','gradient']:
                for rr,ss in zip(r[k+'_routes'],r[k+'_scores']):replay(rr,ss,ident,'parent_incident_fixed_panel_solutions')
            summary['train_panels'].append(dict(method='CaDA',panel='incident01_train_panel_before',cursor=original_panel['cursor'],
                item=r['item'],initial_U=r['initial_score']['net_benefit_U'],greedy_U=max(s['net_benefit_U'] for s in r['greedy_scores']),
                sampled_U=sum(s['net_benefit_U'] for s in r['sampled_scores'])/len(r['sampled_scores']),
                conditional_entropy=r['conditional_entropy_mean'],canonical_distinct=r['canonical_distinct_solutions'],
                policy_gradient=r['policy_grad_norm_before_clipping_and_weight_decay'],
                gradient_groups={g:v['norm_before_weight_decay'] for g,v in r['gradient_groups'].items()},
                sampled_minus_initial_U=r['sampled_mean_minus_initial_U']))
    for path in sorted((a.root/'validations/RouteFinder').glob('c*.json')):
        r=read(path);ident=r['task']
        if r['routes'] and r['final']:replay(r['routes'],r['final'],ident,'new_validation_solutions')
        for e in r['history']:replay(e['routes'],e['score'],ident,'new_validation_solutions')
        if r.get('policy_best'):replay(r['policy_best']['routes'],r['policy_best']['score'],ident,'new_validation_solutions')
        summary['validation'].append(dict(method='RouteFinder',case=ident['case'],status=r['status'],
            feasible=r['final'] is not None,selected_U=r['final']['net_benefit_U'] if r['selected_incumbent_in_budget'] else None,
            equivalent_loss_U=r['final']['equivalent_loss_cost_U'] if r['selected_incumbent_in_budget'] else None,
            model_U=r['policy_best']['score']['net_benefit_U'] if r.get('policy_best') else None,
            initial_U=r['initial']['net_benefit_U'] if r['initial'] else None,origin=r['selected_origin'],
            elapsed_s=r['elapsed_s'],anytime=r['anytime'],configuration_id=r['configuration_id'],failure=r['failure'],evidence=str(path)))
    summary['replay_counts']=dict(counts);summary['new_route_replays']=sum(counts.values());summary['audit_elapsed_s']=time.monotonic()-began
    destination=a.root/'delivery';destination.mkdir(exist_ok=False);dump(destination/'summary.json',summary)
    print(json.dumps(dict(new_strict_replays=summary['new_route_replays'],formal_test_enabled=False)))
    context.__exit__(None,None,None)


if __name__=='__main__':main()
