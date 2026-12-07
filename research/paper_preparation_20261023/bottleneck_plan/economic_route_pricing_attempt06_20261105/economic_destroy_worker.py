"""One fixed economic-burden destroy panel using the original B search and repair."""
import argparse
from contextlib import ExitStack
import datetime
import importlib.metadata
import json
import math
import os
from pathlib import Path
import sys
import time
import traceback
from unittest.mock import patch
import numpy as np
sys.path.insert(0,str(Path(__file__).resolve().parents[1]))
from economic_destroy_selection import CASES,ARMS,Quota,RemovalRNG,numpy_removal_interface
from action_calibration_mechanism_v2 import instrument,Provider
from action_calibration_search import Meter,EPS,audited_offer,required_states,index_class
from action_calibration_quota_v2 import core_record,close_clock,disqualify
from economic_shortlist_phaseB import resource_probe,resource_admitted,Telemetry,protection,save,bind_cpu,tree_affinity

def read(path):return json.loads(Path(path).read_text(encoding='utf-8-sig'))

def solve(cell, predictor, quota, out):
    import profit_core as core
    import profit_search as search
    import timed_search as timed
    meter = Meter()
    load_start = time.perf_counter()
    task = core.ProfitTask(cell['case'], fold=0, role='train')
    task_loading_s = time.perf_counter() - load_start
    provider = Provider(cell['arm'], predictor, quota, meter)
    original_clock, original_repair = timed.SearchClock, timed.repair
    holder = {}
    quota.begin_cell(cell['id'])
    filename = out / 'candidates' / (cell['id'] + '.jsonl')
    with filename.open('x', encoding='utf-8') as stream, (out/'selections'/(cell['id']+'.jsonl')).open('x', encoding='utf-8') as selection_stream, ExitStack() as stack:
        def selection_emit(row):
            with meter.timing('online_output_s'):
                selection_stream.write(json.dumps(row,allow_nan=False)+'\n');selection_stream.flush()
        def emit(row):
            with meter.timing('online_output_s'):
                stream.write(json.dumps(dict(id=cell['id'], case=cell['case'], regime=cell['regime'],
                    **row), allow_nan=False) + '\n')
                stream.flush()
        cached = instrument(task, quota, meter, stack)
        original_initial = task.initial
        def initial():
            quota.require_core()
            return original_initial()
        stack.enter_context(patch.object(task, 'initial', initial))
        def persist(stage, record):
            with meter.timing('online_output_s'):
                save(out / 'diagnostics' / (cell['id'] + '_' + stage + '.json'), record)
        class Clock(original_clock):
            def __init__(self, *args, **kwargs):
                super().__init__(*args, **kwargs)
                holder['clock'] = self

            def offer(self, routes, iteration):
                accepted=audited_offer(self, routes, iteration, emit)
                if accepted:holder['current_routes']=tuple(tuple(r) for r in routes)
                return accepted

            def finish(self, method, iterations, **extra):
                if cell['regime'] == 'fixed32' and meter.count['complete_reconstructions_in_budget'] != 32:
                    quota.record_failure(self.failure or 'fixed32 did not complete 32 reconstructions within core budget')
                if not self.events:
                    quota.record_failure(self.failure or 'no independently audited incumbent within core budget')
                return close_clock(self, cell, meter, quota, extra, persist,
                    lambda: super(Clock, self).finish(method, iterations, **extra))

        def repair(*args, **kwargs):
            quota.require_core()
            with meter.timing('repair_inclusive_s'):
                routes = original_repair(*args, **kwargs)
            meter.count['complete_reconstructions_returned'] += 1
            emit(dict(kind='candidate', reconstruction=meter.count['complete_reconstructions_returned'],
                routes=[list(r) for r in routes], score=task.last_evaluation,
                completed_before_output_s=holder['clock'].elapsed()))
            if holder['clock'].elapsed() <= cell['seconds']:
                meter.count['complete_reconstructions_in_budget'] += 1
            return routes
        stack.enter_context(patch.object(search, 'InsertionIndex',
            index_class(search.InsertionIndex, 'B', None, meter)))
        stack.enter_context(patch.object(timed, 'SearchClock', Clock))
        stack.enter_context(patch.object(timed, 'repair', repair))
        adapter=RemovalRNG(cell['seed'],cell['arm'],task,holder,quota,meter,selection_emit,cell['regime'])
        stack.enter_context(patch.object(timed,'np',numpy_removal_interface(adapter)))
        try:
            result = timed.guided_search(task, provider, 'maskco_base', seconds=cell['seconds'],
                iterations=cell['iterations'], seed=cell['seed'], remove_count=10, topk=8)
        except BaseException as exc:
            quota.record_failure(type(exc).__name__ + ': ' + str(exc))
            clock = holder.get('clock')
            if clock is not None:
                persist('uncaught_failure', core_record(clock, cell, meter, quota, {}))
            raise
        result.update(cell, counts=dict(meter.count), phase_seconds=dict(meter.seconds),
            completed_reconstructions_in_budget=meter.count['complete_reconstructions_in_budget'],
            cache_info=cached.cache_info()._asdict(), task_loading_s=task_loading_s,
            route_requests_in_cell=quota.cell_requests, quota=quota.snapshot())
        if quota.first_failure or result['failure']:
            disqualify(result, quota.first_failure or result['failure'])
        result['removal_stream']=dict(seed=cell['seed'],policy='original choice' if cell['arm']=='U' else 'shared u prefix; arm-specific CDF and adaptive sources')
        result['selection_records']=adapter.records
        for attempt,selection in zip(result['attempts'],adapter.records):
            if attempt['removed']!=selection['removed']:raise ValueError('removal callback/loop mismatch')
            selection['reconstruction_complete']=attempt['completed_s'] is not None
            selection['accepted']=any(e['iteration']==attempt['iteration'] for e in result['history'])
        del task,provider
    quota.end_cell()
    if cell['regime'] == 'fixed32':
        result['anytime'] = {str(t): dict(status='NOT_REQUESTED', incumbent=None) for t in (1, 10, 60)}
    save(out / 'cells' / (cell['id'] + '.json'), result)
    return result


