"""Run eight locked route pools once, auditing only the actual native endpoints."""
import os
for _key in ('OMP_NUM_THREADS','OPENBLAS_NUM_THREADS','MKL_NUM_THREADS','NUMEXPR_NUM_THREADS','VECLIB_MAXIMUM_THREADS'):
    os.environ[_key]='1'
os.environ['CUDA_VISIBLE_DEVICES']='';os.environ['JAX_PLATFORMS']='cpu'
import argparse
from pathlib import Path
import math
import sys
import time
import traceback

ROOT=Path(__file__).resolve().parents[1]
OUT=ROOT/'outputs'
BASE=Path('/home/hzeng/project/MASKCO-Main/C-VRP_Cold-chainVehicleRoutingProblem/research/economic_destroy_region_20261025/b02/workspace/C-VRP_Cold-chainVehicleRoutingProblem')
sys.path[:0]=[str(ROOT/'source'),str(BASE/'scripts'),str(BASE/'scripts/static_profit')]
from isolated_core import core
from runtime import Ledger,save,read,progress,audit_endpoint,aggregate
from route_pool import lp_data,prepare_native_start,decode_selection,CONDITION
from incumbent_adapter import inspect_adoption_log
from returned_endpoint_gate import require_consistent_return


def validate_inputs():
    request=read(ROOT/'inputs/execution.json');ids=request['input']['context_ids_in_order']
    if len(ids)!=8 or len(set(ids))!=8:raise ValueError('eight unique ordered pools required')
    pools=[]
    for index,ident in enumerate(ids):
        pool=read(ROOT/'inputs/pools'/(ident+'.json'))
        if pool['id']!=ident or pool['case'] not in request['input']['cases'] or pool['condition']!=CONDITION or pool['cutoff_s']!=30:
            raise ValueError('fixed pool identity/condition differs')
        if len(pool['columns'])!=request['input']['expected_columns'][index]:raise ValueError('pool column inventory differs')
        if lp_data(pool)!=read(ROOT/'inputs/models'/(ident+'.json')):raise ValueError('prepared model arrays differ')
        pools.append(pool)
    return request,pools


