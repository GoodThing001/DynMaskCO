"""Single authorized local fixed-skeleton existence diagnostic."""
import os
for _key in ('OMP_NUM_THREADS','OPENBLAS_NUM_THREADS','MKL_NUM_THREADS','NUMEXPR_NUM_THREADS','VECLIB_MAXIMUM_THREADS'):
    os.environ[_key] = '1'
os.environ['CUDA_VISIBLE_DEVICES'] = ''
os.environ['JAX_PLATFORMS'] = 'cpu'

import argparse
from collections import Counter, defaultdict
from contextlib import contextmanager
from dataclasses import asdict
import datetime
import io
import json
import math
from pathlib import Path
import sys
import time
import traceback
from unittest.mock import patch

sys.path[:0] = [str(Path(__file__).resolve().parent), '/home/hzeng/project/MASKCO-Main/C-VRP_Cold-chainVehicleRoutingProblem/research/economic_destroy_region_20261025/b02/workspace/C-VRP_Cold-chainVehicleRoutingProblem/scripts', '/home/hzeng/project/MASKCO-Main/C-VRP_Cold-chainVehicleRoutingProblem/research/economic_destroy_region_20261025/b02/workspace/C-VRP_Cold-chainVehicleRoutingProblem/scripts/static_profit']
from isolated_core import core
from project_paths import EXTENSION_ROOT, WORKSPACE_ROOT

P0 = Path('/home/hzeng/project/MASKCO-Main/C-VRP_Cold-chainVehicleRoutingProblem/research/fixed_skeleton_gap_20261026/p07_5090')/'inputs/P0'
OUT = Path('/home/hzeng/project/MASKCO-Main/C-VRP_Cold-chainVehicleRoutingProblem/research/fixed_skeleton_gap_20261026/p07_5090')/'outputs'


def save(path, data):
    path=Path(path); temporary=path.with_name(path.name+'.tmp')
    with temporary.open('w',encoding='utf-8') as stream:
        json.dump(data,stream,ensure_ascii=False,indent=2,allow_nan=False)
        stream.flush()
    os.replace(temporary,path)


def read(path):
    return json.loads(Path(path).read_text(encoding='utf-8-sig'))


class Phase:
    def __init__(self, now=time.perf_counter):
        self.now=now; self.name='startup'; self.start=now(); self.cap=360

    def begin(self,name,cap):
        self.name,self.start,self.cap=name,self.now(),cap

    def check(self):
        if self.now()-self.start >= self.cap:
            raise TimeoutError(self.name+' phase deadline')


class Ledger:
    def __init__(self, output=None, now=time.perf_counter):
        self.output=output; self.count=Counter(strict=0,independent=0,solver_calls=0,states_started=0,states_complete=0)
        self.now=now; self.phase=Phase(now); self.timing=defaultdict(float)
        self.completed_phases=defaultdict(float)

    def begin(self,name,cap):
        self.completed_phases[self.phase.name]+=self.now()-self.phase.start
        self.phase.begin(name,cap)

    def persist(self):
        if self.output: save(self.output/'counts.json',dict(self.count))

    def take(self,pool,amount=1):
        self.phase.check()
        cap={'strict':1600,'independent':1600,'solver_calls':8,'states_started':16,'states_complete':16}[pool]
        if self.count[pool]+amount>cap: raise RuntimeError('quota '+pool)
        self.count[pool]+=amount; self.persist()


class AuditMeter:
    def __init__(self, ledger):
        self.ledger=ledger; self.count=Counter()

    def request(self,name):
        if name!='route_requests': raise ValueError('unexpected independent request')
        self.ledger.take('independent')

    @contextmanager
    def timing(self,name):
        start=time.perf_counter()
        try: yield
        finally:self.ledger.timing[name]+=time.perf_counter()-start


def progress(ledger, context_id=None, **fields):
    record=dict(timestamp_utc=datetime.datetime.now(datetime.timezone.utc).isoformat(),
        monotonic=time.perf_counter(),phase=ledger.phase.name,phase_started=ledger.phase.start,
        phase_cap_s=ledger.phase.cap,context_id=context_id,counts=dict(ledger.count),**fields)
    record['completed_phase_seconds']=dict(ledger.completed_phases)
    save(OUT/'current_stage.json',record)
    with (OUT/'progress.jsonl').open('a',encoding='utf-8') as stream:
        stream.write(json.dumps(record,ensure_ascii=False,allow_nan=False)+'\n');stream.flush()
    print(json.dumps(record,ensure_ascii=False,allow_nan=False),flush=True)