def postprocess(results, quota, out):
    from profit_core import ProfitTask
    from economic_shortlist_phaseA import independent_route
    def candidates():
        for path in sorted((out / 'candidates').glob('*.jsonl')):
            with path.open(encoding='utf-8') as f:
                for line in f:
                    yield json.loads(line)
    for case in CASES:
        for seed in (1006,1007):
            for regime in ('fixed32','wall60'):
                group={r['arm']:r for r in results if (r['case'],r['seed'],r['regime'])==(case,seed,regime)}
                initial=group['U']['history'][0]['routes']
                if any(r['history'][0]['routes']!=initial for r in group.values()):
                    raise ValueError('paired online initializers differ')
                sr,er=group['SR']['selection_records'],group['ER']['selection_records']
                n=min(len(sr),len(er))
                if [r['u'] for r in sr[:n]]!=[r['u'] for r in er[:n]]:
                    raise ValueError('SR/ER uniform stream prefix differs')
                rng=np.random.default_rng(seed)
                for selection in group['U']['selection_records']:
                    expected=[int(i) for i in rng.choice(np.arange(1,101),size=10,replace=False)]
                    if selection['removed']!=expected:raise ValueError('original U stream differs')
    states = required_states(results, candidates())
    quota.begin_post()
    limits = Meter()
    limits.count['independent_route_recomputations'] = 0
    def request(name):
        if limits.count['independent_route_recomputations'] >= 800000:
            raise RuntimeError('independent replay exceeds 800000 routes')
        quota.route()
    limits.request = request
    tasks = {case: ProfitTask(case, fold=0, role='train') for case in CASES}
    maximum = 0.0
    start = time.perf_counter()
    with (out / 'independent_routes.jsonl').open('x', encoding='utf-8') as log:
        for index, state in enumerate(states):
            task, routes = tasks[state['case']], state['routes']
            if sorted(i for r in routes for i in r) != list(range(1, 101)) or len(routes) > 100:
                raise ValueError('independent coverage/vehicle-count mismatch')
            records = []
            for rid, route in enumerate(routes):
                quota.route()
                score = task.route(tuple(route))
                if not score.feasible:
                    raise ValueError('required complete state infeasible')
                actual, error = independent_route(task, tuple(route), score, limits, log,
                    dict(state=index, case=state['case'], route=rid))
                records.append(actual)
                maximum = max(maximum, error)
            actual = dict(net_benefit_U=math.fsum(r['net_benefit'] for r in records),
                quality_loss_value_U=math.fsum(r['quality_loss_value'] for r in records),
                distance_km=math.fsum(r['distance'] for r in records),
                refrigeration_cost_U=math.fsum(r['refrigeration_cost'] for r in records))
            for key, value in actual.items():
                error = abs(value - state['score'][key])
                maximum = max(maximum, error)
                if error > EPS:
                    raise ValueError('independent state amount differs: ' + key)
            if len(routes) != state['score']['used_vehicles']:
                raise ValueError('independent vehicle count differs')
    proof = dict(status='PASS_REQUIRED_STATES', required_states=len(states),
        independent_route_recomputations=limits.count['independent_route_recomputations'],
        elapsed_s=time.perf_counter() - start, max_absolute_error=maximum,
        includes=['all_initial', 'all_counted_incumbents', 'all_final', 'all_fixed32_complete_candidates'],
        wall_nonaccepted_candidates='saved; not claimed as post-audited',
        state_sources=[dict(case=s['case'], sources=s['sources']) for s in states])
    save(out / 'independent_verification.json', proof)
    return proof


