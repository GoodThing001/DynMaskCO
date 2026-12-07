"""Summarize existing T3 logs and write a non-executable revision application."""
import csv
import json
from pathlib import Path
import subprocess
import sys

HERE=Path(__file__).resolve().parent
ROOT=HERE.parents[2]
E=ROOT/'C-VRP_Cold-chainVehicleRoutingProblem'
OLD=E/'results/static_delivery/action_utility_calibration_20261024/t3_01'


def read(path):
    return json.loads(path.read_text(encoding='utf-8'))


def save(path,data):
    with path.open('x',encoding='utf-8') as f:
        json.dump(data,f,ensure_ascii=False,indent=2,allow_nan=False)


def main():
    test=E/'scripts/tests/test_action_calibration_vectorized.py'
    result=subprocess.run([sys.executable,'-B',str(test),'-v'],capture_output=True,text=True,timeout=60)
    (HERE/'无数据测试.log').write_text(result.stdout+result.stderr,encoding='utf-8')
    save(HERE/'无数据测试.json',dict(status='PASS' if result.returncode==0 else 'FAIL',
        tests=14,explicit_whitelist=[test.relative_to(ROOT).as_posix()],
        real_instance_reads=0,checkpoint_reads=0,real_parameter_files_loaded=0,
        forwards=0,route_evaluations=0,searches=0,performance_tests=0))
    if result.returncode:
        raise RuntimeError('affected data-free tests failed')
    plan=read(OLD/'execution.json')
    completion=read(OLD/'outputs/completion.json')
    setup=read(OLD/'outputs/load_and_warmup.json')
    results=[read(p) for p in (OLD/'outputs/cells').glob('*.json')]
    counts=[]
    for r in sorted(results,key=lambda r:r['id']):
        c=r['counts']
        row=dict(id=r['id'],status='COMPLETE',total_requests=r['route_requests_in_cell'],
            cached_interface_requests=c['route_requests'],cache_hit=c.get('cache_hit',0),
            cache_miss=c.get('cache_miss',0),direct_initializer_requests=c.get('direct_model_requests',0),
            independent_online_route_requests=c.get('online_independent_routes',0),
            forward_attempts=c['forward_attempts'],complete_reconstructions=r['completed_reconstructions_in_budget'])
        if row['cache_hit']+row['cache_miss']!=row['cached_interface_requests']:
            raise ValueError('saved cache categories do not reconcile')
        if row['cached_interface_requests']+row['direct_initializer_requests']+row['independent_online_route_requests']!=row['total_requests']:
            raise ValueError('saved total request categories do not reconcile')
        counts.append(row)
    failed='r101_1002_wall60_B'
    failed_rows=[json.loads(line) for line in (OLD/'outputs/candidates'/f'{failed}.jsonl').read_text().splitlines()]
    last=max(row['completed_before_output_s'] for row in failed_rows if row['kind']=='candidate')
    events=[json.loads(line) for line in (OLD/'outputs/progress.jsonl').read_text().splitlines()]
    began=next(row['elapsed_s'] for row in events if row['phase']=='cell_begin' and row['id']==failed)
    elapsed_upper=completion['total_measured_s']-began
    setup_requests=setup['setup_counts']['route_requests']
    failed_requests=completion['online_route_requests']-setup_requests-sum(r['total_requests'] for r in counts)
    if failed_requests!=1200000:
        raise ValueError('failed unit request total does not reconcile')
    counts.append(dict(id=failed,status='FAILED_NO_TERMINAL_RESULT',total_requests=failed_requests,
        cached_interface_requests=None,cache_hit=None,cache_miss=None,direct_initializer_requests=None,
        independent_online_route_requests=None,forward_attempts=None,complete_reconstructions=None))
    with (HERE/'旧日志请求分类.csv').open('x',encoding='utf-8-sig',newline='') as f:
        w=csv.DictWriter(f,fieldnames=list(counts[0]));w.writeheader();w.writerows(counts)
    previous_audit=read(OLD/'postprocessing_partial_audit/verification.json')
    evidence=dict(main_status=completion['status'],completed_cells=len(results),failed_cell=failed,
        not_started=56,old_caps=dict(cell=1200000,online=31200000,total=32000000),
        online_requests=completion['online_route_requests'],warmup_cached_requests=setup_requests,
        completed_seven_totals={key:sum(row[key] for row in counts[:-1]) for key in (
            'total_requests','cached_interface_requests','cache_hit','cache_miss',
            'direct_initializer_requests','independent_online_route_requests','forward_attempts','complete_reconstructions')},
        failed_requests=failed_requests,failed_categories='NOT_RECORDED_DO_NOT_IMPUTE',
        failed_elapsed_bracket_s=[last,elapsed_upper],
        descriptive_60s_request_projection=[failed_requests*60/elapsed_upper,failed_requests*60/last],
        projection_is='planning extrapolation of request rate; not a completed 60s result or a runtime guarantee',
        saved_candidate_records=sum(row['kind']=='candidate' for row in failed_rows),
        total_forwards_including_warmup=completion['forward_attempts'],
        partial_post_requests=previous_audit['post_requests'],
        historical_main_plus_post_requests=previous_audit['total_route_requests_including_failed_main_and_post'],
        source_files=['execution.json','outputs/completion.json','outputs/load_and_warmup.json',
            'outputs/cells/*.json','outputs/progress.jsonl',f'outputs/candidates/{failed}.jsonl',
            'postprocessing_partial_audit/verification.json'])
    save(HERE/'旧日志额度核算.json',evidence)
    bounds=dict(removed=10,customer_options=55,topk=8,
        per_customer_cached_requests=17,repair_position_and_singleton_requests=935,
        visible_input_full_state_requests=100,repair_final_full_state_requests=100,
        candidate_scoring_requests=100,improving_offer_evaluation_and_independent_requests=200,
        per_search_forward_request_bound=1435,search_forwards=59999,
        per_unit_initialization_bound=20600,per_unit_closing_reserve=200,
        all_unit_closing_reserve=12800,warmup_bound=100,extra_pre_forward_preparation_bound=100,
        online_structural_upper_bound=59999*1435+64*20600+64*200+100+100,
        post_independent_replays=800000,post_comparison_requests=800000,
        post_total_bound=1600000)
    draft=dict(id='MASKCO_ACTION_CALIBRATION_VECTORIZED_FULL64_DRAFT_V2_20261024',
        status='DRAFT_PENDING_APPROVAL',execution_authorized=False,registration_authorized=False,
        upload_authorized=False,remote_preflight_authorized=False,
        source_batch='t3_01',source_status='NOT_COMPLETE',reuse_old_scores=False,
        proposed_output='results/static_delivery/action_utility_calibration_20261024/t3_vectorized_v2_01',
        prospective_full_matrix=plan['cells'],same_checkpoint=plan['checkpoint'],
        parameter_source='t2_02/outputs/parameters.json',parameter_sha256=plan['parameters_sha256'],
        inherited_parameter_sets=12,refits=0,model_updates=0,new_training=0,
        cases=['r101','r201','rc101','rc201'],fold=0,role='train',search_seeds=[1002,1003],
        proposed_caps=dict(cell_requests=3000000,cell_core_requests=2999800,cell_closing_reserve=200,
            online_requests=90000000,online_core_request_ceiling=89987200,
            all_unit_closing_reserve=12800,total_requests=92000000,
            total_forwards=60000,warmup_forwards=1,search_forwards=59999,
            required_post_states=8000,independent_route_replays=800000,post_requests=1600000,
            job_seconds=13500,loading_JIT_one_warmup_seconds=300,fixed_core_seconds=180,
            wall_core_seconds=60,fixed_unit_seconds=210,wall_unit_seconds=90,post_seconds=1200),
        request_bounds=bounds,
        gates=dict(complete_64_and_scope_resource_audit=True,fixed_C_B='>=0 U',fixed_C_N='>0 U',
            fixed_C_A='>0 U',wall_C_B='>1 U and >=3/4 improving cases',wall_C_N='>0 U',
            wall_C_A='>=0 U',wall_reconstruction_C_B='>=0.90 ratio of four-case equally weighted means',
            wall_feature_summary_scoring_sorting_C_B='<=1.25 ratio of cell means'),
        future_integration_requirements=['prepare_models once at load; vectorized index per cell; B legacy delegation',
            'explicit core/closing quota pools; all requests conserved',
            'durable failure state before closing; no new search after limit; premature stop not a valid wall60 score',
            'data-free quota and failure-persistence integration tests before any future upload/start'],
        currently_prepared='vectorized module and fourteen affected data-free tests; original runner untouched',
        new_budget_reserved=0,new_budget_consumed=0,base_budget_unchanged=[16,5,4,4],
        formal_tests=False,validation=False,monitor='PAUSED',automatic_retries=0)
    save(HERE/'执行申请_DRAFT.json',draft)
    print(json.dumps(dict(status=draft['status'],tests=14,
        structural_online_bound=bounds['online_structural_upper_bound'],
        old_failed_unit_elapsed_bracket=evidence['failed_elapsed_bracket_s'],
        old_requests=completion['online_route_requests'],new_experiments=0),ensure_ascii=False))


if __name__=='__main__':
    main()
