"""Independent audit of the registered two-stage heatmap train diagnostic."""
import argparse
import csv
import hashlib
import json
import math
from pathlib import Path
import statistics
import sys
from contextlib import ExitStack
from unittest.mock import patch
import numpy as np
sys.path.insert(0,str(Path(__file__).resolve().parents[1]/'scripts'))
from project_paths import EXTENSION_ROOT as E,WORKSPACE_ROOT as ROOT,configure_imports
configure_imports(('static_profit',))
from experiment_scope import Scope,restricted_scope
from profit_core import ProfitTask,verify_research_freeze
from gvns_framework import canonical
from gvns_replay_engineering import independent_components
from heatmap_refresh import initial_input,refreshed_input,INPUTS
O=E/'results/static_delivery/heatmap_refresh_20261022'
L=O/'remote/refresh01';D=L/'outputs/refresh'
PLAN=E/'configs/static_delivery/heatmap_refresh_execution_v1.json'
def sha(p):return hashlib.sha256(p.read_bytes()).hexdigest()
def read(p):return json.loads(p.read_text(encoding='utf-8'))
def save(p,x):
    with p.open('x',encoding='utf-8') as f:json.dump(x,f,ensure_ascii=False,indent=2,allow_nan=False);f.write('\n')
def csvout(p,rows):
    with p.open('x',encoding='utf-8-sig',newline='') as f:
        w=csv.DictWriter(f,fieldnames=list(rows[0]));w.writeheader();w.writerows(rows)