def load_frozen(plan, out):
    import jax
    from flax import nnx
    import profit_core as core
    from profit_neural import ProfitMaskCO, load_tree, parameter_digest
    from experiment_scope import checkpoint_metadata
    cp = plan['checkpoint_reference']
    path = Path(cp['remote_directory'])
    if core.digest(path / 'checkpoint.json') != cp['metadata_sha256']:
        raise ValueError('f0_r0 checkpoint metadata changed')
    record = checkpoint_metadata(path)
    if (record['steps'], record['model']['seed'], record['model']['variant']) != (1440, 2000, 'maskco_base'):
        raise ValueError('f0_r0 final identity mismatch')
    if record['files'] != cp['files'] or record['feature_schema'] != core.SCHEMA:
        raise ValueError('checkpoint schema/file identity mismatch')
    if record['model_sha256'] != core.digest(core.CONFIG) or record['research_lock_sha256'] != core.digest(core.FREEZE):
        raise ValueError('checkpoint scientific identity mismatch')
    if core.digest(path / 'weights.npz') != cp['files']['weights.npz']:
        raise ValueError('f0_r0 weights changed')
    model = ProfitMaskCO(**record['model'])
    state = load_tree(path / 'weights.npz', nnx.state(model, nnx.Param))
    nnx.update(model, state)
    jax.block_until_ready(state)
    digest = parameter_digest(model)
    save(out / 'frozen_identity.json', dict(id='f0_r0', seed=2000, steps=1440,
        files=cp['files'], weight_path=str(path / 'weights.npz'), optimizer_read=False,
        backbone_and_norm_frozen=True, parameter_digest=digest,
        trainable_parameters=0, new_readout=False))
    return model, digest

def progress_recorder(out, begin):
    def progress(phase, **data):
        row = dict(phase=phase, elapsed_s=time.perf_counter()-begin,
            utc=datetime.datetime.now(datetime.timezone.utc).isoformat(), **data)
        with (out / 'progress.jsonl').open('a', encoding='utf-8') as stream:
            stream.write(json.dumps(row) + '\n'); stream.flush()
        print(json.dumps(row), flush=True)
    return progress


