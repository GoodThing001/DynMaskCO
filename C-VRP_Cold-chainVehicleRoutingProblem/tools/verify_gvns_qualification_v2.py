"""Independent TRAIN-only route/scan/time audit. No performance search or training."""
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
from gvns_framework import canonical,KINDS,neighborhood
O=E/'results/static_delivery/gvns_qualification_v2_20261022'

def read(p):return json.loads(p.read_text(encoding='utf-8'))
def sha(p):return hashlib.sha256(p.read_bytes()).hexdigest()
def dump(p,v):p.write_text(json.dumps(v,indent=2,ensure_ascii=False,allow_nan=False)+'\n',encoding='utf-8')
def csvout(p,rows):
    if not rows:return
    with p.open('w',encoding='utf-8-sig',newline='') as f:
        w=csv.DictWriter(f,fieldnames=list(rows[0]));w.writeheader();w.writerows(rows)

def main():
    planpath=E/'configs/static_delivery/gvns_qualification_execution_v2.json';plan=read(planpath)
    assert sha(planpath)==planpath.with_suffix('.sha256').read_text().split()[0]
    for n,h in plan['native_sha256'].items():assert sha(E/'scripts/static_profit'/n)==h,n
    for n,h in read(O/'protected_before.json').items():assert sha(ROOT/n)==h,n
    readonly=read(E/'results/static_delivery/alns_mechanism_20261021/readonly_before.json')
    for n,h in readonly.items():assert sha(ROOT/n)==h,n
    tests=read(O/'datafree_tests_v2/result.json');assert tests['tests']==60 and tests['failures']==tests['errors']==0
    for n,h in tests['source_sha256'].items():assert sha(E/n)==h,n
    local=O/'remote/gvns02p2';manifest=read(local/'output_manifest.json');receipt=read(local/'download_verification.json')
    assert receipt['exit_code']==0
    for n,h in manifest.items():assert sha(local/n)==h,n
    assert int((local/'process.raw.exit.original').read_text())==int((local/'run.raw.exit').read_text())==0
    assert read(local/'payload_manifest.remote.json')==read(local/'stage.json')['manifest']
    directory=local/'outputs/qualification';complete=read(directory/'completion.json')
    assert complete['status']=='COMPLETE_24_TRAIN_QUALIFICATION' and complete['cells']==24 and all(v==0 for v in complete['exit_codes'].values())
    identity=read(directory/'matrix_identity.json');assert identity['plan']==plan
    assert identity['CUDA_VISIBLE_DEVICES']=='' and identity['JAX_PLATFORMS']=='cpu'
    for platform in ('local','remote'):
        preflight=read(O/f'payload_preflight_{platform}_p2.json')
        assert preflight['status']=='PASS_ACTUAL_PAYLOAD_IMPORT_ONLY_NO_SOLVE' and preflight['plan_sha256']==sha(planpath)
        assert preflight['verified_payload_files']==223 and all(v==0 for v in preflight['protected_import_phase'].values())
    for n,h in read(O/'execution_support_lock_p2.json')['source_sha256'].items():assert sha(ROOT/n)==h
    scope=Scope('qualification-independent-audit',frozenset((0,'train',c) for c in plan['cases']),frozenset({'initialize'}))
    rows=[];anytime=[];details=[];scanrows=[];events_total=0;audited_routes=0;transitions_total=0;source_enumerations=0
    with restricted_scope(scope):
        for index,spec in enumerate(plan['runs']):
            path=directory/f'cell_{index:02d}.json';r=read(path);assert r['spec']==spec and r['plan_sha256']==sha(planpath)
            assert r['fold']==0 and r['role']=='train' and not r['formal_experiment'] and not r['failure']
            assert r['cpu_affinity']==[identity['cores'][spec['lane']]]
            task=ProfitTask(spec['case'],fold=0,role='train')
            assert r['task']==task.identity()
            def audit(routes,expected=None):
                nonlocal audited_routes
                value=task.evaluate(routes,audit=True);audited_routes+=1
                if expected is not None:
                    for k in ('net_benefit_U','equivalent_loss_cost_U','quality_loss_value_U','distance_km','refrigeration_cost_U','minimum_quality','used_vehicles'):
                        assert math.isclose(value[k],expected[k],abs_tol=1e-6,rel_tol=0),(index,k)
                return value
            initial=task.initial();assert canonical(r['history'][0]['routes'])==canonical(initial)
            previous=-math.inf;previous_time=-math.inf
            for event in r['history']:
                score=audit(event['routes'],event['score']);events_total+=1
                assert event['score']['independently_audited'] and previous+1e-7<score['net_benefit_U'] and previous_time<=event['elapsed_s']<=60
                datetime.datetime.fromisoformat(event['completed_at_utc'])
                previous,previous_time=score['net_benefit_U'],event['elapsed_s']
            final=audit(r['routes'],r['final']);assert canonical(r['routes'])==canonical(r['history'][-1]['routes'])
            assert r['timing']['budget_s']==60
            assert abs(r['timing']['search_overrun_s']-max(0,r['timing']['search_finished_s']-60))<1e-6
            assert r['timing']['total_measured_s']+1e-6>=r['timing']['search_finished_s']+r['timing']['closing_audit_s']
            for t in (1,10,60):
                eligible=[e for e in r['history'] if e['elapsed_s']<=t];expected=eligible[-1] if eligible else None
                assert r['anytime'][str(t)]==expected
                anytime.append(dict(**spec,seconds=t,valid=expected is not None,net_benefit_U=expected['score']['net_benefit_U'] if expected else None))
            counts={k:0 for k in KINDS};truncated={k:0 for k in KINDS};vnd_accepts=0
            if spec['method']=='gvns':
                assert r['source_kind']=='SELF_IMPLEMENTED_GVNS_FRAMEWORK_ADAPTATION'
                assert r['stats']['rvns_proposals']<=16 and r['stats']['outer_proposals']<=100000
                assert r['stats']['candidate_requests']==r['stats']['feasible_evaluations']+r['stats']['infeasible_evaluations']
                for transition in r['transitions']:
                    audit(transition['routes'],transition['score']);transitions_total+=1
                    assert 0<=transition['elapsed_s']<=60
                for name,state in r['states'].items():
                    if state is not None:assert abs(audit(state['routes'])['net_benefit_U']-state['value'])<1e-6
                assert canonical(r['states']['best']['routes'])==canonical(r['routes'])
                for j,scan in enumerate(r['scans']):
                    source=canonical(scan['source_routes']);source_U=audit(source)['net_benefit_U'];assert abs(source_U-scan['source_U'])<1e-6
                    assert 0<=scan['started_s']<=scan['finished_s']
                    if scan['best_neighbor_routes'] is not None:
                        value=audit(scan['best_neighbor_routes'])['net_benefit_U'];assert abs(value-scan['best_neighbor_U'])<1e-6
                    if scan['complete']:
                        assert 0<=scan['scan_completed_s']<=60 and scan['scan_completed_s']<=scan['finished_s']
                        counts[scan['neighborhood']]+=1;counter={};best=canonical(scan['best_neighbor_routes']) if scan['best_neighbor_routes'] is not None else None;found=best is None
                        # Only enumerate route metadata here, never search by objective.
                        for candidate in neighborhood(source,scan['neighborhood'],counter):found|=candidate==best
                        for k in ('syntactic','unique','noops','duplicates'):assert scan.get(k,0)==counter.get(k,0),(index,j,k)
                        assert found and scan['evaluated']==counter.get('unique',0);source_enumerations+=1
                    else:
                        assert scan['truncated'];truncated[scan['neighborhood']]+=1
                        assert j==len(r['scans'])-1
                    if scan['accepted']:
                        vnd_accepts+=1;assert scan['complete'] and scan['best_neighbor_U']>scan['source_U']+1e-7 and scan['accepted_completed_s']<=60
                    if j+1<len(r['scans']):
                        nxt=r['scans'][j+1]
                        if scan['accepted']:
                            assert nxt['neighborhood']==KINDS[0] and canonical(nxt['source_routes'])==canonical(scan['best_neighbor_routes'])
                        elif scan['complete'] and scan['neighborhood']!=KINDS[-1]:
                            assert nxt['neighborhood']==KINDS[KINDS.index(scan['neighborhood'])+1] and canonical(nxt['source_routes'])==source
                    scanrows.append(dict(case=spec['case'],seed=spec['seed'],scan=j,neighborhood=scan['neighborhood'],complete=scan['complete'],truncated=scan['truncated'],
                        accepted=scan['accepted'],syntactic=scan['syntactic'],unique=scan['unique'],evaluated=scan['evaluated'],feasible=scan['feasible'],
                        elapsed_s=scan['finished_s']-scan['started_s'],scan_completed_s=scan['scan_completed_s'],late_evaluations=scan['late_evaluations'],source_U=scan['source_U'],best_neighbor_U=scan['best_neighbor_U']))
                assert vnd_accepts==r['stats']['vnd_accepts']
                for optimum in r['local_optima']:
                    assert optimum['complete_neighborhoods']==list(KINDS) and optimum['elapsed_s']<=60
                    assert len(optimum['scan_completion_times'])==4 and all(0<=t<=optimum['elapsed_s'] for t in optimum['scan_completion_times'])
                    relevant=[s for s in r['scans'] if s['complete'] and s['scan_completed_s']<=optimum['elapsed_s']][-4:]
                    assert [s['neighborhood'] for s in relevant]==list(KINDS)
                    assert all(s['complete'] and not s['accepted'] and canonical(s['source_routes'])==canonical(optimum['routes']) for s in relevant)
                    assert abs(audit(optimum['routes'])['net_benefit_U']-optimum['value'])<1e-6
            for route in r['routes']:
                q=task.route(tuple(route));details.append(dict(**spec,route=q.route,departure=q.departure,returned=q.returned,stops=q.stops,net_benefit_U=q.net_benefit,distance=q.distance,quality_loss_U=q.quality_loss_value,refrigeration_U=q.refrigeration_cost))
            stats=r['stats'] or {}
            rows.append(dict(**spec,**{k:final[k] for k in ('net_benefit_U','equivalent_loss_cost_U','quality_loss_value_U','distance_km','refrigeration_cost_U','minimum_quality','used_vehicles')},
                iterations=r['iterations'],best_updates=len(r['history'])-1,accepted=r['accepted_in_budget'],acceptance_identity=r['acceptance_identity'],
                candidate_requests=stats.get('candidate_requests'),solution_evaluations=r['solution_evaluations']['calls'],feasible_evaluations=r['solution_evaluations']['feasible'],
                route_requests=r['route_work']['route_requests'],cache_misses=r['route_work']['misses'],shake_failures=stats.get('shake_failures'),
                rvns_proposals=stats.get('rvns_proposals'),outer_proposals=stats.get('outer_proposals'),vnd_accepts=stats.get('vnd_accepts'),
                full_scan_relocate=counts['relocate'],full_scan_swap=counts['swap'],full_scan_two_opt=counts['two_opt'],full_scan_two_opt_star=counts['two_opt_star'],
                truncated_scans=sum(truncated.values()),local_optima=len(r['local_optima']),
                total_s=r['timing']['total_measured_s'],overrun_s=r['timing']['search_overrun_s'],closing_s=r['timing']['closing_audit_s'],
                initialization_s=r['timing']['initialization_s'],problem_loading_s=r['problem_loading_outside_budget_s'],
                peak_RSS_MiB=r['resources']['observed_peak_tree_rss_bytes']/2**20,source=path.relative_to(E).as_posix(),sha256=sha(path)))
    differences=[]
    for case in plan['cases']:
        for seed in plan['seeds']:
            by={r['method']:r for r in rows if r['case']==case and r['seed']==seed}
            assert set(by)==set(plan['methods'])
            for comparator in ('vns','alns'):
                a,b=by['gvns'],by[comparator]
                differences.append(dict(case=case,seed=seed,comparator=comparator,GVNS_minus_reference_U=a['net_benefit_U']-b['net_benefit_U'],
                    loss_cost_reduction_pct=100*(b['equivalent_loss_cost_U']-a['equivalent_loss_cost_U'])/b['equivalent_loss_cost_U']))
    summary=[]
    numeric=[k for k in rows[0] if k not in ('case','seed','method','block','lane','acceptance_identity','source','sha256')]
    for method in plan['methods']:
        group=[r for r in rows if r['method']==method]
        summary.append(dict(method=method,n=len(group),**{k:statistics.mean(r[k] for r in group) if all(r[k] is not None for r in group) else None for k in numeric}))
    report=dict(status='COMPLETE_INDEPENDENTLY_AUDITED_TRAIN_QUALIFICATION',cells=24,mechanism_qualified=True,
        performance_is_separate=True,validation_authorized=False,expected_validation_new=0,vns_budget_used=4,vns_remaining=8,
        rows=len(rows),incumbents_audited=events_total,accepted_transitions_audited=transitions_total,complete_scan_metadata_enumerations=source_enumerations,
        independently_audited_route_sets=audited_routes,summary=summary,differences=differences,freeze=verify_research_freeze(),readonly_sources_unchanged=len(readonly),
        tests=60,matrix=complete,method_identity='Corrected GVNS v2; native random VNS identity preserved',
        source_license=plan['project_native_license'],m1='STOP',WM='STOP',monitor='PAUSED',formal_test_open=False,
        limitations=['Already observed four TRAIN cases,2 search seeds; no validation or statistical/generalization claim.',
            'Full-scan metadata coverage checked independently; best-improvement selection also supported by fixed source/tests. Not a mathematical optimality proof.',
            'Legacy accepted column counts independently audited best updates, not full ALNS working acceptance; full VND/shake counts are GVNS-specific.',
            'Independent route cache misses exclude direct initializer-internal model.route calls; requests are not equal work across methods.',
            'Three concurrent one-core cells with balanced method/core rotation; shared-server noise remains.'])
    dump(O/'audit.json',report);dump(O/'independent_routes.json',details);csvout(O/'per_cell.csv',rows)
    csvout(O/'paired_differences.csv',differences);csvout(O/'vnd_scans.csv',scanrows);csvout(O/'anytime.csv',anytime)
    print(json.dumps({k:report[k] for k in ('status','cells','mechanism_qualified','incumbents_audited','complete_scan_metadata_enumerations')}))

if __name__=='__main__':main()