def run_numeric():
    from experiment_scope import Scope,restricted_scope
    from profit_core import ProfitTask
    request,pools=validate_inputs();ids=request['input']['context_ids_in_order']
    old=read(ROOT/'inputs/archived_contexts8_DRAFT.json')['contexts']
    old_by_pool={r['id'].rsplit('_iteration',1)[0]:r for r in old}
    if set(old_by_pool)!=set(ids):raise ValueError('p07 context-to-pool mapping differs')
    ledger=Ledger(OUT);complete=[];attempted=[];failure=None;task_cache={}
    native_counts=dict(passModel=0,setSolution=0,getSolution=0,run=0,clear=0,presolve=0)
    scope=Scope('route_pool_P1_r01',frozenset((0,'train',c) for c in request['input']['cases']),frozenset())
    start=time.perf_counter();solve_sum=0.
    try:
        with restricted_scope(scope):
            for index,pool in enumerate(pools):
                ident=pool['id'];attempted.append(ident)
                directory=OUT/'pools'/ident;directory.mkdir(parents=True,exist_ok=False)
                ledger.begin('model_submission',5);progress(OUT,ledger,ident,index=index)
                high,submission=prepare_native_start(core,pool,native_limit_s=9,native_log_file=directory/'native_highs.log')
                for key,value in submission['counts'].items():native_counts[key]=native_counts.get(key,0)+value
                save(directory/'start_submission.json',submission);save(OUT/'native_counts.json',native_counts)
                ledger.phase.check();model_seconds=time.perf_counter()-ledger.phase.start
                ledger.take('solver_calls');ledger.begin('solve_raw_return',10);progress(OUT,ledger,ident,index=index)
                native_counts['run']+=1;save(OUT/'native_counts.json',native_counts)
                print('BEGIN_HIGHS '+ident,flush=True)
                call_start=time.perf_counter();run_status=high.run();call_seconds=time.perf_counter()-call_start
                print('END_HIGHS '+ident,flush=True)
                model_status=high.getModelStatus();info=high.getInfo();solution=high.getSolution()
                native_counts['getSolution']+=1
                vector=[float(v) for v in solution.col_value] if solution.value_valid else None
                save(directory/'returned_vector.json',dict(x=vector,value_valid=bool(solution.value_valid)))
                raw=dict(run_status=str(run_status),model_status=str(model_status),info_valid=bool(info.valid),
                    fun=float(info.objective_function_value) if info.valid and math.isfinite(info.objective_function_value) else None,
                    native_call_s=call_seconds,primal_bound=None,valid_upper_U=None)
                save(directory/'native_result.json',raw)
                ledger.phase.check();solve_seconds=time.perf_counter()-ledger.phase.start;solve_sum+=solve_seconds
                if solve_sum>80:raise TimeoutError('80-second aggregate solve/return ceiling')
                ledger.begin('endpoint_qualification_audit_export',20);progress(OUT,ledger,ident,index=index)
                log=(directory/'native_highs.log').read_text(encoding='utf-8')
                adoption=inspect_adoption_log(log,submission['B30_objective'])
                matches=adoption['native_start_messages']
                accepted=bool(run_status in (core.HighsStatus.kOk,core.HighsStatus.kWarning) and
                    model_status in (core.HighsModelStatus.kOptimal,core.HighsModelStatus.kTimeLimit) and
                    info.valid and len(matches)==1 and matches[0]['objective_matches_1e_7'])
                adoption.update(runtime_adoption_verified=accepted,initial_incumbent_verified=accepted,
                    same_object_run=True,run_calls_this_pool=1,model_reloaded_after_submission=False,
                    run_status=str(run_status),model_status=str(model_status))
                save(directory/'runtime_adoption.json',adoption)
                if not accepted:raise RuntimeError('B30 native adoption/target not verified; stop without endpoint substitution')
                consistency=require_consistent_return(directory,[c['loss_cost_U'] for c in pool['columns']],
                    vector,raw['fun'],bool(info.valid),accepted,submission['B30_objective'],log)
                decoded=decode_selection(pool,vector);save(directory/'decoded_endpoint.json',decoded)
                routes=decoded['routes']
                if pool['case'] not in task_cache:
                    task_cache[pool['case']]=ProfitTask(pool['case'],fold=0,role='train',**CONDITION)
                endpoint=audit_endpoint(task_cache[pool['case']],routes,ledger,directory)
                score=endpoint['strict_score'];amounts=decoded['archived_amounts']
                errors={k:score[k]-amounts[k] for k in amounts}
                if max(abs(v) for v in errors.values())>1e-7:raise ValueError('new audit differs from selected archived route amounts')
                B30=pool['B30']['state']['score'];B60=pool['B60']['score']
                delta=score['net_benefit_U']-B30['net_benefit_U']
                membership=None
                if delta>1e-7:
                    from fixed_skeleton_gap_model import structural_membership
                    original=old_by_pool[ident]
                    try:
                        structural_membership(original['before_routes'],original['removed'],routes,100)
                        membership=dict(in_p07_skeleton_domain=True,reason=None)
                    except ValueError as exc:membership=dict(in_p07_skeleton_domain=False,reason=str(exc))
                if delta < -1e-7:raise ValueError('actual audited endpoint is worse than B30')
                ledger.phase.check()
                record=dict(id=ident,case=pool['case'],archive_seed=pool['seed'],status='PASS',
                    B30=B30,B60=B60,R30=score,R30_minus_B30_U=delta,
                    R30_minus_B60_U=score['net_benefit_U']-B60['net_benefit_U'],
                    B60_minus_B30_U=B60['net_benefit_U']-B30['net_benefit_U'],
                    archived_amount_errors=errors,columns=len(pool['columns']),selected_columns=decoded['selected_columns'],
                    selected_sources=decoded['selected_sources'],p07_membership=membership,
                    runtime_adoption_verified=True,returned_consistency=consistency,independent_audit_status=endpoint['status'],
                    maximum_route_field_error=endpoint['maximum_route_field_error'],
                    model_submission_s=model_seconds,native_call_s=call_seconds,solve_and_raw_return_s=solve_seconds,
                    qualification_audit_export_s=time.perf_counter()-ledger.phase.start,valid_upper_U=None,
                    counts_cumulative=dict(ledger.count))
                save(directory/'pool_result.json',record);complete.append(record)
                save(OUT/'native_counts.json',native_counts)
                ledger.begin('between_pools',80);progress(OUT,ledger,ident,pool_completed=True)
                del high,solution,vector,info
    except BaseException as exc:
        failure=dict(type=type(exc).__name__,message=str(exc),traceback=traceback.format_exc(),
            phase=ledger.phase.name,id=attempted[-1] if attempted else None)
        save(OUT/'failure.json',failure);print(traceback.format_exc(),flush=True)
    summary=aggregate(complete,ids)
    if failure:summary.update(status='NOT_COMPLETE',decision='NOT_COMPLETE',primary_mean_R30_minus_B60_U=None)
    summary.update(pools_completed=len(complete),pools_expected=8,complete_contexts=complete,
        attempted=attempted,not_started=[i for i in ids if i not in attempted],
        counts=dict(ledger.count),native_counts=native_counts,failure=failure,
        numeric_wall_s=time.perf_counter()-start,total_solve_and_raw_return_s=solve_sum,
        independent_timing=dict(ledger.timing),weight_loads=0,forwards=0,training_updates=0,
        online_searches=0,baseline_audit_calls=0,valid_upper_U=None,validation_added=0,
        budget=[16,5,4,4],monitor='PAUSED',formal_test=False,P2_started=False)
    save(OUT/'summary.json',summary)
    return 0 if summary['status']=='COMPLETE' else 1


if __name__=='__main__':
    parser=argparse.ArgumentParser();parser.add_argument('--cpu',type=int,required=True)
    args=parser.parse_args()
    try:
        import psutil
        if psutil.Process().cpu_affinity()!=[args.cpu]:raise RuntimeError('worker affinity differs')
        raise SystemExit(run_numeric())
    except Exception as exc:
        save(OUT/'entry_failure.json',dict(type=type(exc).__name__,message=str(exc),traceback=traceback.format_exc()))
        traceback.print_exc();raise SystemExit(1)