def validate(plan, policy):
    from experiment_scope import Scope
    expected={(c,s,r,a) for c in CASES for s in (1006,1007) for r in ('fixed32','wall60') for a in ARMS}
    observed=[(c['case'],c['seed'],c['regime'],c['arm']) for c in plan['cells']]
    if plan['authorization']!='AUTHORIZED_ECONOMIC_DESTROY_ONCE' or len(observed)!=48 or set(observed)!=expected:
        raise ValueError('only the fixed 48 train cells are authorized')
    if [c['id'] for c in plan['cells']]!=plan['locked_order']:
        raise ValueError('locked execution order changed')
    for c in plan['cells']:
        if (c['seconds'],c['iterations'])!=((180,32) if c['regime']=='fixed32' else (60,1000000)):
            raise ValueError('fixed work/time protection changed')
    scope=Scope.from_dict(policy)
    if scope.allowed!=frozenset((0,'train',c) for c in CASES) or scope.operations!=frozenset(('initialize','warmup','infer','search')):
        raise ValueError('only the four original train instances are allowed')
    if plan['limits']!=dict(total_s=10800,load_s=900,post_s=900,forwards=80000,search_forwards=79999,
        cell_requests=4000000,online_requests=130000000,all_requests=132000000,cell_closing=200,
        online_closing=9600,post_requests=1600000,post_states=8000,independent_routes=800000):
        raise ValueError('registered limits changed')
    if plan['design']['mix_uniform_probability']!=.5 or plan['design']['mix_burden_probability']!=.5:
        raise ValueError('fixed mixture changed')
    if 79999*1535+48*20600+48*200+100+100!=123797065:
        raise ValueError('static request envelope mismatch')
    cp=plan['checkpoint_reference']
    if (cp['id'],cp['train_seed'],cp['steps'])!=('f0_r0',2000,1440):raise ValueError('checkpoint changed')


def aggregate(results):
    per_case={};macro={}
    for regime in ('fixed32','wall60'):
        per_case[regime]={}
        for case in CASES:
            group={a:[r for r in results if (r['case'],r['regime'],r['arm'])==(case,regime,a)] for a in ARMS}
            if any(len(v)!=2 for v in group.values()):raise ValueError('missing paired unit')
            m={a:math.fsum(r['final']['net_benefit_U'] for r in group[a])/2 for a in ARMS}
            per_case[regime][case]=dict(mean_U=m,ER_minus_U=m['ER']-m['U'],ER_minus_SR=m['ER']-m['SR'],
                complete_reconstructions={a:math.fsum(r['completed_reconstructions_in_budget'] for r in group[a])/2 for a in ARMS},
                accepted_improvements={a:math.fsum(len(r['history'])-1 for r in group[a])/2 for a in ARMS})
        macro[regime]={key:math.fsum(per_case[regime][c][key] for c in CASES)/4 for key in ('ER_minus_U','ER_minus_SR')}
    wall=per_case['wall60'];positive=sum(wall[c]['ER_minus_U']>0 for c in CASES)
    rc=math.fsum(wall[c]['ER_minus_U'] for c in CASES if c.startswith('rc'))/2
    gates=dict(complete_48=len(results)==48,fixed_ER_U=macro['fixed32']['ER_minus_U']>=0,
        fixed_ER_SR=macro['fixed32']['ER_minus_SR']>=0,wall_ER_U=macro['wall60']['ER_minus_U']>25,
        wall_three_cases=positive>=3,wall_RC=rc>0,wall_ER_SR=macro['wall60']['ER_minus_SR']>1)
    return dict(status='COMPLETE',decision='PROPOSE_FIXED_F0_R1_CONFIRMATION' if all(gates.values()) else 'STOP_ECONOMIC_DESTROY_RULE',
        gates=gates,per_case=per_case,macro=macro,positive_cases=positive,RC_wall_ER_minus_U=rc,
        inference='four historically seen fold0/train cases; conditional mechanism only')


