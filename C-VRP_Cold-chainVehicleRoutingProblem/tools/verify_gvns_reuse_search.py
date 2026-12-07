"""Independent route, amount and deadline audit of the32 registered train cells."""
import argparse
import csv
import hashlib
import json
import math
from pathlib import Path
import statistics
import sys
from collections import Counter
from contextlib import ExitStack
from unittest.mock import patch

sys.path.insert(0,str(Path(__file__).resolve().parents[1]/'scripts'))
from project_paths import EXTENSION_ROOT as E,WORKSPACE_ROOT as ROOT,configure_imports
configure_imports(('static_profit',))
from experiment_scope import Scope,restricted_scope
from profit_core import ProfitTask,verify_research_freeze
from gvns_framework import canonical,KINDS
from gvns_replay_engineering import independent_components

O=E/'results/static_delivery/gvns_reuse_search_20261022'
LOCAL=O/'remote/reuse01'
PLAN=E/'configs/static_delivery/gvns_reuse_search_execution_v1.json'
def read(p):return json.loads(p.read_text(encoding='utf-8'))
def sha(p):return hashlib.sha256(p.read_bytes()).hexdigest()
def save(p,x):
    with p.open('x',encoding='utf-8') as f:json.dump(x,f,indent=2,ensure_ascii=False,allow_nan=False);f.write('\n')
def csvout(p,rows):
    if not rows:return
    with p.open('x',encoding='utf-8-sig',newline='') as f:
        w=csv.DictWriter(f,fieldnames=list(rows[0]));w.writeheader();w.writerows(rows)
def blocked(*a,**k):raise AssertionError('audit cannot initialize or search')

