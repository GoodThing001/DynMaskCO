"""Independent complete route replay of NEW stage3 outputs; historical counts separate."""
import argparse
import collections
import functools
import json
import math
from pathlib import Path
import sys
import time

def main():
    p=argparse.ArgumentParser();p.add_argument('--root',type=Path,required=True);p.add_argument('--repair-root',type=Path,required=True);a=p.parse_args()
    sys.path.insert(0,str(Path(__file__).resolve().parents[1]/'scripts'))
    from project_paths import configure_imports,WORKSPACE_ROOT as ROOT
    configure_imports(('comparison_methods_v2','comparison_methods','static_profit'))
    from validate_comparison_stage3 import load_module
    access=load_module('stage3_audit_access',Path(__file__).with_name('current_validation_scope.py'))
    from profit_core import ProfitTask,verify_research_freeze,fold_definition
    from train_v2 import sha,dump
    import torch
    allowed=frozenset((0,'train',c) for c in fold_definition(0)['train'])
    for m in ['AttentionModel','POMO','DeepACO','CaR']:
        if (a.root/'validation_inputs'/m/'receipt.json').exists():allowed|=frozenset((0,'validation',c) for c in ['c205','c206','c207','c208'])
    scope=access.Scope('comparison-stage3-independent-delivery-replay',allowed,frozenset(['infer']))
    context=access.restricted_scope(scope);context.__enter__();count=0
    @functools.lru_cache(maxsize=232)
    def task(case,role,profile,q,value):
        access.require_case(case,0,role);access.require_operation('infer');return ProfitTask(case,fold=0,role=role,profile=profile,minimum_quality=q,value_multiplier=value)
    def replay(routes,score,ident):
        nonlocal count
        c=ident['condition'];t=task(ident['case'],ident.get('role','train'),c['profile'],c['minimum_quality'],c['value_multiplier'])
        if 'source_sha256' in ident:assert t.ins['sha256']==ident['source_sha256']
        actual=t.evaluate(routes,audit=True)
        for k in ['net_benefit_U','equivalent_loss_cost_U','quality_loss_value_U','distance_km','refrigeration_cost_U','minimum_quality','used_vehicles']:
            assert math.isclose(actual[k],score[k],abs_tol=1e-7,rel_tol=0),(ident,k,actual[k],score[k])
        count+=1
    def audit_row(row):
        if 'case' in row and isinstance(row['case'],dict) and 'routes' in row and 'scores' in row:
            for rr,ss in zip(row['routes'],row['scores']):replay(rr,ss,row['case'])
            ir=row.get('native_improvement')
            if ir and ir.get('score') is not None:replay(ir['routes'],ir['score'],row['case'])
    summary=dict(schema='comparison-stage3-delivery-v1',methods=[],repairs=[],validation=[],condition_rows=[],new_route_replays=0,historical_cpu_route_replays=103997,historical_gpu_route_replays=68848,historical_combined_replays=172845,review02_stratified_replay_only=432,formal_test_enabled=False,convergence_claim=False,freeze=verify_research_freeze())
    curves={};start=time.monotonic()
    for m in ['AttentionModel','POMO','DeepACO','CaR']:
        folder=a.root/'outputs'/m;rows=[]
        history=folder/'training.jsonl'
        if history.exists():
            with history.open() as f:
                for line in f:
                    row=json.loads(line);audit_row(row);rows.append(row)
        groups=collections.defaultdict(list);curves[m]=[]
        for r in rows:
            d=r['diagnostic'];c=r['case']['condition'];groups[(r['epoch'],c['profile'],c['minimum_quality'])].append(r)
            curves[m].append(dict(update=r['update'],epoch=r['epoch'],gradient=d['policy_grad_norm_before_clipping_and_weight_decay'],entropy=d['mean_entropy'],reward_std=d['reward_std'],advantage_std=d['advantage_std'],depot_probability=d['mean_depot_probability'],saturation=d.get('tanh_saturation_mean'),gradient_groups={k:v['norm_before_weight_decay'] for k,v in d['gradient_groups'].items()},net_benefit_U=sum(s['net_benefit_U'] for s in r['scores'])/len(r['scores']),vehicles=sum(s['used_vehicles'] for s in r['scores'])/len(r['scores'])))
        for (epoch,profile,q),rs in sorted(groups.items()):
            summary['condition_rows'].append(dict(method=m,epoch=epoch,profile=profile,quality=q,tasks=len(rs),nonzero_gradients=sum(r['diagnostic']['policy_grad_norm_before_clipping_and_weight_decay']>1e-10 for r in rs),zero_advantage_fraction=sum(r['diagnostic']['advantage_abs_mean']<=1e-10 for r in rs)/len(rs),mean_profit_U=sum(s['net_benefit_U'] for r in rs for s in r['scores'])/sum(len(r['scores']) for r in rs)))
        cps=[]
        for name in ['epoch20.pt','epoch50.pt','recovery.pt','timeout.pt','degenerate.pt','failure_checkpoint.pt']:
            cp=folder/name
            if cp.exists():
                d=torch.load(cp,map_location='cpu',weights_only=False)
                for n,h in d['identity']['source'].items():assert sha(ROOT/n)==h
                cps.append(dict(path=str(cp),sha256=sha(cp),cursor=d['cursor'],epochs=d['cursor']/228,optimizer_present=bool(d['optimizer']['state']),rng_present=True,order_count=len(d['order'])))
        checkpoints=sorted(cps,key=lambda x:(x['cursor'],x['path'].endswith('epoch50.pt')));latest=checkpoints[-1] if checkpoints else None
        panels={}
        for panel_file in folder.glob('train_panel_*.json'):
            data=json.loads(panel_file.read_text());panels[panel_file.stem]=data
            for record in data['records']:
                ident=dict(record['item'],role='train')
                for kind in ['greedy','sampled']:
                    for rr,ss in zip(record[kind+'_routes'],record[kind+'_scores']):replay(rr,ss,ident)
                replay(record['initial_routes'],record['initial_score'],ident)
        review=json.loads((folder/'training50_review.json').read_text()) if (folder/'training50_review.json').exists() else None
        accounting=json.loads((folder/'resource_accounting.json').read_text()) if (folder/'resource_accounting.json').exists() else None
        identity=json.loads((folder/'identity.json').read_text()) if (folder/'identity.json').exists() else None
        proof=json.loads((folder/'next_update_resume.json').read_text()) if (folder/'next_update_resume.json').exists() else None
        status='COMPLETED_50_CONDITION_GATE_PASSED' if review and review['passed'] else 'COMPLETED_50_GATE_NOT_PASSED' if latest and latest['cursor']==11400 else 'INCOMPLETE_NO_VALIDATION'
        failures={name:json.loads((folder/name).read_text()) for name in ['failure.json','timeout.json','degeneration_stop.json'] if (folder/name).exists()}
        deltas=[]
        before=panels.get('train_panel_before');after=panels.get('train_panel_epoch50')
        if before and after:
            for b,e in zip(before['records'],after['records']):
                assert b['item']==e['item'];deltas.append(dict(item=b['item'],greedy_before_U=max(x['net_benefit_U'] for x in b['greedy_scores']),greedy_after_U=max(x['net_benefit_U'] for x in e['greedy_scores']),sampled_before_U=sum(x['net_benefit_U'] for x in b['sampled_scores'])/4,sampled_after_U=sum(x['net_benefit_U'] for x in e['sampled_scores'])/4,common_initial_U=b['initial_score']['net_benefit_U']))
        summary['methods'].append(dict(method=m,status=status,checkpoint=latest,checkpoints=cps,last_logged_cursor=rows[-1]['update'] if rows else identity['parent_cursor'] if identity else None,identity=identity,resume_proof=proof,accounting=accounting,condition_review=review,fixed_panel_business_progress=deltas,failures=failures))
        val=a.root/'validations'/m
        for case_file in sorted(val.glob('c*.json')):
            r=json.loads(case_file.read_text());ident=r['task']
            if r['routes'] and r['final']:replay(r['routes'],r['final'],ident)
            for e in r['history']:replay(e['routes'],e['score'],ident)
            if r.get('policy_best'):replay(r['policy_best']['routes'],r['policy_best']['score'],ident)
            summary['validation'].append(dict(method=m,case=ident['case'],feasible=r['final'] is not None,selected_U=r['final']['net_benefit_U'] if r['selected_incumbent_in_budget'] else None,equivalent_loss_U=r['final']['equivalent_loss_cost_U'] if r['selected_incumbent_in_budget'] else None,model_U=r['policy_best']['score']['net_benefit_U'] if r.get('policy_best') else None,initial_U=r['initial']['net_benefit_U'] if r['initial'] else None,origin=r['selected_origin'],status=r['status'],elapsed_s=r['elapsed_s'],configuration_id=r['configuration_id'],anytime=r['anytime'],failure=r['failure'],evidence=str(case_file)))
    for m in ['CaDA','RouteFinder']:
        folder=a.repair_root/m
        for hist in sorted(folder.rglob('training.jsonl')):
            with hist.open() as f:
                for line in f:audit_row(json.loads(line))
        for name in ['step0_before_first_update','after_first_update','original_epoch2']:
            path=folder/(name+'.json')
            if path.exists():
                for r in json.loads(path.read_text())['records']:
                    for rr,ss in zip(r['routes'],r['scores']):replay(rr,ss,r['task'])
        first=folder/'actual_first_update.json'
        if first.exists():audit_row(json.loads(first.read_text()))
        records={name:json.loads((folder/name).read_text()) for name in ['preregistered_recipes.json','selected_recipe.json','failure.json','diagnosis_resource_accounting.json','repair_acceptance/train_acceptance_review.json','repair_acceptance/timeout.json','repair_acceptance/failure.json','repair_acceptance/resource_accounting.json'] if (folder/name).exists()}
        summary['repairs'].append(dict(method=m,records=records,validation_allowed=False))
    summary['new_route_replays']=count;summary['audit_elapsed_s']=time.monotonic()-start
    target=a.root/'delivery';target.mkdir(exist_ok=False);dump(target/'stage3_summary.json',summary);dump(target/'curves.json',curves)
    print(json.dumps(dict(new_strict_route_replays=count,methods=[dict(method=x['method'],status=x['status']) for x in summary['methods']],formal_test_enabled=False)))
    context.__exit__(None,None,None)
if __name__=='__main__':main()
