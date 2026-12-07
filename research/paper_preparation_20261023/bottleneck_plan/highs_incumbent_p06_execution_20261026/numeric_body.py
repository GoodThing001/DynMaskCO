def archived_decoder(directory):
    """Restore the original decode mapping; do not construct a new model."""
    import numpy as np
    from types import SimpleNamespace
    from fixed_skeleton_gap_model import LocalModel
    meta=read(directory/'model_metadata.json')
    with np.load(directory/'model_arrays.npz',allow_pickle=False) as saved:
        integer=saved['integrality']
    maps={tag:{} for tag in ('enabled','assigned','arc','rank','start','age','departure','return')}
    for column,name in enumerate(meta['variables']):
        tag,*indices=name
        key=indices[0] if len(indices)==1 else tuple(indices)
        maps[tag][key]=column
    return LocalModel(SimpleNamespace(integer=integer),meta['fixed_skeletons'],meta['slot_members'],
        maps['enabled'],maps['assigned'],maps['rank'],maps['arc'],maps['start'],maps['age'],
        maps['departure'],maps['return'],meta['nominal'],meta['numeric_envelope'])


def run_numeric():
    import numpy as np
    from scipy.optimize._highspy import _core as core
    from experiment_scope import Scope, restricted_scope
    from profit_core import ProfitTask
    from incumbent_adapter import prepare_start, inspect_adoption_log
    request=read(P0/'numerical_request_DRAFT.json')
    manifest=read(Path('/home/hzeng/project/MASKCO-Main/C-VRP_Cold-chainVehicleRoutingProblem/research/fixed_skeleton_gap_20261026/p06_5090')/'inputs/archived_contexts8_DRAFT.json')
    evidence=read(P0.parent/'start_evidence.json')
    contexts=manifest['contexts']
    if [r['id'] for r in contexts]!=request['context_ids_in_order'] or len(contexts)!=8:
        raise ValueError('Locked eight-context mapping differs')
    archive=Path('/home/hzeng/project/MASKCO-Main/C-VRP_Cold-chainVehicleRoutingProblem/research/fixed_skeleton_gap_20261026/p05_5090/outputs/contexts')
    ledger=Ledger(OUT); cache={}; complete=[]; attempted=[]; start=time.perf_counter()
    native_counts=dict(passModel=0,setSolution=0,getSolution=0,run=0,solve=0,presolve=0,clear=0)
    scope=Scope('fixed_skeleton_gap_p06_5090',frozenset((0,'train',c) for c in request['scope']['cases']),frozenset())
    failure=None
    try:
        with restricted_scope(scope):
            for index,context in enumerate(contexts):
                ident=context['id']; directory=OUT/'contexts'/ident
                directory.mkdir(parents=True,exist_ok=False)
                old=archive/ident; attempted.append(ident)
                ledger.begin('build',30); progress(ledger,ident,index=index)
                build_start=time.perf_counter()
                if context['case'] not in cache:
                    cache[context['case']]=ProfitTask(context['case'],fold=0,role='train',profile='main_Product1',minimum_quality=.8,value_multiplier=1)
                task=cache[context['case']]
                audit_start=time.perf_counter()
                baseline,_=audit_state(task,context,context['before_routes'],ledger,directory,'baseline')
                baseline_audit_s=time.perf_counter()-audit_start
                if abs(baseline['strict_score']['net_benefit_U']-context['baseline_complete_U'])>1e-7:
                    raise ValueError('Same-source audited B differs from archive')
                loaded=time.perf_counter()
                decoder=archived_decoder(old)
                mapping_load_s=time.perf_counter()-loaded
                prepared=time.perf_counter()
                high,submission=prepare_start(old,evidence['normalization'][ident],evidence['submission'][ident],
                                             native_log_file=directory/'native_highs.log')
                prepare_s=time.perf_counter()-prepared
                for key,value in submission['counts'].items():native_counts[key]+=value
                save(directory/'start_submission.json',submission)
                save(OUT/'native_counts.json',native_counts)
                if abs(submission['archived_B_U']-baseline['strict_score']['net_benefit_U'])>1e-7:
                    raise ValueError('Submitted B objective and audited B differ')
                save(directory/'archive_source.json',dict(root=str(old),files=['matrix.npz','model_arrays.npz','baseline_embedding.npz','baseline_embedding.json','model_metadata.json'],mathematical_model_rebuilt=False))
                ledger.phase.check()
                build_seconds=time.perf_counter()-build_start
                ledger.take('solver_calls'); ledger.begin('solve',120)
                save(directory/'solver_options.json',dict(options=submission['options'],phase_limit_s=120,
                    native_limit_s=119,threads=1,submitted_same_object=True,model_reloaded_after_submission=False))
                progress(ledger,ident,index=index)
                print('BEGIN_HIGHS '+ident,flush=True)
                call_start=time.perf_counter(); native_counts['run']+=1
                save(OUT/'native_counts.json',native_counts)
                run_status=high.run()
                call_seconds=time.perf_counter()-call_start
                print('END_HIGHS '+ident,flush=True)
                model_status=high.getModelStatus(); info=high.getInfo()
                actual_solution=high.getSolution();native_counts['getSolution']+=1
                save(OUT/'native_counts.json',native_counts)
                endpoint_vector=np.asarray(actual_solution.col_value,dtype=float) if actual_solution.value_valid else None
                if endpoint_vector is not None:
                    np.savez_compressed(directory/'returned_endpoint.npz',x=endpoint_vector)
                raw=dict(status=str(model_status),run_status=str(run_status),info_valid=bool(info.valid),
                    value_valid=bool(actual_solution.value_valid),solver_call_wall_s=call_seconds,
                    fun=clean(info.objective_function_value) if info.valid else None,
                    mip_node_count=clean(info.mip_node_count) if info.valid else None,
                    mip_dual_bound=clean(info.mip_dual_bound) if info.valid else None,
                    mip_gap=clean(info.mip_gap) if info.valid else None,
                    valid_upper_U=None,bound_kind='SOLVER_REPORTED_UNCERTIFIED')
                save(directory/'solver_result.json',raw)
                adoption_start=time.perf_counter()
                adoption=inspect_adoption_log((directory/'native_highs.log').read_text(),submission['B_minimization_objective'])
                matches=adoption['native_start_messages']
                adoption.update(run_status=str(run_status),model_status=str(model_status),info_valid=bool(info.valid),
                    run_calls_this_context=1,same_object_run=True,model_reloaded_after_submission=False,
                    expected_B_minimization_objective=submission['B_minimization_objective'])
                accepted=(run_status in (core.HighsStatus.kOk,core.HighsStatus.kWarning) and
                    model_status in (core.HighsModelStatus.kOptimal,core.HighsModelStatus.kTimeLimit) and
                    info.valid and len(matches)==1 and matches[0]['objective_matches_1e_7'])
                adoption['initial_incumbent_verified']=bool(accepted)
                adoption['runtime_adoption_verified']=bool(accepted)
                save(directory/'runtime_adoption.json',adoption)
                if not accepted:raise RuntimeError('Native MIP adoption/target was not verified; no endpoint audit or further context')
                adoption_check_s=time.perf_counter()-adoption_start
                ledger.phase.check();solve_seconds=time.perf_counter()-ledger.phase.start
                ledger.begin('endpoint_audit',30);progress(ledger,ident,index=index,initial_incumbent_verified=True)
                endpoint=None; delta=None; witness=False
                if endpoint_vector is not None:
                    routes=decoder.decode(endpoint_vector)
                    save(directory/'returned_routes.json',routes)
                    endpoint,_=audit_state(task,context,routes,ledger,directory,'endpoint')
                    delta=endpoint['strict_score']['net_benefit_U']-baseline['strict_score']['net_benefit_U']
                    witness=delta>1.
                elif model_status==core.HighsModelStatus.kOptimal:
                    raise RuntimeError('Optimal native status without an actual returned endpoint')
                ledger.phase.check()
                meta=read(old/'model_metadata.json')
                record=dict(id=ident,case=context['case'],archive_seed=context['seed'],
                    status='WITNESS' if witness else 'UNKNOWN',solver_status=str(model_status),
                    baseline=baseline['strict_score'],endpoint=None if endpoint is None else endpoint['strict_score'],
                    delta_U=delta,exists_improvement=None if delta is None else delta>1e-7,
                    exists_practical_gap=witness,valid_upper_U=None,excludes_practical_gap=None,
                    initial_incumbent_verified=True,runtime_adoption_verified=True,
                    build_seconds=build_seconds,baseline_audit_seconds=baseline_audit_s,
                    archive_mapping_load_seconds=mapping_load_s,complete_start_preparation_seconds=prepare_s,
                    adoption_check_seconds=adoption_check_s,
                    solve_phase_seconds=solve_seconds,solver_call_seconds=call_seconds,
                    endpoint_phase_seconds=time.perf_counter()-ledger.phase.start,
                    rows=meta['rows'],columns=meta['columns'],nnz=meta['nnz'],
                    counts_cumulative=dict(ledger.count))
                save(directory/'context_result.json',record);complete.append(record)
                ledger.begin('between_contexts',360);progress(ledger,ident,context_completed=True)
                del high,actual_solution,endpoint_vector,decoder,info
    except BaseException as exc:
        failure=dict(type=type(exc).__name__,message=str(exc),traceback=traceback.format_exc(),
                     phase=ledger.phase.name,context_id=attempted[-1] if attempted else None)
        save(OUT/'failure.json',failure);print(traceback.format_exc(),flush=True)
    cases={c:dict(contexts_completed=sum(r['case']==c for r in complete),
                   witnesses=sum(r['case']==c and r['exists_practical_gap'] for r in complete))
           for c in request['scope']['cases']}
    full=len(complete)==8 and failure is None
    supported=full and sum(r['witnesses']>0 for r in cases.values())>=3
    summary=dict(status='COMPLETE' if full else 'NOT_COMPLETE',
        hypothesis='SUPPORTED_EXISTENCE_ON_LOCKED_CONTEXTS' if supported else ('UNKNOWN' if full else 'NOT_COMPLETE'),
        contexts_completed=len(complete),contexts_expected=8,attempted=attempted,
        not_started=[r['id'] for r in contexts if r['id'] not in attempted],
        complete_contexts=complete,cases=cases,counts=dict(ledger.count),native_counts=native_counts,
        timing_components=dict(ledger.timing),numeric_worker_wall_s=time.perf_counter()-start,
        failure=failure,valid_upper_U=None,validation_added=0,ledger_unchanged=[16,5,4,4],
        weight_loads=0,forwards=0,training_updates=0,online_MASKCO_searches=0,
        local_solver_calls=ledger.count['solver_calls'],monitor='PAUSED',formal_test=False)
    save(OUT/'summary.json',summary)
    return 0 if full else 1


def main():
    parser=argparse.ArgumentParser();parser.add_argument('mode',choices=('numeric',));parser.add_argument('--cpu',type=int,required=True)
    args=parser.parse_args()
    import psutil
    process=psutil.Process();process.cpu_affinity([args.cpu])
    if process.cpu_affinity()!=[args.cpu]:raise RuntimeError('Worker CPU affinity mismatch')
    return run_numeric()


if __name__=='__main__':
    try:raise SystemExit(main())
    except Exception as exc:
        save(OUT/'entry_failure.json',dict(type=type(exc).__name__,message=str(exc),traceback=traceback.format_exc()))
        traceback.print_exc();raise SystemExit(1)
