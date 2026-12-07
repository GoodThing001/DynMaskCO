"""Prepare eight prescribed pools from existing JSON evidence only."""
import csv
import datetime
import json
import math
import os
from pathlib import Path
import time
import traceback
from route_pool import (CONDITION,add_cost_evidence,archived_amounts,attach_costs,
                        encode_routes,lp_data,select_trace)

HERE=Path(__file__).resolve().parent
ROOT=HERE.parents[3]
BASE=ROOT/'C-VRP_Cold-chainVehicleRoutingProblem/results/static_delivery/economic_destroy_region_20261025/b02'
IDS=[f'{case}_{seed}_wall60_U' for case in ('r101','r201','rc101','rc201') for seed in (1006,1007)]
EXPECTED_COLUMNS=[203,198,249,246,201,195,186,219]
EXPECTED_STATES=[44,47,63,54,51,49,43,56]


def read(path):return json.loads(Path(path).read_text(encoding='utf-8'))
def save(path,value):
    with Path(path).open('x',encoding='utf-8') as stream:
        json.dump(value,stream,ensure_ascii=False,indent=2,allow_nan=False)
def relative(path):return Path(path).relative_to(ROOT).as_posix()


def main():
    for key in ('OMP_NUM_THREADS','OPENBLAS_NUM_THREADS','MKL_NUM_THREADS','NUMEXPR_NUM_THREADS'):os.environ[key]='1'
    os.environ['CUDA_VISIBLE_DEVICES']='';os.environ['JAX_PLATFORMS']='cpu'
    import psutil
    process=psutil.Process();process.cpu_affinity([process.cpu_affinity()[0]])
    if (HERE/'archive_preparation.json').exists() or (HERE/'archive_attempt.json').exists():
        raise FileExistsError('Archive preparation already attempted; no overwrite')
    save(HERE/'archive_attempt.json',dict(started_utc=datetime.datetime.now(datetime.timezone.utc).isoformat(),
        phase='P0_ARCHIVE_PREPARATION_ONLY',input_ids=IDS,solver_calls=0,route_evaluations=0,remote_actions=0))
    started=time.perf_counter()
    tests=read(HERE/'tests.json')
    if tests['status']!='PASS' or tests['tests']!=9:raise ValueError('Required interface checks not passed')
    proof=read(BASE/'outputs/independent_verification.json')
    if proof['status']!='PASS_REQUIRED_STATES':raise ValueError('Archived independent audit not qualified')
    if read(BASE/'outputs/RESULTS.json')['decision']!='STOP_ECONOMIC_DESTROY_RULE':
        raise ValueError('Original b02 STOP identity differs')
    # This is a read-only provenance check, not execution of that worker.
    snapshot=BASE/'source_snapshot/economic_destroy_worker.py'
    if "tasks = {case: ProfitTask(case, fold=0, role='train') for case in CASES}" not in snapshot.read_text(encoding='utf-8'):
        raise ValueError('Batch-wide archive amount condition provenance differs')
    method=read(ROOT/'research/paper_preparation_20261023/main_model_locked_handoff_20261024/METHOD_FINAL.json')
    if method['business']['distance_U_per_km']!=1:
        raise ValueError('Archived distance field cannot be treated as distance cost at the fixed coefficient')
    pools=[]
    for ident,expected_columns,expected_states in zip(IDS,EXPECTED_COLUMNS,EXPECTED_STATES):
        case,seed,_,_=ident.split('_')
        source=BASE/'outputs/cells'/f'{ident}.json'
        pool=select_trace(read(source),expected_id=ident,case=case,seed=int(seed))
        if len(pool['columns'])!=expected_columns or len(pool['states'])!=expected_states:
            raise ValueError(f'Inventory differs for {ident}: states={len(pool["states"])}, columns={len(pool["columns"])}; preserve and inspect provenance')
        pool['cell_source']=relative(source)
        pools.append(pool)
    allowed={(p['case'],tuple(c['route'])) for p in pools for c in p['columns']}
    index={};lines=0
    amounts=BASE/'outputs/independent_routes.jsonl'
    with amounts.open(encoding='utf-8') as stream:
        for lines,line in enumerate(stream,1):
            add_cost_evidence(index,json.loads(line),line_number=lines,allowed_keys=allowed,
                              source_states=proof['state_sources'])
    missing=allowed-index.keys()
    if missing:raise ValueError('Missing archived amount keys: '+str(sorted(missing)))
    (HERE/'pools').mkdir();(HERE/'models').mkdir()
    inventory=[];route_rows=[];baseline_refs=[];controls=[];max_error=0.
    for order,pool in enumerate(pools,1):
        attach_costs(pool,index,source_file=relative(amounts))
        errors=[]
        for source in pool['states']:
            state=source['state']
            totals=archived_amounts(pool,state['routes'])
            fields=dict(net_benefit_U='net_benefit_U',equivalent_loss_cost_U='equivalent_loss_cost_U',
                        quality_loss_value_U='quality_loss_value_U',distance_cost_U='distance_km',
                        refrigeration_cost_U='refrigeration_cost_U')
            for actual,old in fields.items():
                error=abs(totals[actual]-state['score'][old]);errors.append(error)
                if error>1e-7:raise ValueError('Stored route amount sum differs from archived state: '+pool['id'])
            if totals['used_vehicles']!=state['score']['used_vehicles']:
                raise ValueError('Archived vehicle count differs')
        maximum=max(errors,default=0.);max_error=max(max_error,maximum)
        model=lp_data(pool)
        B30=pool['B30']['state'];B60=pool['B60']
        B30_cost=math.fsum(c*x for c,x in zip(model['col_cost'],model['B30']))
        bcols=[c for c,x in zip(pool['columns'],model['B30']) if x==1.]
        if len(bcols)!=len(B30['routes']):raise ValueError('Complete B30 encoding differs')
        pool['archive_consistency']=dict(amount_lookup_missing=0,amount_conflicts=0,
            maximum_stored_state_sum_error_U=maximum,physical_route_evaluations=0,
            B30_model_loss_U=B30_cost,B30_constant_minus_loss_U=pool['nominal_U']-B30_cost)
        save(HERE/'pools'/f'{pool["id"]}.json',pool)
        save(HERE/'models'/f'{pool["id"]}.json',model)
        baseline_refs.append(dict(id=pool['id'],case=pool['case'],seed=pool['seed'],
            B30_reference=pool['cell_source']+f"#/history/{pool['B30']['history_index']}",
            B30=B30,B60_reference=pool['cell_source']+'#/anytime/60/incumbent',B60=B60,
            B30_audit='INHERITED_HISTORY_AND_PASS_REQUIRED_STATES',B60_audit='INHERITED_VALID_ANYTIME_AND_PASS_REQUIRED_STATES'))
        controls.append(dict(id=pool['id'],B30_only_routes=B30['routes'],B30_only_vector=[1]*len(B30['routes']),
            model_columns=len(B30['routes']),customers=pool['n_customers'],unique_cover_reason='each customer belongs to exactly one nonempty B30 route',
            selected_full_pool_columns=[c['column'] for c in bcols],
            archived_U=B30['score']['net_benefit_U'],additional_solver_calls=0))
        inventory.append(dict(order=order,id=pool['id'],case=pool['case'],seed=pool['seed'],role='fold0/train',
            eligible_states=len(pool['states']),columns=len(pool['columns']),expected_columns=EXPECTED_COLUMNS[order-1],
            non_B30_columns=len(pool['columns'])-len(bcols),rows=model['num_row'],nonzeros=len(model['value']),
            B30_history_index=pool['B30']['history_index'],B30_elapsed_s=B30['elapsed_s'],
            B30_U=B30['score']['net_benefit_U'],B60_U=B60['score']['net_benefit_U'],
            B60_minus_B30_U=B60['score']['net_benefit_U']-B30['score']['net_benefit_U'],
            nominal_U=pool['nominal_U'],maximum_stored_state_sum_error_U=maximum))
        for c in pool['columns']:
            record=c['archived_route']
            route_rows.append(dict(pool_id=pool['id'],column=c['column'],route=json.dumps(c['route']),
                first_history_index=c['first_seen']['history_index'],first_elapsed_s=c['first_seen']['elapsed_s'],
                first_route_index=c['first_seen']['route_index'],first_iteration=c['first_seen']['iteration'],
                appearances=len(c['occurrences']),in_B30=bool(model['B30'][c['column']]),
                net_benefit_U=record['net_benefit'],quality_loss_value_U=record['quality_loss_value'],
                distance_cost_U=record['distance'],refrigeration_cost_U=record['refrigeration_cost'],loss_cost_U=c['loss_cost_U'],
                cost_file=c['cost_source']['file'],cost_line=c['cost_source']['line'],
                cost_state=record['tag']['state'],matching_amount_records=c['cost_source']['matching_records']))
    for name,rows in [('inventory8.csv',inventory),('route_columns.csv',route_rows)]:
        with (HERE/name).open('x',encoding='utf-8-sig',newline='') as stream:
            writer=csv.DictWriter(stream,fieldnames=list(rows[0]));writer.writeheader();writer.writerows(rows)
    save(HERE/'baselines_B30_B60.json',baseline_refs)
    save(HERE/'B30_structural_controls.json',controls)
    save(HERE/'archive_preparation.json',dict(status='ARCHIVE_INPUTS_PREPARED',pools=8,total_columns=len(route_rows),
        total_eligible_states=sum(r['eligible_states'] for r in inventory),inventory=inventory,
        monetary_records_scanned=lines,distinct_allowed_case_route_keys=len(allowed),
        amount_records_matching=sum(r['matching_records'] for r in index.values()),missing=0,conflicts=0,
        maximum_archive_amount_sum_error_U=max_error,
        condition_provenance=dict(condition=CONDITION,per_cell='task.condition',
            monetary_file='independent_routes.jsonl; rows do not carry condition fields',
            batch_audit_constructor=relative(snapshot)+':151',
            audit_state_case_and_sources='independent_verification.json:state_sources[tag.state]',
            route_membership_source='prescribed own U/wall60 history only',
            monetary_provenance_may_name_other_batch_arms=True,monetary_evidence_cannot_add_routes=True),
        old_independent_audit=dict(status=proof['status'],required_states=proof['required_states'],
            route_recomputations=proof['independent_route_recomputations'],checks_rerun=0),
        actual_calls=dict(real_instance_reads=0,weight_loads=0,forwards=0,training_updates=0,
            route_evaluations=0,native_model_loads=0,solver_calls=0,searches=0,performance_tests=0,remote_actions=0),
        cpu_affinity=process.cpu_affinity(),threads=1,GPU=False,elapsed_s=time.perf_counter()-started,
        registered=False,budget_enabled=False,P1_started=False,P2_started=False))
    print(json.dumps(dict(status='ARCHIVE_INPUTS_PREPARED',pools=8,columns=len(route_rows),
        states=sum(r['eligible_states'] for r in inventory),maximum_archive_sum_error=max_error,
        inventory=[(r['id'],r['columns']) for r in inventory],solver_calls=0,route_evaluations=0)))


if __name__=='__main__':
    try:main()
    except BaseException as exc:
        save(HERE/'preparation_failure.json',dict(status='NOT_COMPLETE',error=type(exc).__name__,message=str(exc),traceback=traceback.format_exc(),automatic_retries=0))
        raise
