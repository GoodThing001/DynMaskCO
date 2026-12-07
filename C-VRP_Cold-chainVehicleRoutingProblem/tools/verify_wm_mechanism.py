"""Independent route/state/timing audit of the96 registered TRAIN cells. No search."""
import argparse
import csv
import datetime
import hashlib
import json
import math
from pathlib import Path
import statistics
import sys
sys.path.insert(0,str(Path(__file__).resolve().parents[1]/'scripts'))
from project_paths import EXTENSION_ROOT as E,WORKSPACE_ROOT as ROOT
sys.path.insert(0,str(E/'scripts/static_profit'))
from experiment_scope import Scope,restricted_scope
from profit_core import ProfitTask,verify_research_freeze

O=E/'results/static_delivery/wm_mechanism_20261021'
def read(p):return json.loads(p.read_text(encoding='utf-8'))
def sha(p):return hashlib.sha256(p.read_bytes()).hexdigest()
def dump(p,v):p.write_text(json.dumps(v,indent=2,ensure_ascii=False,allow_nan=False)+'\n',encoding='utf-8')
def routes(v):return tuple(tuple(r) for r in v)
def mean(v):return statistics.mean(v)
def outputcsv(p,rows):
    if not rows:return
    with p.open('w',encoding='utf-8-sig',newline='') as f:
        w=csv.DictWriter(f,fieldnames=list(rows[0]));w.writeheader();w.writerows(rows)

def audit(task,path,expected):
    actual=task.evaluate(path,audit=True)
    for key in ('net_benefit_U','equivalent_loss_cost_U','quality_loss_value_U','distance_km','refrigeration_cost_U','minimum_quality','used_vehicles'):
        assert math.isclose(actual[key],expected[key],rel_tol=0,abs_tol=1e-6),(task.ins['name'],key)
    return actual


