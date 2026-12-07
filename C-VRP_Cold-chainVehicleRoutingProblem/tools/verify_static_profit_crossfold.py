"""Independent SHA/role/route/time/quality/money audit of the fixed crossfold development panel."""
import argparse
import csv
import hashlib
import json
import math
from pathlib import Path
import statistics
import sys
from datetime import datetime
sys.path.insert(0,str(Path(__file__).resolve().parents[1]/'scripts'))
from project_paths import EXTENSION_ROOT as E
sys.path.insert(0,str(E/'scripts/static_profit'))
from profit_core import ProfitTask,fold_definition,verify_research_freeze
from training_data import load_teachers,sample_schedule
from recipe_guard import validate_fixed_training_arguments


def read(p):return json.loads(p.read_text(encoding='utf-8'))
def sha(p):return hashlib.sha256(p.read_bytes()).hexdigest()
def dump(p,x):p.write_text(json.dumps(x,indent=2,ensure_ascii=False,allow_nan=False)+'\n',encoding='utf-8')
def mean(v):return statistics.mean(v) if v else None
def csvout(p,rows):
    if rows:
        with p.open('w',encoding='utf-8-sig',newline='') as f:
            w=csv.DictWriter(f,fieldnames=list(rows[0]));w.writeheader();w.writerows(rows)


def score(task,routes,expected):
    actual=task.evaluate(routes,audit=True)
    for key in ('net_benefit_U','equivalent_loss_cost_U','quality_loss_value_U','distance_km',
                'refrigeration_cost_U','minimum_quality','used_vehicles'):
        if not math.isclose(actual[key],expected[key],rel_tol=0,abs_tol=1e-6):raise ValueError((task.identity(),key))
    nominal=task.model.price*sum(n[3] for n in task.ins['nodes'])
    assert abs(nominal-actual['net_benefit_U']-actual['quality_loss_value_U']-actual['distance_km']-actual['refrigeration_cost_U'])<1e-6
    return actual