def blocked(*a,**k):raise AssertionError('independent audit does not initialize or search')
def main():
    p=argparse.ArgumentParser();p.add_argument('--verify',action='store_true');args=p.parse_args();plan=read(PLAN)
    assert sha(PLAN)==PLAN.with_suffix('.sha256').read_text().split()[0]
    for name,h in plan['source_sha256'].items():assert sha(E/'scripts/static_profit'/name)==h,name
    for name,h in read(O/'protected_before.json').items():assert sha(ROOT/name)==h,name
    for name,h in read(E/'results/static_delivery/alns_mechanism_20261021/readonly_before.json').items():assert sha(ROOT/name)==h,name
    for name,h in read(L/'output_manifest.json').items():assert sha(L/name)==h,name
    assert int((L/'raw_run.exit').read_text())==int((L/'raw_process.exit.original').read_text())==0
    complete=read(D/'completion.json');identity=read(D/'identity.json')
    assert complete['cells']==32 and complete['paired_first_forward_checks']==16 and complete['weights_unchanged']
    assert identity['steps']==1440 and identity['training_updates']==0 and identity['checkpoint']==plan['checkpoint']
    assert read(D/'input_parity.json')['status']=='EXACT_INPUT_AND_FORWARD_PARITY'
    assert all(t['role']=='train' and t['fold']==0 for t in identity['training_sources'])
    assert read(O/'tests_registered/result.json')['errors']==read(O/'tests_registered/result.json')['failures']==0
    rows=[];differences=[];anytime=[];route_sets=[];cached={};tasks={};raw={};firsts={};events=traces=refreshes=0
    fields=('net_benefit_U','equivalent_loss_cost_U','quality_loss_value_U','distance_km','refrigeration_cost_U','used_vehicles','minimum_quality')
    with ExitStack() as stack:
        stack.enter_context(restricted_scope(Scope.from_dict(read(E/plan['access_policy']))))
        stack.enter_context(patch.object(ProfitTask,'initial',blocked))
        for i,spec in enumerate(plan['runs']):
            r=read(D/f'cell_{i:02d}.json');raw[i]=r;assert r['spec']==spec and r['failure'] is None and r['fixed_work_complete']
            assert r['cpu_affinity']==identity['affinity'] and r['task']['role']=='train' and r['task']['fold']==0
            if spec['case'] not in tasks:tasks[spec['case']]=ProfitTask(spec['case'],fold=0,role='train')
            task=tasks[spec['case']];cap=180 if spec['regime']=='fixed' else 60
            def audit(routes,expected=None):
                key=(spec['case'],canonical(routes))
                if key not in cached:
                    strict=task.evaluate(key[1],audit=True);value=independent_components(task,key[1])
                    for k in fields:assert abs(strict[k]-value[k])<=1e-7,(i,k)
                    cached[key]=value;route_sets.append(dict(case=spec['case'],routes=key[1],independent=value))
                value=cached[key]
                if expected:
                    for k in fields:assert abs(value[k]-expected[k])<=1e-6,(i,k)
                assert abs(value['equivalent_loss_cost_U']-value['quality_loss_value_U']-value['distance_km']*task.c['money']['distance_U_per_km']-value['refrigeration_cost_U'])<=1e-6
                return value
            previous=-math.inf;lasttime=-1
            for e in r['history']:
                value=audit(e['routes'],e['score']);events+=1
                assert e['score']['independently_audited'] and value['net_benefit_U']>previous+1e-7
                assert lasttime<=e['elapsed_s']<=cap
                previous=value['net_benefit_U'];lasttime=e['elapsed_s']
            final=audit(r['routes'],r['final']);assert canonical(r['routes'])==canonical(r['history'][-1]['routes'])
            rng=np.random.default_rng(spec['seed']);current=canonical(r['history'][0]['routes']);completed=0;seen_refreshes=0
            for t in r['trace']:
                traces+=1;assert canonical(t['before_routes'])==current
                assert t['removed']==[int(j) for j in rng.choice(np.arange(1,101),10,replace=False)]
                if t['refresh'] is not None:
                    assert spec['arm']=='refresh5';f=t['refresh'];seen_refreshes+=1;refreshes+=1
                    assert len(f['inserted'])==len(f['pending'])==5 and set(f['inserted'])|set(f['pending'])==set(t['removed'])
                    assert not set(f['inserted'])&set(f['pending'])
                    actual=[j for route in f['partial_routes'] for j in route]
                    assert len(actual)==95 and len(set(actual))==95 and set(actual)==set(range(1,101))-set(f['pending'])
                    for route in f['partial_routes']:assert task.model.route(tuple(route)).feasible
                if t['candidate_routes'] is not None:
                    value=audit(t['candidate_routes'],t['candidate_score'])
                    assert len(t['insertion_order'])==10 and set(t['insertion_order'])==set(t['removed'])
                    if t['refresh'] is not None:assert t['insertion_order'][:5]==t['refresh']['inserted']
                if t['accepted']:
                    assert t['accept_audit_completed_s']<=cap and value['net_benefit_U']>t['before_U']+1e-7
                    current=canonical(t['candidate_routes'])
                if t['completed']:
                    completed+=1
                    if spec['regime']=='fixed':assert t['finished_s']<=cap
            assert completed==r['iterations']
            if spec['regime']=='fixed':assert completed==32
            assert r['initial_forwards'] in (len(r['trace']),len(r['trace'])-1)
            assert r['refresh_forwards']==seen_refreshes and r['forward_calls']==r['initial_forwards']+r['refresh_forwards']
            if spec['arm']=='initial_only':assert seen_refreshes==0
            if spec['regime']=='fixed':assert r['forward_calls']==(32 if spec['arm']=='initial_only' else 64)
            with np.load(D/f'cell_{i:02d}_first.npz') as data:first={k:data[k].copy() for k in data.files}
            firsts[i]=first
            expected,partial=initial_input(task,r['history'][0]['routes'],r['trace'][0]['removed'])
            for k in INPUTS:np.testing.assert_array_equal(first[k],expected[k])
            for t in (1,10,60):
                eligible=[e for e in r['history'] if e['elapsed_s']<=t];e=eligible[-1] if eligible else None
                assert r['anytime'][str(t)]==e
                anytime.append(dict(**spec,seconds=t,net_benefit_U=e['score']['net_benefit_U'] if e else None,
                    completed_s=e['elapsed_s'] if e else None,status='VALID' if e else 'NO_VALID_INCUMBENT'))
            rows.append(dict(**spec,**{k:final[k] for k in fields},distance_cost_U=final['distance_km']*task.c['money']['distance_U_per_km'],
                iterations=r['iterations'],attempted_iterations=len(r['trace']),forward_calls=r['forward_calls'],initial_forwards=r['initial_forwards'],refresh_forwards=r['refresh_forwards'],
                exact_positions=r['operator_counts'].get('exact_positions',0),ranked_positions=r['operator_counts'].get('ranked_positions',0),
                route_requests=r['route_work']['route_requests'],cache_misses=r['route_work']['misses'],
                feature_s=r['feature_seconds'],forward_sync_transfer_s=r['forward_sync_transfer_seconds'],
                reconstruction_s=sum(t['reconstruction_s'] for t in r['trace']),initialization_s=r['timing']['initialization_s'],
                total_s=r['timing']['total_measured_s'],overrun_s=r['timing']['search_overrun_s'],closing_s=r['timing']['closing_audit_s']))
        for pair in range(16):
            ia,ib=[i for i,s in enumerate(plan['runs']) if s['pair']==pair]
            for k in (*INPUTS,'logits'):np.testing.assert_array_equal(firsts[ia][k],firsts[ib][k])
            a0,b0=raw[ia],raw[ib]
            for x,y in zip(a0['trace'],b0['trace']):assert x['removed']==y['removed']
            assert canonical(a0['history'][0]['routes'])==canonical(b0['history'][0]['routes'])
    for case in plan['cases']:
        for seed in plan['seeds']:
            for regime in ('fixed','wall'):
                g={r['arm']:r for r in rows if r['case']==case and r['seed']==seed and r['regime']==regime}
                a,b=g['refresh5'],g['initial_only']
                differences.append(dict(case=case,seed=seed,regime=regime,refresh_minus_initial_U=a['net_benefit_U']-b['net_benefit_U'],
                    loss_cost_reduction_pct=100*(b['equivalent_loss_cost_U']-a['equivalent_loss_cost_U'])/b['equivalent_loss_cost_U']))
    means={regime:statistics.mean(d['refresh_minus_initial_U'] for d in differences if d['regime']==regime) for regime in ('fixed','wall')}
    case_means={case:statistics.mean(d['refresh_minus_initial_U'] for d in differences if d['case']==case and d['regime']=='wall') for case in plan['cases']}
    gates=dict(complete_and_scope_valid=True,fixed_mean_nonnegative=means['fixed']>=0,wall_mean_greater_than_1=means['wall']>1,
        positive_wall_case_means_at_least_3=sum(v>0 for v in case_means.values())>=3)
    excluded=('case','seed','regime','arm','pair');numeric=[k for k in rows[0] if k not in excluded]
    summary=[dict(regime=regime,arm=arm,n=8,**{k:statistics.mean(r[k] for r in rows if r['regime']==regime and r['arm']==arm) for k in numeric}) for regime in ('fixed','wall') for arm in ('initial_only','refresh5')]
    report=dict(status='COMPLETE_INDEPENDENTLY_AUDITED_32_REFRESH_TRAIN_CELLS',means_U=means,wall_case_means_U=case_means,gates=gates,
        direction='RETAIN_TRAIN_CANDIDATE' if all(gates.values()) else 'STOP',events_audited=events,candidate_trace_records=traces,
        refresh_records=refreshes,unique_route_sets_independently_recomputed=len(cached),paired_first_inputs_and_logits_exact=16,
        summary=summary,freeze=verify_research_freeze(),matrix=complete,new_validation=0,parent_budget_used=12,training_updates=0,
        WM='STOP',m1='STOP',GVNS='NO_FURTHER_PERFORMANCE_ITERATION',monitor='PAUSED',validation_authorized=False,formal_test_open=False)
    if args.verify:
        old=read(O/'audit.json')
        for k in ('means_U','wall_case_means_U','gates','direction','events_audited','unique_route_sets_independently_recomputed'):assert old[k]==report[k],k
    else:
        save(O/'audit.json',report);save(O/'independent_routes.json',route_sets)
        csvout(O/'per_cell.csv',rows);csvout(O/'paired_differences.csv',differences);csvout(O/'anytime.csv',anytime)
    print(json.dumps({k:report[k] for k in ('status','means_U','wall_case_means_U','gates','direction','unique_route_sets_independently_recomputed')},ensure_ascii=False))
if __name__=='__main__':main()