def main():
    import numpy as np
    p=argparse.ArgumentParser();p.add_argument('--partial',action='store_true');args=p.parse_args()
    planpath=E/'configs/static_delivery/wm_mechanism_execution_v1.json';plan=read(planpath)
    assert sha(planpath)==planpath.with_suffix('.sha256').read_text().split()[0]
    for n,h in read(O/'protected_before.json').items():assert sha(ROOT/n)==h,n
    readonly=read(E/'results/static_delivery/alns_mechanism_20261021/readonly_before.json')
    for n,h in readonly.items():assert sha(ROOT/n)==h,n
    local=O/'remote/wm01';receipt=read(local/'download_verification.json');manifest=read(local/'output_manifest.json')
    for n in receipt['downloaded_verified']:assert sha(local/n)==manifest[n],n
    directory=local/'outputs/wm';identity=read(directory/'identity.json')
    assert identity['plan_sha256']==sha(planpath) and identity['native']==plan['source_sha256']
    assert identity['training_updates']==0 and identity['train_steps_before']==1440 and len(identity['affinity'])==1
    assert identity['checkpoint']==plan['checkpoint'] and identity['checkpoint_training_sources']==plan['checkpoint_training_sources']
    assert identity['access_scope_sha256']==plan['access_policy_sha256']
    scope=Scope('wm-independent-audit',frozenset((0,'train',c) for c in plan['cases']),frozenset({'initialize'}))
    rows=[];missing=[];failures=[];quota=[];anytime=[];details=[];events_count=0;candidate_audits=0
    with restricted_scope(scope):
        for spec in plan['runs']:
            name=f"{spec['case']}_{spec['seed']}_{spec['regime']}_{spec['policy']}_{spec['ranking']}.json"
            path=directory/name
            if not path.exists():missing.append(spec);continue
            r=read(path);task=ProfitTask(spec['case'],fold=0,role='train')
            assert r['task']==task.identity() and r['fold']==0 and r['role']=='train' and not r['formal_experiment']
            assert all(r[k]==spec[k] for k in spec) and len(r['cpu_affinity'])==1
            cap=180 if spec['regime']=='fixed' else 60
            assert r['timing']['budget_s']==cap and r['timing']['gpu_sync_before_start']
            if r['failure'] or not r['fixed_work_complete'] or r['final'] is None:
                failures.append(dict(spec=spec,status=r['status'],failure=r['failure'],fixed_complete=r['fixed_work_complete']));continue
            initial=task.initial();initial_value=task.evaluate(initial,audit=True)
            assert routes(r['history'][0]['routes'])==initial
            current=best=initial;current_value=best_value=initial_value['net_benefit_U']
            expected_events=[(0,initial,best_value)];rng=np.random.default_rng(spec['seed']);completed=0;accepted=0;worse=0;drawdown=0
            sums={}
            for t in r['trace']:
                assert routes(t['before_routes'])==current
                assert abs(t['before_U']-current_value)<1e-6 and abs(t['before_best_U']-best_value)<1e-6
                assert t['removed']==[int(i) for i in rng.choice(np.arange(1,101),10,replace=False)]
                if t['candidate_routes'] is not None and 'score' in t:
                    value=audit(task,t['candidate_routes'],t['score']);candidate_audits+=1
                    if t['status']=='valid':
                        assert t['completed'] and 0<=t['audit_completed_s']<=cap
                        take=spec['policy']=='unconditional_feasible' or value['net_benefit_U']>current_value+1e-7
                        assert t['accepted']==take
                        if take:
                            accepted+=1;worse+=value['net_benefit_U']<current_value-1e-7
                            current=routes(t['candidate_routes']);current_value=value['net_benefit_U']
                        improved=value['net_benefit_U']>best_value+1e-7
                        assert t['best_improved']==improved
                        if improved:
                            best=routes(t['candidate_routes']);best_value=value['net_benefit_U']
                            expected_events.append((t['iteration'],best,best_value))
                        assert abs(t['after_U']-current_value)<1e-6 and abs(t['after_best_U']-best_value)<1e-6
                        drawdown=max(drawdown,best_value-current_value);completed+=1
                        c=t['operator_counts']
                        # Capacity can legitimately leave fewer than eight positions.
                        # Record actual work, never invent requests to reach440.
                        if c.get('exact_positions')!=440:quota.append(dict(spec=spec,iteration=t['iteration'],counts=c))
                        assert c.get('singleton_checks')==55 and 0<=c.get('exact_positions',0)<=440
                    else:
                        assert t['status']=='late' and t['audit_completed_s']>cap and not t['accepted'] and not t['completed']
                else:assert not t['completed'] and not t['accepted']
                for key,value in t['operator_counts'].items():sums[key]=sums.get(key,0)+value
            assert sums==r['operator_counts']
            assert len(expected_events)==len(r['history'])
            for e,(i,rs,val) in zip(r['history'],expected_events):
                assert e['iteration']==i and routes(e['routes'])==rs and abs(e['score']['net_benefit_U']-val)<1e-6
                assert e['elapsed_s']<=cap;audit(task,e['routes'],e['score']);events_count+=1
            assert all(a['elapsed_s']<=b['elapsed_s'] for a,b in zip(r['history'],r['history'][1:]))
            stamps=[datetime.datetime.fromisoformat(e['completed_at_utc']) for e in r['history']]
            assert all(a<=b for a,b in zip(stamps,stamps[1:]))
            assert all(abs((b-a).total_seconds()-(eb['elapsed_s']-ea['elapsed_s']))<2e-6
                for a,b,ea,eb in zip(stamps,stamps[1:],r['history'],r['history'][1:]))
            assert r['iterations']==completed and r['accepted']==accepted and r['accepted_worse']==worse
            assert r['forward_calls']==r['attempted_iterations']==len(r['trace'])
            assert routes(r['routes'])==best and routes(r['current_routes'])==current
            final=audit(task,best,r['final']);audit(task,current,r['current_score'])
            if spec['regime']=='fixed':assert completed==32
            for seconds in (1,10,60):
                eligible=[e for e in r['history'] if e['elapsed_s']<=seconds]
                assert r['anytime'][str(seconds)]==(eligible[-1] if eligible else None)
                anytime.append(dict(**spec,seconds=seconds,valid=bool(eligible),net_benefit_U=eligible[-1]['score']['net_benefit_U'] if eligible else None))
            counts=r['operator_counts'];timing=r['timing']
            assert counts.get('matched_order_positions',0)==3*counts.get('ranked_positions',0)
            rows.append(dict(**spec,**{k:final[k] for k in ('net_benefit_U','equivalent_loss_cost_U','quality_loss_value_U','distance_km','refrigeration_cost_U','minimum_quality','used_vehicles')},
                iterations=completed,attempted=r['attempted_iterations'],forward_calls=r['forward_calls'],accepted=accepted,accepted_worse=worse,max_working_drawdown_U=drawdown,
                exact_positions=counts.get('exact_positions',0),singleton_checks=counts.get('singleton_checks',0),matched_order_positions=counts.get('matched_order_positions',0),
                route_requests=r['route_work']['route_requests'],cache_misses=r['route_work']['misses'],total_s=timing['total_measured_s'],initialization_s=timing['initialization_s'],
                feature_inference_transfer_s=timing['inference_features_transfer_s'],overrun_s=timing['search_overrun_s'],closing_s=timing['closing_audit_s'],
                source=path.relative_to(E).as_posix(),sha256=sha(path)))
            details.append(dict(**spec,routes=[dict(route=q.route,departure=q.departure,returned=q.returned,stops=q.stops,net_benefit_U=q.net_benefit,
                quality_loss_U=q.quality_loss_value,distance=q.distance,refrigeration_U=q.refrigeration_cost) for route in best for q in (task.route(route),)]))
    diffs=[];interactions=[];summary=[]
    for case in plan['cases']:
        for seed in plan['seeds']:
            for regime in ('fixed','wall'):
                gains={}
                for ranking in ('trained','shuffled','distance_top8'):
                    group={r['policy']:r for r in rows if (r['case'],r['seed'],r['regime'],r['ranking'])==(case,seed,regime,ranking)}
                    if len(group)!=2:continue
                    a,b=group['unconditional_feasible'],group['best_only'];delta=a['net_benefit_U']-b['net_benefit_U'];gains[ranking]=delta
                    diffs.append(dict(case=case,seed=seed,regime=regime,ranking=ranking,WM_minus_best_U=delta,
                        relative_loss_reduction_pct=100*(b['equivalent_loss_cost_U']-a['equivalent_loss_cost_U'])/b['equivalent_loss_cost_U']))
                if 'trained' in gains and 'distance_top8' in gains:interactions.append(dict(case=case,seed=seed,regime=regime,trained_gain_minus_distance_gain_U=gains['trained']-gains['distance_top8']))
    for regime in ('fixed','wall'):
        for policy in ('best_only','unconditional_feasible'):
            for ranking in ('trained','shuffled','distance_top8'):
                group=[r for r in rows if (r['regime'],r['policy'],r['ranking'])==(regime,policy,ranking)]
                if group:summary.append(dict(regime=regime,policy=policy,ranking=ranking,n=len(group),**{k:mean(r[k] for r in group) for k in ('net_benefit_U','equivalent_loss_cost_U','quality_loss_value_U','distance_km','refrigeration_cost_U','used_vehicles','iterations','forward_calls','accepted','accepted_worse','max_working_drawdown_U','exact_positions','singleton_checks','cache_misses','total_s','initialization_s','feature_inference_transfer_s','overrun_s','closing_s')}))
    complete=len(rows)==96 and not missing and not failures and receipt['exit_code']==0 and (directory/'completion.json').exists()
    scope_clean=bool(complete and not (directory/'failure.json').exists())
    gate=dict(complete_audited=complete,no_scope_violations=scope_clean)
    if complete:
        complete_record=read(directory/'completion.json')
        assert complete_record['status']=='COMPLETE_96_TRAIN_CELLS' and complete_record['cells']==96
        assert complete_record['training_updates']==0 and complete_record['weights_unchanged'] and complete_record['steps_unchanged']
        trained=lambda regime:[r for r in diffs if r['regime']==regime and r['ranking']=='trained']
        case_means={c:mean(r['WM_minus_best_U'] for r in trained('wall') if r['case']==c) for c in plan['cases']}
        gate.update(fixed_trained_WM_minus_best_U=mean(r['WM_minus_best_U'] for r in trained('fixed')),
            wall_trained_WM_minus_best_U=mean(r['WM_minus_best_U'] for r in trained('wall')),
            wall_case_means=case_means,wall_positive_cases=sum(v>0 for v in case_means.values()),
            wall_interaction_U=mean(r['trained_gain_minus_distance_gain_U'] for r in interactions if r['regime']=='wall'))
        gate['passed']=bool(complete and scope_clean and gate['fixed_trained_WM_minus_best_U']>=0 and gate['wall_trained_WM_minus_best_U']>1 and gate['wall_positive_cases']>=3 and gate['wall_interaction_U']>1)
        gate['decision']='PASS_TRAIN_MECHANISM_ONLY_VALIDATION_CLOSED' if gate['passed'] else 'STOP_WM_NO_RESCUE_EXPERIMENT'
    report=dict(status='COMPLETE_AUDITED_TRAIN_MECHANISM' if complete else 'INCOMPLETE_STOP_NO_RETRY',plan_sha256=sha(planpath),
        expected_cells=96,observed_valid_cells=len(rows),missing=missing,failures=failures,shorter_than440_actual_repairs=quota,
        independent_candidate_audits=candidate_audits,independent_best_incumbents=events_count,summary=summary,gate=gate,
        freeze=verify_research_freeze(),readonly_files_unchanged=len(readonly),budget_used=12,new_validation=0,new_training=0,
        checkpoint_identity=identity,resources=read(directory/'resources.json') if (directory/'resources.json').exists() else None,
        loading=read(directory/'loading.json'),exit_code=receipt['exit_code'],formal_test_open=False,m1='STOP',monitor='PAUSED',
        limits=['Only4 already-seen fold0 train cases,2 search seeds,1 previously trained checkpoint; no validation/generalization/independent training repetitions.',
            'Both neural and distance scores/orders evaluated in all arms; distance control is not no-network deployment time.',
            'Exact insertion requests can include infeasible/cache hits; cache misses are task.route cache misses, not every initializer internal model.route evaluation.',
            'Historical m1 out-of-role fixture access remains disclosed; current scope cannot erase prior geometry visibility.'])
    if not args.partial and not complete:raise RuntimeError('WM incomplete; preserve and use --partial')
    suffix='_partial' if args.partial else ''
    dump(O/('audit'+suffix+'.json'),report);dump(O/('independent_routes'+suffix+'.json'),details)
    outputcsv(O/('per_cell'+suffix+'.csv'),rows);outputcsv(O/('paired_differences'+suffix+'.csv'),diffs)
    outputcsv(O/('interactions'+suffix+'.csv'),interactions);outputcsv(O/('anytime'+suffix+'.csv'),anytime)
    print(json.dumps({k:report[k] for k in ('status','observed_valid_cells','independent_candidate_audits','independent_best_incumbents','gate')}))

if __name__=='__main__':main()
