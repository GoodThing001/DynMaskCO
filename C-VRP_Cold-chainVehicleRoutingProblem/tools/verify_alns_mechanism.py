"""Independent train-only audit; no new search, training or validation access."""
import argparse
import csv
import hashlib
import json
import math
from pathlib import Path
import statistics
import sys
sys.path.insert(0,str(Path(__file__).resolve().parents[1]/'scripts'))
from project_paths import EXTENSION_ROOT as E,WORKSPACE_ROOT as ROOT
sys.path.insert(0,str(E/'scripts/static_profit'))
from profit_core import verify_research_freeze
from alns_guided_mechanism import train_task


def read(p):return json.loads(p.read_text(encoding='utf-8'))
def sha(p):return hashlib.sha256(p.read_bytes()).hexdigest()
def dump(p,v):p.write_text(json.dumps(v,indent=2,ensure_ascii=False,allow_nan=False)+'\n',encoding='utf-8')
def mean(x):return statistics.mean(x)
def outputcsv(p,rows):
    if not rows:return
    with p.open('w',encoding='utf-8-sig',newline='') as f:
        w=csv.DictWriter(f,fieldnames=list(rows[0]));w.writeheader();w.writerows(rows)


def audit_score(task,routes,expected):
    actual=task.evaluate(routes,audit=True)
    for k in ('net_benefit_U','quality_loss_value_U','distance_km','refrigeration_cost_U','minimum_quality','used_vehicles','equivalent_loss_cost_U'):
        assert math.isclose(actual[k],expected[k],rel_tol=0,abs_tol=1e-6),(task.ins['name'],k)
    return actual