def main():
    p=argparse.ArgumentParser(description=__doc__);p.add_argument('--partial',action='store_true');args=p.parse_args()
    out=E/'results/static_delivery/algorithm_crossfold_20261021'
    remote=E/'results/static_delivery/algorithm_dev_20261021/remote'
    prereg=E/'configs/static_delivery/crossfold_prereg_v1.json'
    assert sha(prereg)==prereg.with_suffix('.sha256').read_text().split()[0]
    assert sha(out/'validation_configuration_registry_v3.json')==read(prereg)['registry_sha256']
    runtime=read(out/'corrective_runtime_v2.json')
    assert sha(out/'corrective_runtime_v2.json')==(out/'corrective_runtime_v2.sha256').read_text().split()[0]
    registry=read(out/runtime['registry'])
    assert sha(out/runtime['registry'])==runtime['registry_sha256']
    neural_labels={j['fold']:j['label'] for j in runtime['jobs'] if j['phase']=='pipeline'}
    for methods in registry['reserved_or_spent'].values():assert all(n<=12 for n in methods.values())
    assert registry['reserved_or_spent']['0']['maskco_base']==12
    frozen=verify_research_freeze()
    readonly=read(out/'readonly_sources_complete.json')
    assert all(sha(E.parent/n)==h for n,h in readonly.items())
    checks={};incomplete=[]
    for label in [j['label'] for j in runtime['jobs']]:
        root=remote/label;receipt=root/'download_verification.json'
        if not receipt.exists():incomplete.append(label);continue
        r=read(receipt);manifest=read(root/'output_manifest.json')
        for n in r['downloaded_verified']:assert sha(root/n)==manifest[n]
        # The namespace's payload hashes are checked before and after execution by the shell.
        checks[label]=dict(exit_code=r['exit_code'],verified_reports=len(r['downloaded_verified']),
            retained_remote_files=r.get('large_checkpoints_retained_remote',[]),started=read(root/'started.json'))
    rows=[];endpoints=[];missing=[];events=0;route_details=[];pairing={};failures=[]
    for fold in range(4):
        for case in fold_definition(fold)['validation']:
            for method in ('maskco_base','alns','vns'):
                if method=='maskco_base' and fold==0:
                    path=remote/'dev11/outputs/diagnostics/wall'/(f'maskco_base_{case}_trained_top8_m10.json')
                    manifest=read(remote/'dev11/output_manifest.json')
                    assert sha(path)==manifest[path.relative_to(remote/'dev11').as_posix()]
                else:
                    label=neural_labels[fold] if method=='maskco_base' else 'dev'+str(13+fold)
                    path=remote/label/'outputs/crossfold'
                    if method=='maskco_base':path=path/'validation'
                    path=path/(case+'_'+method+'.json')
                if not path.exists():missing.append(dict(fold=fold,case=case,method=method));continue
                r=read(path);task=ProfitTask(case,fold=fold,role='validation')
                assert r['task']==task.identity() and r['role']=='validation' and not r['formal_experiment']
                assert r['timing']['budget_s']==60 and r['elapsed_s']==r['timing']['total_measured_s']
                assert r['timing']['total_measured_s']>=r['timing']['search_finished_s']
                if method!='maskco_base':assert len(r['cpu_affinity'])==1
                else:
                    assert r['timing']['gpu_sync_before_start'] and r['operator_counts'].get('fallback_scans',0)==0
                    assert r['removal_stream']['remove_count']==10 and r['removal_stream']['seed']==1000
                previous=-math.inf;previous_time=-1;utc=None
                for event in r['history']:
                    t=event['elapsed_s'];assert previous_time<=t<=60
                    s=score(task,event['routes'],event['score']);events+=1
                    assert s['net_benefit_U']>previous
                    timestamp=datetime.fromisoformat(event['completed_at_utc'])
                    if utc is not None:assert timestamp>=utc
                    utc=timestamp;previous_time=t;previous=s['net_benefit_U']
                valid=bool(r['selected_incumbent_in_budget'])
                if r['initial']:
                    baseline=task.evaluate(task.initial(),audit=True)
                    for k in baseline:
                        if isinstance(baseline[k],(float,int)):assert abs(baseline[k]-r['initial'][k])<1e-6
                    pairing.setdefault((fold,case),[]).append(r['initial']['net_benefit_U'])
                actual=score(task,r['routes'],r['final']) if r['routes'] else None
                if valid:assert r['routes']==r['history'][-1]['routes']
                failed=r['status'] in ('FAILED','INITIALIZATION_TIMEOUT')
                if failed:failures.append(dict(fold=fold,case=case,method=method,status=r['status'],failure=r['failure']))
                for t in (1,10,60):
                    endpoint=r['anytime'][str(t)];eligible=[e for e in r['history'] if e['elapsed_s']<=t]
                    assert endpoint['incumbent']==(eligible[-1] if eligible else None)
                    endpoints.append(dict(fold=fold,case=case,method=method,seconds=t,
                        valid=bool(eligible),net_benefit_U=eligible[-1]['score']['net_benefit_U'] if eligible else None))
                row=dict(fold=fold,case=case,method=method,status=r['status'],valid_budget_result=valid,
                    failed=failed,source=path.relative_to(E).as_posix(),sha256=sha(path),
                    net_benefit_U=actual['net_benefit_U'] if valid else None,
                    delivered_value_U=actual['net_benefit_U']+actual['distance_km']+actual['refrigeration_cost_U'] if valid else None,
                    **{k:actual[k] if valid else None for k in ('quality_loss_value_U','distance_km','refrigeration_cost_U','minimum_quality','used_vehicles')},
                    iterations=r['iterations'],initialization_s=r['timing']['initialization_s'],
                    total_measured_s=r['timing']['total_measured_s'],search_overrun_s=r['timing']['search_overrun_s'],
                    closing_audit_s=r['timing']['closing_audit_s'],library_loading_s=r.get('one_time_library_loading_s',None),
                    rejected_late_candidates=r['timing']['rejected_late_candidates'])
                rows.append(row)
                if actual:
                    detail=[]
                    for route in r['routes']:
                        q=task.route(tuple(route))
                        detail.append(dict(route=list(route),departure=q.departure,returned=q.returned,stops=q.stops,
                            distance=q.distance,revenue=q.revenue,refrigeration_cost=q.refrigeration_cost,net_benefit=q.net_benefit))
                    route_details.append(dict(fold=fold,case=case,method=method,routes=detail))
    assert all(max(v)-min(v)<1e-6 for v in pairing.values())
    training=[]
    for fold in (1,2,3):
        root=remote/neural_labels[fold]/'outputs/crossfold'
        if not (root/'train/maskco_base_training.json').exists():continue
        cases=fold_definition(fold)['train'];teachers=load_teachers(root/'teachers.json',fold,cases)
        validate_fixed_training_arguments(read(root/'train/run_identity.json')['arguments'],fold)
        plan=read(root/'train/training_plan.json');cp=read(root/'train/maskco_base/checkpoint/checkpoint.json')
        assert cp['model']['variant']=='maskco_base' and cp['model']['profile']=='maskco_256' and cp['steps']==1440 and cp['model']['seed']==1000
        report=read(root/'train/maskco_base_training.json')
        assert len(teachers)==6*len(cases) and plan['teacher_indices']==sample_schedule(len(teachers),1440,1000,'shuffled')
        assert plan['mask_customers']==20 and plan['seed']==1000 and plan['sample_order_seed']==1001
        assert report['actual_train_steps']==1440 and len(report['training'])==1440 and report['parameter_count']==19127808
        assert report['checkpoint_prediction_identical'] and report['optimizer_resume_identical']
        loading_path=root/'validation/model_loading.json'
        loading=read(loading_path) if loading_path.exists() else None
        if loading:
            warm=loading['warmup_task'];assert warm==ProfitTask(cases[0],fold=fold,role='train').identity()
        training.append(dict(fold=fold,training_cases=len(cases),teacher_count=len(teachers),sample_count=1440,
            equivalent_traversals=1440/len(teachers),teacher_exposure_min=min(plan['teacher_indices'].count(i) for i in range(len(teachers))),
            teacher_exposure_max=max(plan['teacher_indices'].count(i) for i in range(len(teachers))),
            training_runtime=read(root/'training_runtime.json') if (root/'training_runtime.json').exists() else None,
            checkpoint_sha256=sha(root/'train/maskco_base/checkpoint/checkpoint.json'),checkpoint_files=cp['files'],
            loading=loading,resources=read(root/'resources.json') if (root/'resources.json').exists() else None,
            validation_resources=read(root/'validation/resources.json') if (root/'validation/resources.json').exists() else None))
    folds=[];contrasts=[]
    fields=['net_benefit_U','delivered_value_U','quality_loss_value_U','distance_km','refrigeration_cost_U','used_vehicles','total_measured_s','closing_audit_s','search_overrun_s']
    for fold in range(4):
        for method in ('maskco_base','alns','vns'):
            group=[r for r in rows if r['fold']==fold and r['method']==method]
            expected=len(fold_definition(fold)['validation'])
            folds.append(dict(fold=fold,method=method,expected=expected,observed=len(group),
                feasible_rate=sum(r['valid_budget_result'] for r in group)/expected,
                failure_or_missing_rate=(sum(r['failed'] for r in group)+expected-len(group))/expected,
                **{k:mean([r[k] for r in group if r[k] is not None]) for k in fields}))
        for case in fold_definition(fold)['validation']:
            group={r['method']:r for r in rows if r['fold']==fold and r['case']==case}
            if len(group)==3 and all(r['valid_budget_result'] for r in group.values()):
                base=group['maskco_base']['net_benefit_U']
                contrasts.append(dict(fold=fold,case=case,base_U=base,
                    base_minus_alns_U=base-group['alns']['net_benefit_U'],base_minus_vns_U=base-group['vns']['net_benefit_U']))
    macro=[]
    for method in ('maskco_base','alns','vns'):
        group=[r for r in folds if r['method']==method]
        macro.append(dict(method=method,geometries_observed=sum(r['observed']>0 for r in group),
            **{k:mean([r[k] for r in group if r[k] is not None]) for k in fields},
            feasible_rate=mean([r['feasible_rate'] for r in group]),failure_or_missing_rate=mean([r['failure_or_missing_rate'] for r in group])))
    complete=not missing and not incomplete and len(training)==3 and all(c['exit_code']==0 for c in checks.values())
    report=dict(status='COMPLETE_AUDITED_DEVELOPMENT_PANEL' if complete else 'INCOMPLETE_NOT_SEALABLE',
        scientific_freeze=frozen,readonly_python_sources_unchanged=len(readonly),prereg_sha256=sha(prereg),
        expected_solve_cells=141,observed_solve_cells=len(rows),independent_incumbents_recomputed=events,
        jobs=checks,missing_jobs=incomplete,missing_cells=missing,failures=failures,training=training,
        excluded_nonconforming_attempt=dict(label='dev17',exit_code=read(remote/'dev17/download_verification.json')['exit_code'],
            neural_validation_cells=0,reason='training highest instead of selected default; stopped and excluded; original checkpoint/log retained; conservative extra slot charged',
            resources=read(remote/'dev17/outputs/crossfold/resources.json') if (remote/'dev17/outputs/crossfold/resources.json').exists() else None,
            note='Extra failed-attempt time and peaks are reported separately; not included in successful fixed-recipe training throughput.'),
        fold_summary=folds,geometry_macro=macro,outer_test_cases_used=0,formal_seeds=[],independent_proposed_method=None,
        limitations=['All four geometries have historical visibility; cyclic validation/test roles are not untouched-data guarantees.',
            'One development seed and four geometry groups only; no confirmatory spatial significance claim.',
            'Fixed ALNS/VNS configurations qualify the same-objective strict-budget comparison, not best-tuned or SOTA strength.',
            'Historical fold0 neural peak memory/complete model loading measurements unavailable; do not fabricate.',
            'Historical fold0 per-model training time is unavailable; the old dev09 total timeout covered multiple models and is not attributed to this checkpoint.',
            'Live shared server: resource gates and own affinities recorded, not exclusive whole-machine reservation.',
            'Instance parsing/oracle construction is outside solve; NN initialization/features/transfers/repair/acceptance audit inside; serialization outside.',
            'Sampled memory peaks are lower bounds; summed tree RSS can double-count shared pages.'])
    suffix='_partial' if args.partial else ''
    if not args.partial and not complete:raise RuntimeError('incomplete: use --partial; no completed baseline')
    dump(out/('crossfold_audit'+suffix+'.json'),report)
    dump(out/('independent_route_details'+suffix+'.json'),route_details)
    csvout(out/('per_instance'+suffix+'.csv'),rows);csvout(out/('anytime'+suffix+'.csv'),endpoints)
    csvout(out/('paired_differences'+suffix+'.csv'),contrasts);csvout(out/('per_fold'+suffix+'.csv'),folds);csvout(out/('geometry_macro'+suffix+'.csv'),macro)
    print(json.dumps({k:report[k] for k in ('status','observed_solve_cells','independent_incumbents_recomputed','missing_jobs','failures','geometry_macro')},ensure_ascii=False))


if __name__=='__main__':main()