def audit_state(task, context, routes, ledger, directory, label):
    from fixed_skeleton_gap_model import structural_membership
    from economic_shortlist_phaseA import independent_route
    structural_membership(context['before_routes'],context['removed'],routes,100)
    ledger.take('states_started')
    original=task.model.route
    def counted(route,*args,**kwargs):
        ledger.take('strict')
        return original(route,*args,**kwargs)
    with patch.object(task.model,'route',counted):
        results=task.model.solution(routes,enforce_quality=True)
    record=dict(routes=[list(r) for r in routes],route_results=[asdict(r) for r in results],
        strict_score=dict(net_benefit_U=math.fsum(r.net_benefit for r in results),
            quality_loss_value_U=math.fsum(r.quality_loss_value for r in results),
            distance_cost_U=task.c['money']['distance_U_per_km']*math.fsum(r.distance for r in results),
            distance_km=math.fsum(r.distance for r in results),
            refrigeration_cost_U=math.fsum(r.refrigeration_cost for r in results),
            used_vehicles=len(routes),minimum_quality=min(r.min_quality for r in results)),
        status='STRICT_SCORED_INDEPENDENT_PENDING')
    save(directory/(label+'.json'),record)
    meter=AuditMeter(ledger); values=[]; maximum=0.
    with (directory/(label+'_independent_routes.jsonl')).open('x',encoding='utf-8') as stream:
        for route,result in zip(routes,results):
            actual,error=independent_route(task,tuple(route),result,meter,stream,label)
            values.append(actual); maximum=max(maximum,error)
    independent=math.fsum(r['net_benefit'] for r in values)
    difference=abs(independent-record['strict_score']['net_benefit_U'])
    if difference>1e-7:raise ValueError('independent complete amount mismatch')
    record.update(status='PASS_STRICT_AND_INDEPENDENT',independent_net_benefit_U=independent,
                  maximum_route_field_error=maximum,complete_amount_error=difference)
    save(directory/(label+'.json'),record); ledger.take('states_complete')
    return record,results


def clean(value):
    import numpy as np
    if isinstance(value,np.ndarray):return [clean(v) for v in value.tolist()]
    if isinstance(value,dict):return {k:clean(v) for k,v in value.items()}
    if isinstance(value,(list,tuple)):return [clean(v) for v in value]
    if isinstance(value,(np.integer,)):return int(value)
    if isinstance(value,(float,np.floating)):return float(value) if math.isfinite(value) else None
    if isinstance(value,np.bool_):return bool(value)
    return value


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
    from isolated_core import core
    from returned_endpoint_gate import require_consistent_return
    from experiment_scope import Scope, restricted_scope
    from profit_core import ProfitTask
    from incumbent_adapter import prepare_start, inspect_adoption_log
    request=read(P0/'numerical_request_DRAFT.json')
    manifest=read(Path('/home/hzeng/project/MASKCO-Main/C-VRP_Cold-chainVehicleRoutingProblem/research/fixed_skeleton_gap_20261026/p07_5090')/'inputs/archived_contexts8_DRAFT.json')
    evidence=read(P0.parent/'start_evidence.json')
    contexts=manifest['contexts']
    if [r['id'] for r in contexts]!=request['context_ids_in_order'] or len(contexts)!=8:
        raise ValueError('Locked eight-context mapping differs')
    archive=Path('/home/hzeng/project/MASKCO-Main/C-VRP_Cold-chainVehicleRoutingProblem/research/fixed_skeleton_gap_20261026/p05_5090/outputs/contexts')
    ledger=Ledger(OUT); cache={}; complete=[]; attempted=[]; start=time.perf_counter()
    native_counts=dict(passModel=0,setSolution=0,getSolution=0,run=0,solve=0,presolve=0,clear=0)
    scope=Scope('fixed_skeleton_gap_p07_5090',frozenset((0,'train',c) for c in request['scope']['cases']),frozenset())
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
                with np.load(old/'model_arrays.npz',allow_pickle=False) as saved:
                    objective_cost=saved['c'].copy()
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
                return_check_start=time.perf_counter()
                consistency=require_consistent_return(directory,objective_cost,endpoint_vector,
                    raw['fun'],bool(info.valid),bool(accepted),submission['B_minimization_objective'],
                    (directory/'native_highs.log').read_text(encoding='utf-8'))
                return_consistency_s=time.perf_counter()-return_check_start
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
                    return_consistency_seconds=return_consistency_s,returned_consistency=consistency,
                    solve_phase_seconds=solve_seconds,solver_call_seconds=call_seconds,
                    endpoint_phase_seconds=time.perf_counter()-ledger.phase.start,
                    rows=meta['rows'],columns=meta['columns'],nnz=meta['nnz'],
                    counts_cumulative=dict(ledger.count))
                save(directory/'context_result.json',record);complete.append(record)
                ledger.begin('between_contexts',360);progress(ledger,ident,context_completed=True)
                del high,actual_solution,endpoint_vector,decoder,info,objective_cost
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