def main():
    p=argparse.ArgumentParser();p.add_argument('--partial',action='store_true');args=p.parse_args()
    out=E/'results/static_delivery/alns_mechanism_20261021';planpath=E/'configs/static_delivery/alns_mechanism_prereg_v2.json';plan=read(planpath)
    parent=read(planpath.with_name('alns_mechanism_prereg_v1.json'))
    assert sha(planpath)==planpath.with_suffix('.sha256').read_text().split()[0]
    budget=read(out/'budget_admission.json');assert sha(E/budget['registry_path'])==budget['sha256']==plan['budget_sha256']
    for n,h in read(out/'baselines_before.json').items():assert sha(E/n)==h
    readonly=read(out/'readonly_before.json')
    for n,h in readonly.items():assert sha(ROOT/n)==h
    jobs={};rows=[];missing=[];failures=[];quota=[];events=0;details=[];anytime=[]
    for group in ('cpu','r','r2','rc2','probes2'):
        directory=out/'remote'/group
        if not (directory/'download_verification.json').exists():continue
        receipt=read(directory/'download_verification.json');manifest=read(directory/'output_manifest.json')
        for n in receipt['downloaded_verified']:assert sha(directory/n)==manifest[n]
        ident=read(directory/'outputs/mechanism/identity.json')
        assert ident['role']=='train' and ident['fold']==0 and len(ident['affinity'])==1
        if group=='probes2':
            assert ident['primary_searches_executed']==0
            assert ident['registration_sha256']==sha(out/'probe_recovery_registration.json')
        else:
            actual_plan=parent if group in ('cpu','r') else plan
            actual_path=planpath.with_name('alns_mechanism_prereg_v1.json') if group in ('cpu','r') else planpath
            assert ident['plan_sha256']==sha(actual_path)
            assert ident['native']==actual_plan['native_sources']
        jobs[group]=dict(exit_code=receipt['exit_code'],reports=len(receipt['downloaded_verified']),identity=ident,
            resources=read(directory/'outputs/mechanism/resources.json') if (directory/'outputs/mechanism/resources.json').exists() else None,
            loading=read(directory/'outputs/mechanism/loading.json') if (directory/'outputs/mechanism/loading.json').exists() else None,
            started=read(directory/'started.json'))
    pairing={}
    for spec in plan['all_primary_runs']:
        case,seed,arm,regime=(spec[k] for k in ('case','seed','arm','regime'))
        location='cpu' if arm=='original_alns' else ('r' if spec['group']=='r' and arm=='base_maskco' else spec['group']+'2')
        path=out/'remote'/location/'outputs/mechanism'/f'{case}_{seed}_{regime}_{arm}.json'
        if not path.exists():missing.append(spec);continue
        r=read(path);task=train_task(case)
        assert r['task']==task.identity() and r['role']=='train' and not r['formal_experiment']
        assert len(r['cpu_affinity'])==1 and r['seed']==seed and r['regime']==regime
        cap=180 if regime=='fixed' else 60;assert r['timing']['budget_s']==cap
        if arm!='original_alns':assert r['timing']['gpu_sync_before_start']
        initial=task.evaluate(task.initial(),audit=True)
        assert abs(initial['net_benefit_U']-r['initial']['net_benefit_U'])<1e-6
        pairing.setdefault((case,seed,regime),[]).append(initial['net_benefit_U'])
        previous=-math.inf;time_previous=-1
        for e in r['history']:
            assert time_previous<=e['elapsed_s']<=cap;time_previous=e['elapsed_s']
            actual=audit_score(task,e['routes'],e['score']);events+=1
            assert actual['net_benefit_U']>previous;previous=actual['net_benefit_U']
        actual=audit_score(task,r['routes'],r['final'])
        assert r['selected_incumbent_in_budget'] and r['routes']==r['history'][-1]['routes']
        if r['status'] in ('FAILED','INITIALIZATION_TIMEOUT') or not r['fixed_work_complete']:failures.append(dict(spec=spec,status=r['status'],failure=r['failure'],fixed_work_complete=r['fixed_work_complete']))
        for t in (1,10,60):
            eligible=[e for e in r['history'] if e['elapsed_s']<=t]
            assert r['anytime'][str(t)]['incumbent']==(eligible[-1] if eligible else None)
            if regime=='wall':anytime.append(dict(case=case,seed=seed,arm=arm,seconds=t,valid=bool(eligible),net_benefit_U=eligible[-1]['score']['net_benefit_U'] if eligible else None))
        if arm in ('original_alns','trained_alns','shuffled_alns'):
            for e in r['trace']:
                if e['completed_s'] is not None:
                    assert e['candidate_audit_completed_s']<=cap and e['candidate_audit_completed_s']<=e['completed_s']
                    c=e['operator_counts']
                    if arm!='original_alns' and (c['exact_positions']!=440 or c['singleton_checks']!=55):quota.append(dict(spec=spec,iteration=e['iteration'],counts=c))
                    # Independently recompute EVERY working-state objective as well as best.
                    before=task.evaluate(e['before_routes'],audit=True)
                    assert abs(before['net_benefit_U']-e['before_U'])<1e-6
            if arm!='original_alns':assert r['inference_calls']==r['attempted_iterations']
        counts=r['operator_counts'];row=dict(case=case,seed=seed,regime=regime,arm=arm,status=r['status'],
            net_benefit_U=actual['net_benefit_U'],equivalent_loss_cost_U=actual['equivalent_loss_cost_U'],
            **{k:actual[k] for k in ('quality_loss_value_U','distance_km','refrigeration_cost_U','minimum_quality','used_vehicles')},
            iterations=r['iterations'],accepted=r['accepted'],accepted_worse=r['accepted_worse'],
            exact_positions=counts.get('exact_positions',0),singleton_checks=counts.get('singleton_checks',0),
            route_requests=r['route_work']['route_requests'],oracle_cache_misses=r['route_work']['misses'],
            total_s=r['elapsed_s'],initialization_s=r['timing']['initialization_s'],overrun_s=r['timing']['search_overrun_s'],
            closing_s=r['timing']['closing_audit_s'],problem_loading_s=r['problem_loading_s'],source=path.relative_to(E).as_posix(),sha256=sha(path))
        if 'trace' in r:
            row['accepted_improving']=sum(bool(e.get('accepted')) and e.get('candidate_U',-math.inf)>e['before_U']+1e-7 for e in r['trace'])
            row['accepted_equal_objective']=sum(bool(e.get('accepted')) and abs(e.get('candidate_U',math.inf)-e['before_U'])<=1e-7 for e in r['trace'])
            assert row['accepted_improving']+row['accepted_equal_objective']+r['accepted_worse']==r['accepted']
        else:row.update(accepted_improving=r['accepted'],accepted_equal_objective=0)
        rows.append(row)
        details.append(dict(case=case,seed=seed,arm=arm,regime=regime,routes=[dict(route=list(route),departure=q.departure,returned=q.returned,stops=q.stops,net_benefit=q.net_benefit)
            for route in r['routes'] for q in (task.route(tuple(route)),)]))
    assert all(max(v)-min(v)<1e-6 for v in pairing.values())
    differences=[]
    for case in plan['cases']:
        for seed in plan['seeds']:
            for regime in ('fixed','wall'):
                group={r['arm']:r for r in rows if (r['case'],r['seed'],r['regime'])==(case,seed,regime)}
                if len(group)<4:continue
                t=group['trained_alns'];s=group['shuffled_alns']
                if regime=='fixed' and (t['exact_positions'],t['singleton_checks'])!=(s['exact_positions'],s['singleton_checks']):quota.append(dict(case=case,seed=seed,regime=regime,reason='paired total candidate count mismatch'))
                for comparator in ('original_alns','shuffled_alns','base_maskco'):
                    c=group[comparator];assert c['equivalent_loss_cost_U']>0
                    differences.append(dict(case=case,seed=seed,regime=regime,comparator=comparator,
                        delta_U=t['net_benefit_U']-c['net_benefit_U'],relative_loss_reduction_pct=100*(c['equivalent_loss_cost_U']-t['equivalent_loss_cost_U'])/c['equivalent_loss_cost_U']))
    probe_rows=[];probe_missing=[]
    for group in ('r','rc'):
        for case in plan['groups'][group]:
            for seed in plan['seeds']:
                path=out/'remote/probes2/outputs/mechanism'/f'{case}_{seed}_same_state_probes.json'
                if not path.exists():probe_missing.append(dict(case=case,seed=seed));continue
                data=read(path);assert data['role']=='train' and data['fold']==0
                parent_path=out/'remote'/(group+'2')/'outputs/mechanism'/f'{case}_{seed}_fixed_trained_alns.json'
                assert data['parent_sha256']==sha(parent_path)
                parent_events=read(parent_path)['trace'][:8]
                assert len(data['probes'])==8
                for probe,original in zip(data['probes'],parent_events):
                    assert probe['iteration']==original['iteration'] and probe['removed']==original['removed'] and probe['partial_routes']==original['partial_routes']
                    a,b=probe['pair'];task=train_task(case)
                    assert a['shuffled'] is False and b['shuffled'] is True
                    for member in (a,b):audit_score(task,member['routes'],member['score'])
                    if a['operator_counts']['exact_positions']!=440 or b['operator_counts']['exact_positions']!=440 or a['operator_counts']['singleton_checks']!=55 or b['operator_counts']['singleton_checks']!=55:
                        quota.append(dict(case=case,seed=seed,probe_iteration=probe['iteration'],reason='same-state count mismatch'))
                    probe_rows.append(dict(case=case,seed=seed,iteration=probe['iteration'],trained_minus_shuffled_U=a['score']['net_benefit_U']-b['score']['net_benefit_U'],
                        trained_positions=a['operator_counts']['exact_positions'],shuffled_positions=b['operator_counts']['exact_positions']))
    summary=[]
    for regime in ('fixed','wall'):
        for arm in plan['arms']:
            group=[r for r in rows if r['regime']==regime and r['arm']==arm]
            if group:summary.append(dict(regime=regime,arm=arm,n=len(group),**{k:mean([r[k] for r in group]) for k in ('net_benefit_U','equivalent_loss_cost_U','quality_loss_value_U','distance_km','refrigeration_cost_U','used_vehicles','iterations','accepted','accepted_improving','accepted_equal_objective','accepted_worse','exact_positions','singleton_checks','oracle_cache_misses','total_s','initialization_s','overrun_s','closing_s')}))
    excluded=[]
    for path in (out/'remote/r/outputs/mechanism').glob('*_alns.json'):
        if 'original_alns' in path.name:continue
        bad=read(path)
        if bad['status']=='FAILED':
            assert bad['iterations']==0 and bad['failure']=='ValueError: mandatory source customers must occur exactly once'
            excluded.append(dict(source=path.relative_to(E).as_posix(),sha256=sha(path),failure=bad['failure'],iterations=0))
    complete=len(rows)==64 and not missing and not probe_missing and len(jobs)==5 and all(jobs.get(g,{}).get('exit_code')==0 for g in ('cpu','probes2')) and all(jobs.get(g,{}).get('exit_code')==1 for g in ('r','r2','rc2'))
    gate=dict(complete_and_valid=complete and not failures and not quota)
    def diff_mean(regime,comp):return mean([r['delta_U'] for r in differences if r['regime']==regime and r['comparator']==comp])
    if complete:
        probe_cases={c:mean([r['trained_minus_shuffled_U'] for r in probe_rows if r['case']==c]) for c in plan['cases']}
        gate.update(same_state_probe_mean_U=mean([r['trained_minus_shuffled_U'] for r in probe_rows]),same_state_case_means=probe_cases,
            fixed_trained_minus_shuffled_U=diff_mean('fixed','shuffled_alns'),
            wall_differences={c:diff_mean('wall',c) for c in ('original_alns','shuffled_alns','base_maskco')},
            wall_positive_cases={comp:sum(mean([r['delta_U'] for r in differences if r['case']==c and r['regime']=='wall' and r['comparator']==comp])>0 for c in plan['cases']) for comp in ('original_alns','shuffled_alns')})
        gate['mechanism_performance_gate']=bool(gate['complete_and_valid'] and gate['same_state_probe_mean_U']>1 and sum(v>0 for v in probe_cases.values())>=3
            and gate['fixed_trained_minus_shuffled_U']>1 and all(v>1 for v in gate['wall_differences'].values()) and all(v>=3 for v in gate['wall_positive_cases'].values()))
        gate['scope_clean']=not (out/'boundary_deviation.json').exists()
        gate['admit_next_validation_proposal']=gate['mechanism_performance_gate'] and gate['scope_clean']
        gate['decision']='PROPOSE_NEXT_SEPARATELY_AUTHORIZED_VALIDATION' if gate['admit_next_validation_proposal'] else 'STOP_CURRENT_CANDIDATE_NO_ADDITIONAL_SEARCH'
    report=dict(status='COMPLETE_AUDITED_TRAIN_ONLY_MECHANISM' if complete else 'INCOMPLETE_NOT_CONCLUSIVE',
        plan_sha256=sha(planpath),scientific_freeze=verify_research_freeze(),readonly_sources_verified=len(readonly),
        v0_v3_baseline_files_unchanged=len(read(out/'baselines_before.json')),validation_budget_unchanged=True,
        expected_runs=64,observed_runs=len(rows),independent_best_incumbents=events,probe_pairs=len(probe_rows),
        missing=missing,missing_probes=probe_missing,failures=failures,candidate_quota_failures=quota,jobs=jobs,summary=summary,gate=gate,
        excluded_zero_iteration_interface_failures=excluded,original_attempt_process_exit=1,
        postprocessing_process_failures=['r2','rc2'],recovery='Only predeclared probe prefix replayed from immutable primary JSON; no primary search rerun; native primary outcomes retained despite postprocessor exit1.',
        formal_experiment=False,role='train',fold=0,new_validation_configurations=0,outer_test_cases_used=0,
        incidental_test_scope_deviation=read(out/'boundary_deviation.json') if (out/'boundary_deviation.json').exists() else None,
        inference_limits=['One previously trained checkpoint and only2 already-seen geometries; diagnostic, no validation/generalization evidence.',
            'ALNS counter streams pair uniforms, not identical adaptive states/operators. Same-state probes isolate sorting separately.',
            'Equal shortlist position requests do not imply equal unique cache misses, FLOPs or exact time. Original ALNS scans more positions and retains greedy/regret2 mix.',
            'Candidate replaces both repair slots by regret2 aliases; original-vs-candidate is not a pure heatmap-only contrast. No-heatmap regret2 ALNS is a necessary future ablation, not run here.'])
    if not args.partial and not complete:raise RuntimeError('incomplete, use --partial')
    suffix='_partial' if args.partial else ''
    dump(out/('audit'+suffix+'.json'),report);dump(out/('independent_routes'+suffix+'.json'),details)
    outputcsv(out/('per_run'+suffix+'.csv'),rows);outputcsv(out/('paired_differences'+suffix+'.csv'),differences)
    outputcsv(out/('same_state_probes'+suffix+'.csv'),probe_rows);outputcsv(out/('anytime'+suffix+'.csv'),anytime)
    print(json.dumps(dict(status=report['status'],observed_runs=len(rows),incumbents=events,quota_failures=len(quota),failures=failures,summary=summary,gate=gate)))


if __name__=='__main__':main()