def main():
    parser=argparse.ArgumentParser();parser.add_argument('--verify',action='store_true');args=parser.parse_args()
    plan=read(PLAN);assert sha(PLAN)==PLAN.with_suffix('.sha256').read_text().split()[0]
    for name,h in plan['native_sha256'].items():assert sha(E/'scripts/static_profit'/name)==h,name
    for name,h in read(O/'protected_before.json').items():assert sha(ROOT/name)==h,name
    readonly=read(E/'results/static_delivery/alns_mechanism_20261021/readonly_before.json')
    for name,h in readonly.items():assert sha(ROOT/name)==h,name
    assert read(O/'tests_pass/result.json')['errors']==read(O/'tests_pass/result.json')['failures']==0
    for platform in ('local','remote'):
        pre=read(O/f'payload_preflight_{platform}_p2.json')
        assert pre['status']=='PASS_ACTUAL_PAYLOAD_IMPORT_ONLY_NO_SOLVE' and all(v==0 for v in pre['protected_import_phase'].values())
    for n,h in read(LOCAL/'output_manifest.json').items():assert sha(LOCAL/n)==h,n
    assert read(LOCAL/'download_verification.json')['exit_code']==0
    assert int((LOCAL/'process.raw.exit.original').read_text())==int((LOCAL/'run.raw.exit').read_text())==0
    directory=LOCAL/'outputs/qualification';complete=read(directory/'completion.json')
    assert complete['status']=='COMPLETE_32_TRAIN_REUSE_COMPARISON' and complete['cells']==32 and all(v==0 for v in complete['exit_codes'].values())
    assert read(directory/'matrix_identity.json')['plan']==plan
    scope=Scope.from_dict(read(E/plan['access_policy']))
    rows=[];differences=[];anytime=[];scans=[];route_details=[];sets=[];audits=events=transitions=0;initials={}
    fields=('net_benefit_U','equivalent_loss_cost_U','quality_loss_value_U','distance_km','refrigeration_cost_U','minimum_quality','used_vehicles')
    with ExitStack() as stack:
        stack.enter_context(restricted_scope(scope));stack.enter_context(patch.object(ProfitTask,'initial',blocked))
        tasks={};cache={}
        for index,spec in enumerate(plan['runs']):
            path=directory/f'cell_{index:02d}.json';r=read(path);assert r['spec']==spec
            assert r['fold']==0 and r['role']=='train' and r['failure'] is None
            assert len(r['cpu_affinity'])==1 and r['plan_sha256']==sha(PLAN)
            if spec['case'] not in tasks:tasks[spec['case']]=ProfitTask(spec['case'],fold=0,role='train')
            task=tasks[spec['case']]
            def audit(routes,expected=None):
                nonlocal audits
                value_routes=canonical(routes);key=(spec['case'],value_routes)
                if key not in cache:
                    full=task.evaluate(value_routes,audit=True);independent=independent_components(task,value_routes)
                    for k in fields:assert math.isclose(full[k],independent[k],abs_tol=1e-7,rel_tol=0),(index,k)
                    cache[key]=independent;audits+=1;sets.append(dict(case=spec['case'],routes=value_routes,independent=independent))
                value=cache[key]
                if expected is not None:
                    for k in fields:assert math.isclose(value[k],expected[k],abs_tol=1e-6,rel_tol=0),(index,k,value[k],expected[k])
                assert abs(value['equivalent_loss_cost_U']-value['quality_loss_value_U']-value['distance_km']*task.c['money']['distance_U_per_km']-value['refrigeration_cost_U'])<1e-6
                return value
            assert r['history']
            initial=canonical(r['history'][0]['routes']);pair=(spec['case'],spec['seed'])
            if pair in initials:assert initials[pair]==initial
            else:initials[pair]=initial
            last=-math.inf;last_time=-math.inf
            for event in r['history']:
                score=audit(event['routes'],event['score']);events+=1
                assert event['score']['independently_audited'] and 0<=event['elapsed_s']<=60
                assert score['net_benefit_U']>last+1e-7 and event['elapsed_s']>=last_time
                last=score['net_benefit_U'];last_time=event['elapsed_s']
            final=audit(r['routes'],r['final']);assert canonical(r['routes'])==canonical(r['history'][-1]['routes'])
            for t in (1,10,60):
                eligible=[e for e in r['history'] if e['elapsed_s']<=t]
                event=eligible[-1] if eligible else None;assert r['anytime'][str(t)]==event
                score=audit(event['routes'],event['score']) if event else None
                anytime.append(dict(**spec,seconds=t,net_benefit_U=None if score is None else score['net_benefit_U'],
                    completed_s=None if event is None else event['elapsed_s'],status='VALID' if score else 'NO_VALID_INCUMBENT'))
            counts=Counter();visits=Counter();truncated=Counter();accepted=0
            if spec['method'] in ('gvns_reuse','gvns_v2'):
                for event in r['transitions']:
                    value=audit(event['routes'],event['score']);transitions+=1
                    assert event['score']['independently_audited'] and 0<=event['elapsed_s']<=60
                for j,s in enumerate(r['scans']):
                    source=audit(s['source_routes']);assert abs(source['net_benefit_U']-s['source_U'])<=1e-6
                    kind=s['neighborhood'];visits[kind]+=1
                    assert s['syntactic']==s['unique']+s['noops']+s['duplicates']
                    assert 0<=s['started_s']<=s['finished_s']
                    if s['best_neighbor_routes'] is not None:
                        neighbor=audit(s['best_neighbor_routes']);assert abs(neighbor['net_benefit_U']-s['best_neighbor_U'])<=1e-6
                    if s['complete']:
                        counts[kind]+=1;assert s['scan_completed_s']<=60 and s['evaluated']==s['unique']
                    else:
                        truncated[kind]+=1;assert s['truncated'] and j==len(r['scans'])-1
                    if s['accepted']:
                        accepted+=1;assert s['complete'] and s['accepted_completed_s']<=60 and s['best_neighbor_U']>s['source_U']+1e-7
                    if j+1<len(r['scans']):
                        nxt=r['scans'][j+1]
                        if s['accepted']:assert nxt['neighborhood']=='relocate' and canonical(nxt['source_routes'])==canonical(s['best_neighbor_routes'])
                        elif s['complete'] and kind!=KINDS[-1]:assert nxt['neighborhood']==KINDS[KINDS.index(kind)+1] and canonical(nxt['source_routes'])==canonical(s['source_routes'])
                    scans.append(dict(**spec,scan=j,neighborhood=kind,complete=s['complete'],truncated=s['truncated'],accepted=s['accepted'],
                        candidates=s['evaluated'],unique=s['unique'],late_evaluations=s['late_evaluations'],started_s=s['started_s'],finished_s=s['finished_s'],scan_completed_s=s['scan_completed_s']))
                assert accepted==r['stats']['vnd_accepts']
                for optimum in r['local_optima']:
                    assert optimum['complete_neighborhoods']==list(KINDS) and optimum['elapsed_s']<=60
                    assert all(t<=optimum['elapsed_s'] for t in optimum['scan_completion_times'])
                    assert abs(audit(optimum['routes'])['net_benefit_U']-optimum['value'])<=1e-6
                if spec['method']=='gvns_reuse':
                    reuse=r['reuse_stats'];assert not r['live_source_at_end']
                    assert reuse['sources_prepared']==reuse['sources_released'] and reuse['max_live_sources']<=1 and reuse['max_outstanding_proofs']<=1
            for route in r['routes']:
                rr=task.model.route(tuple(route))
                route_details.append(dict(**spec,route=rr.route,departure=rr.departure,returned=rr.returned,stops=rr.stops,
                    distance_km=rr.distance,quality_loss_U=rr.quality_loss_value,refrigeration_U=rr.refrigeration_cost,net_benefit_U=rr.net_benefit))
            stats=r['stats'] or {};reuse=r.get('reuse_stats') or {}
            row=dict(**spec,geometry_sha256=r['task']['geometry_sha256'],**{k:final[k] for k in fields},
                distance_cost_U=final['distance_km']*task.c['money']['distance_U_per_km'],status=r['status'],
                iterations=r['iterations'],best_updates=len(r['history'])-1,accepted=r['accepted_in_budget'],
                candidate_requests=stats.get('candidate_requests'),full_solution_evaluations=r['solution_evaluations']['calls'],
                full_route_requests=r['route_work']['route_requests'],full_cache_misses=r['route_work']['misses'],
                changed_route_requests=reuse.get('changed_route_requests'),changed_cache_misses=reuse.get('changed_cache_misses'),
                uncached_source_route_evaluations=sum(len(s['source_routes']) for s in r.get('reuse_scans',[])),
                source_preparations=reuse.get('sources_prepared'),preparation_s=reuse.get('preparation_s'),
                source_audit_s=reuse.get('source_audit_s'),model_copy_s=reuse.get('model_copy_s'),cache_build_s=reuse.get('cache_build_s'),
                generation_s=reuse.get('generation_s'),release_s=reuse.get('release_s'),
                reuse_evaluation_s=reuse.get('reuse_evaluation_s'),full_evaluation_s=reuse.get('full_evaluation_s'),
                shake_failures=stats.get('shake_failures'),outer_proposals=stats.get('outer_proposals'),outer_accepts=stats.get('outer_accepts'),vnd_accepts=stats.get('vnd_accepts'),
                full_scan_relocate=counts['relocate'] if stats else None,full_scan_swap=counts['swap'] if stats else None,
                full_scan_two_opt=counts['two_opt'] if stats else None,full_scan_two_opt_star=counts['two_opt_star'] if stats else None,
                visit_relocate=visits['relocate'] if stats else None,visit_swap=visits['swap'] if stats else None,
                visit_two_opt=visits['two_opt'] if stats else None,visit_two_opt_star=visits['two_opt_star'] if stats else None,
                truncated_scans=sum(truncated.values()) if stats else None,local_optima=len(r['local_optima']) if stats else None,
                initialization_s=r['timing']['initialization_s'],total_s=r['timing']['total_measured_s'],overrun_s=r['timing']['search_overrun_s'],closing_s=r['timing']['closing_audit_s'],
                problem_loading_s=r['problem_loading_outside_budget_s'],peak_RSS_MiB=r['os_peak_rss_bytes']/2**20,
                cpu_core=r['cpu_affinity'][0],source=path.relative_to(E).as_posix(),sha256=sha(path))
            rows.append(row)
    for case in plan['cases']:
        for seed in plan['seeds']:
            group={r['method']:r for r in rows if r['case']==case and r['seed']==seed};assert set(group)==set(plan['methods'])
            for comparator in ('gvns_v2','vns','alns'):
                a,b=group['gvns_reuse'],group[comparator]
                differences.append(dict(case=case,seed=seed,comparator=comparator,reuse_minus_reference_U=a['net_benefit_U']-b['net_benefit_U'],
                    loss_cost_reduction_pct=100*(b['equivalent_loss_cost_U']-a['equivalent_loss_cost_U'])/b['equivalent_loss_cost_U']))
    excluded=('case','seed','method','pair','lane','geometry_sha256','status','source','sha256')
    numeric=[k for k in rows[0] if k not in excluded]
    summary=[dict(method=m,n=8,**{k:statistics.mean(r[k] for r in rows if r['method']==m) if all(r[k] is not None for r in rows if r['method']==m) else None for k in numeric}) for m in plan['methods']]
    means={m:statistics.mean(r['reuse_minus_reference_U'] for r in differences if r['comparator']==m) for m in ('gvns_v2','vns','alns')}
    report=dict(status='COMPLETE_INDEPENDENTLY_AUDITED_32_TRAIN_CELLS',cells=32,summary=summary,paired_mean_difference_U=means,
        direction_status='STOP' if means['gvns_v2']<=0 else 'POSITIVE_TRAIN_GAIN_PENDING_REVIEW',
        events_audited=events,transitions_audited=transitions,unique_route_sets_independently_recomputed=audits,
        tests=98,freeze=verify_research_freeze(),readonly_sources_unchanged=len(readonly),matrix=complete,
        new_validation=0,vns_parent_used=4,maskco_fold0_used=12,WM='STOP',m1='STOP',monitor='PAUSED',
        strong_baseline_qualified=False,formal_test_open=False,next_matrix_authorized=False)
    if args.verify:
        previous=read(O/'audit.json')
        for k in ('status','paired_mean_difference_U','direction_status','events_audited','transitions_audited','unique_route_sets_independently_recomputed'):assert previous[k]==report[k],k
    else:
        save(O/'audit.json',report);save(O/'independent_route_sets.json',sets);save(O/'independent_final_routes.json',route_details)
        csvout(O/'per_cell.csv',rows);csvout(O/'paired_differences.csv',differences);csvout(O/'anytime.csv',anytime);csvout(O/'vnd_scans.csv',scans)
    print(json.dumps({k:report[k] for k in ('status','paired_mean_difference_U','direction_status','events_audited','unique_route_sets_independently_recomputed')},ensure_ascii=False))
if __name__=='__main__':main()