def run(plan,policy,out):
    import psutil
    from experiment_scope import Scope,restricted_scope
    validate(plan,policy)
    begin=time.perf_counter();deadline=begin+10800
    quota=Quota();results=[];telemetry=None;stage='resource_admission'
    progress=progress_recorder(out,begin)
    try:
        resource=resource_probe(plan['runtime']['cpu'],plan['runtime']['gpu_index'],out)
        admitted=resource_admitted(resource) and resource['gpu_uuid']==plan['runtime']['gpu_uuid'] and '5090' in resource['gpu_name']
        save(out/'resource_admission.json',dict(resource,passed=admitted,single_admission=True))
        if not admitted:
            save(out/'completion.json',dict(status='NOT_COMPLETE',reason='WAITING_RESOURCE',retry=False,completed_cells=0))
            return
        telemetry=Telemetry(plan['runtime']['cpu'],plan['runtime']['gpu_index'],out);telemetry.thread.start()
        with restricted_scope(Scope.from_dict(policy)):
            stage='load_JIT_one_warmup';start=time.perf_counter();progress(stage+'_begin')
            with protection(900,deadline):
                import jax
                from profit_core import ProfitTask,partial_batch
                from profit_neural import CompiledPredictor,predict
                jax.config.update('jax_default_matmul_precision','highest')
                model,digest=load_frozen(plan,out);predictor=CompiledPredictor(model)
                warm=plan['warmup_context'];task=ProfitTask(warm['case'],fold=0,role='train');meter=Meter()
                from experiment_scope import require_operation
                require_operation('warmup')
                with ExitStack() as stack:
                    instrument(task,quota,meter,stack)
                    batch,_=partial_batch(task,warm['before_routes'],warm['removed'],'maskco_base')
                    quota.forward();predict(predictor,batch)
                save(out/'load_and_warmup.json',dict(seconds=time.perf_counter()-start,warmup_forwards=1,
                    context=warm['id'],search_forwards_remaining=79999,optimizer_reads=0,training_updates=0,
                    parameter_digest=digest,setup_counts=dict(meter.count),backend=jax.default_backend(),
                    environment={k:os.environ.get(k) for k in ('OMP_NUM_THREADS','OPENBLAS_NUM_THREADS','MKL_NUM_THREADS',
                        'NUMEXPR_NUM_THREADS','CUDA_VISIBLE_DEVICES','JAX_PLATFORMS','XLA_FLAGS')},
                    versions={n:importlib.metadata.version(n) for n in ('jax','jaxlib','flax','numpy','optax','psutil')}))
                del task,batch
            progress(stage+'_complete')
            for name in ('cells','candidates','diagnostics','selections'):(out/name).mkdir()
            stage='matrix'
            for cell in plan['cells']:
                telemetry.check();progress('cell_begin',id=cell['id'])
                with protection(210 if cell['regime']=='fixed32' else 90,deadline):
                    result=solve(cell,predictor,quota,out)
                progress('cell_end',id=cell['id'],status=result['status'],complete=result['completed_reconstructions_in_budget'],
                    U=result['final']['net_benefit_U'] if result['final'] else None)
                if result['failure'] or not result['selected_incumbent_in_budget'] or (cell['regime']=='fixed32' and result['completed_reconstructions_in_budget']!=32):
                    raise RuntimeError('main unit failed: '+cell['id'])
                results.append(result)
            stage='independent_post';progress(stage+'_begin')
            with protection(900,deadline):audit=postprocess(results,quota,out)
            telemetry.close();telemetry=None
            affinity=tree_affinity(plan['runtime']['cpu'],psutil.Process())
            from profit_neural import parameter_digest
            if parameter_digest(model)!=digest:raise ValueError('frozen network changed')
            report=aggregate(results);report.update(audit=audit,resource_compliant=True)
            save(out/'RESULTS.json',report)
            save(out/'completion.json',dict(status='COMPLETE',decision=report['decision'],completed_cells=len(results),
                total_measured_s=time.perf_counter()-begin,quota=quota.snapshot(),training_updates=0,validation_added=0,
                frozen_digest_before=digest,frozen_digest_after=parameter_digest(model),own_process_tree=affinity,retry=False))
            progress('complete',decision=report['decision'])
    except BaseException as exc:
        (out/'failure.log').write_text(traceback.format_exc(),encoding='utf-8')
        save(out/'completion.json',dict(status='NOT_COMPLETE',phase=stage,completed_cells=len(results),
            error=type(exc).__name__+': '+str(exc),elapsed_s=time.perf_counter()-begin,quota=quota.snapshot(),
            missing=[c['id'] for c in plan['cells'] if c['id'] not in {r['id'] for r in results}],retry=False))
        raise
    finally:
        if telemetry is not None:telemetry.close()


def main():
    parser=argparse.ArgumentParser();parser.add_argument('--execution',type=Path,required=True)
    parser.add_argument('--scope',type=Path,required=True);parser.add_argument('--out',type=Path,required=True)
    args=parser.parse_args();plan,policy=read(args.execution),read(args.scope)
    validate(plan,policy);bind_cpu(plan['runtime']['cpu'])
    args.out.mkdir(parents=True,exist_ok=False)
    with protection(10800,time.perf_counter()+10800):run(plan,policy,args.out)

if __name__=='__main__':main()
