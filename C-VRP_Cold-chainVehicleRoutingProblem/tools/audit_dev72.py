"""Replay only this batch's reported final, common, model and anytime solutions."""
import argparse
import importlib.util
import json
import math
from pathlib import Path
import sys
import time


def main():
    ap=argparse.ArgumentParser();ap.add_argument('--root',type=Path,required=True);a=ap.parse_args()
    began=time.monotonic();sys.path.insert(0,str(Path(__file__).resolve().parents[1]/'scripts'))
    from project_paths import configure_imports
    configure_imports(('comparison_methods_v2','comparison_methods','static_profit'))
    spec=importlib.util.spec_from_file_location('experiment_scope',Path(__file__).with_name('run10_scope.py'))
    scope=importlib.util.module_from_spec(spec);sys.modules[spec.name]=scope;spec.loader.exec_module(scope)
    from profit_core import ProfitTask
    plan=json.loads((a.root/'plan.json').read_text());rows=[];replays=references=0
    fields=['net_benefit_U','equivalent_loss_cost_U','quality_loss_value_U','distance_km','refrigeration_cost_U','minimum_quality','used_vehicles']
    with scope.restricted_scope(scope.Scope('run10-replay-reported-solutions',frozenset((0,'validation',c) for c in ['c205','c206','c207','c208']),frozenset(['infer']))):
        for unit in plan['tasks']:
            path=a.root/'units'/unit['unit_id']/'result.json'
            if not path.exists():continue
            data=json.loads(path.read_text());task=ProfitTask(unit['case'],fold=0,role='validation',profile='main_Product1',minimum_quality=.8,value_multiplier=1)
            if data['task']['source_sha256']!=task.identity()['source_sha256']:raise ValueError('Original input identity differs')
            hist=data['history'];selected=data['selected_incumbent_in_budget'];targets=[]
            if selected:
                assert hist and all(0<=x['elapsed_s']<=60 for x in hist)
                assert data['routes']==hist[-1]['routes']
            if data.get('routes') and data.get('final'):targets.append(('final',data['routes'],data['final']))
            initial=next((x for x in hist if x['iteration']==0),None)
            if initial:targets.append(('common_initial',initial['routes'],data['initial']))
            for endpoint in [1,10,60]:
                eligible=[x for x in hist if x['elapsed_s']<=endpoint]
                event=data['anytime'][str(endpoint)]['incumbent']
                assert event==(eligible[-1] if eligible else None)
                if event:targets.append((str(endpoint)+'s',event['routes'],event['score']))
            if data.get('policy_best'):
                event=data['policy_best'];assert event['elapsed_s']<=60
                targets.append(('model_best',event['routes'],event['score']))
            checked={};roles=[]
            for label,routes,expected in targets:
                canonical=tuple(sorted(tuple(r) for r in routes));references+=1
                if canonical not in checked:
                    checked[canonical]=task.evaluate(routes,audit=True);replays+=1
                score=checked[canonical]
                for field in fields:
                    if not math.isclose(score[field],expected[field],abs_tol=1e-7,rel_tol=0):raise ValueError((unit['unit_id'],label,field,score[field],expected[field]))
                roles.append(label)
            if data['timing']['budget_s']!=60. or not data['timing']['input_preparation_included']:
                raise ValueError('Timing contract differs')
            rows.append(dict(unit_id=unit['unit_id'],passed=True,roles=roles,unique_solutions=len(checked),eligible=data['eligible_primary_result']))
    result=dict(passed=True,units_with_results=len(rows),unique_route_replays=replays,reported_references_checked=references,
        rows=rows,elapsed_s=time.monotonic()-began,formal_test_enabled=False)
    (a.root/'audit_complete.json').write_text(json.dumps(result,indent=2)+'\n');print(json.dumps({k:v for k,v in result.items() if k!='rows'}))


if __name__=='__main__':main()
