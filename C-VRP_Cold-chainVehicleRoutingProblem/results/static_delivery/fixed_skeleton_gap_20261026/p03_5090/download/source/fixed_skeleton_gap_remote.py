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
from project_paths import EXTENSION_ROOT, WORKSPACE_ROOT

P0 = Path('/home/hzeng/project/MASKCO-Main/C-VRP_Cold-chainVehicleRoutingProblem/research/fixed_skeleton_gap_20261026/p03_5090')/'inputs/P0'
OUT = Path('/home/hzeng/project/MASKCO-Main/C-VRP_Cold-chainVehicleRoutingProblem/research/fixed_skeleton_gap_20261026/p03_5090')/'outputs'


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


def run_numeric():
    import numpy as np
    import scipy
    from scipy.optimize import milp
    from scipy.sparse import save_npz
    from experiment_scope import Scope, restricted_scope
    from profit_core import ProfitTask
    from fixed_skeleton_gap_model import build_model
    request=read(P0/'numerical_request_DRAFT.json')
    manifest=read(Path('/home/hzeng/project/MASKCO-Main/C-VRP_Cold-chainVehicleRoutingProblem/research/fixed_skeleton_gap_20261026/p03_5090')/'inputs/archived_contexts8_DRAFT.json')
    contexts=manifest['contexts']
    if [r['id'] for r in contexts]!=request['context_ids_in_order'] or len(contexts)!=8:
        raise ValueError('locked context order mismatch')
    ledger=Ledger(OUT); cache={}; complete=[]; attempted=[]; start=time.perf_counter()
    scope=Scope('fixed_skeleton_gap_p03_5090',frozenset((0,'train',c) for c in request['scope']['cases']),frozenset())
    failure=None
    try:
        if scipy.__version__!='1.15.3':raise ValueError('registered scipy version differs')
        with restricted_scope(scope):
            for index,context in enumerate(contexts):
                ident=context['id']; directory=OUT/'contexts'/ident; directory.mkdir(parents=True,exist_ok=False)
                attempted.append(ident); ledger.begin('build',30); progress(ledger,ident,index=index)
                if context['case'] not in cache:
                    cache[context['case']]=ProfitTask(context['case'],fold=0,role='train',profile='main_Product1',minimum_quality=.8,value_multiplier=1)
                task=cache[context['case']]
                baseline,results=audit_state(task,context,context['before_routes'],ledger,directory,'baseline')
                if abs(baseline['strict_score']['net_benefit_U']-context['baseline_complete_U'])>1e-7:
                    raise ValueError('archived B amount differs')
                local=build_model(context,task); algebra=local.algebra
                embedded=local.embed(context['before_routes'],context['removed'],context['before_routes'],results)
                violations=algebra.violations(embedded)
                bridge=local.nominal-float(algebra.c@embedded)
                embedding=dict(violations=violations,converted_model_U=bridge,
                    baseline_U=baseline['strict_score']['net_benefit_U'],
                    absolute_objective_difference=abs(bridge-baseline['strict_score']['net_benefit_U']))
                save(directory/'baseline_embedding.json',embedding)
                np.savez_compressed(directory/'baseline_embedding.npz',x=embedded)
                if max(violations['row'],violations['bounds'],violations['integer'],embedding['absolute_objective_difference'])>1e-7:
                    raise ValueError('B canonical schedule not contained / objective bridge differs')
                save_npz(directory/'matrix.npz',algebra.A)
                np.savez_compressed(directory/'model_arrays.npz',c=algebra.c,lower=algebra.lower,upper=algebra.upper,
                    row_lower=algebra.rowlo,row_upper=algebra.rowhi,integrality=algebra.integrality)
                save(directory/'model_metadata.json',dict(variables=algebra.names,row_tags=algebra.tags,
                    rows=len(algebra.rowlo),columns=len(algebra.names),nnz=algebra.A.nnz,
                    binary_variables=int(np.count_nonzero(algebra.integrality)),M_records=algebra.ms,
                    nominal=local.nominal,numeric_envelope=local.numeric_envelope,
                    fixed_skeletons=local.chains,slot_members=local.members))
                ledger.phase.check(); build_seconds=time.perf_counter()-ledger.phase.start
                ledger.begin('solve',120)
                # One second remains inside the 120-second phase for interface
                # conversion and endpoint export; no extra optimization call.
                options=dict(disp=True,presolve=True,time_limit=119.,mip_rel_gap=0.,threads=1)
                ledger.take('solver_calls')
                save(directory/'solver_options.json',dict(options=options,phase_limit_s=120,
                    interface_return_reserve_s=1,thread_option_explicit=True,
                    raw_log='../../numeric.log',integer_endpoint_selection='only returned x'))
                progress(ledger,ident,index=index,options=options)
                print('BEGIN_HIGHS '+ident,flush=True)
                call_start=time.perf_counter()
                result=milp(algebra.c,integrality=algebra.integrality,bounds=algebra.bounds,
                            constraints=algebra.constraints,options=options)
                call_seconds=time.perf_counter()-call_start
                print('END_HIGHS '+ident,flush=True)
                raw={key:clean(value) for key,value in result.items() if key!='x'}
                raw.update(solver_call_wall_s=call_seconds,valid_upper_U=None,
                    bound_kind='SOLVER_REPORTED_UNCERTIFIED',
                    solver_reported_upper_U=None if result.get('mip_dual_bound') is None else clean(local.nominal-result.mip_dual_bound),
                    raw_scalar_representations={key:repr(value) for key,value in result.items() if key!='x'})
                save(directory/'solver_result.json',raw)
                if result.x is not None:np.savez_compressed(directory/'returned_endpoint.npz',x=result.x)
                ledger.phase.check(); solve_seconds=time.perf_counter()-ledger.phase.start
                if result.status not in (0,1):raise RuntimeError('unexpected solver status with known B: '+str(result.message))
                ledger.begin('endpoint_audit',30); progress(ledger,ident,index=index)
                endpoint=None; delta=None; witness=False
                if result.x is not None:
                    routes=local.decode(result.x)
                    save(directory/'returned_routes.json',routes)
                    endpoint,_=audit_state(task,context,routes,ledger,directory,'endpoint')
                    delta=endpoint['strict_score']['net_benefit_U']-baseline['strict_score']['net_benefit_U']
                    witness=delta>1.
                elif result.status==0:
                    raise RuntimeError('optimal solver status without a returned endpoint')
                ledger.phase.check()
                record=dict(id=ident,case=context['case'],archive_seed=context['seed'],
                    status='WITNESS' if witness else 'UNKNOWN',solver_status=int(result.status),
                    baseline=baseline['strict_score'],endpoint=None if endpoint is None else endpoint['strict_score'],
                    delta_U=delta,exists_improvement=None if delta is None else delta>1e-7,
                    exists_practical_gap=witness,valid_upper_U=None,excludes_practical_gap=None,
                    build_seconds=build_seconds,solve_phase_seconds=solve_seconds,solver_call_seconds=call_seconds,
                    endpoint_phase_seconds=time.perf_counter()-ledger.phase.start,
                    rows=len(algebra.rowlo),columns=len(algebra.names),nnz=algebra.A.nnz,
                    counts_cumulative=dict(ledger.count))
                save(directory/'context_result.json',record); complete.append(record)
                ledger.begin('between_contexts',360); progress(ledger,ident,context_completed=True)
                del result,local,algebra,embedded,results
    except BaseException as exc:
        failure=dict(type=type(exc).__name__,message=str(exc),traceback=traceback.format_exc(),
                     phase=ledger.phase.name,context_id=attempted[-1] if attempted else None)
        save(OUT/'failure.json',failure)
        print(traceback.format_exc(),flush=True)
    cases={c:dict(contexts_completed=sum(r['case']==c for r in complete),
                   witnesses=sum(r['case']==c and r['exists_practical_gap'] for r in complete))
           for c in request['scope']['cases']}
    full=len(complete)==8 and failure is None
    supported=full and sum(row['witnesses']>0 for row in cases.values())>=3
    summary=dict(status='COMPLETE' if full else 'NOT_COMPLETE',
        hypothesis='SUPPORTED_EXISTENCE_ON_LOCKED_CONTEXTS' if supported else ('UNKNOWN' if full else 'NOT_COMPLETE'),
        contexts_completed=len(complete),contexts_expected=8,attempted=attempted,
        not_started=[r['id'] for r in contexts if r['id'] not in attempted],
        complete_contexts=complete,cases=cases,counts=dict(ledger.count),
        timing_components=dict(ledger.timing),numeric_worker_wall_s=time.perf_counter()-start,
        failure=failure,valid_upper_U=None,validation_added=0,ledger_unchanged=[16,5,4,4],
        weight_loads=0,forwards=0,training_updates=0,online_MASKCO_searches=0,
        local_solver_calls=ledger.count['solver_calls'],monitor='PAUSED',formal_test=False)
    save(OUT/'summary.json',summary)
    return 0 if full else 1


def run_tests():
    import numpy as np
    import unittest
    from fixed_skeleton_gap_model import Algebra, LocalModel, complete_arcs, slot_members, skeletons, structural_membership

    class Checks(unittest.TestCase):
        def test_01_finite_M_switch(self):
            a=Algebra(); x=a.variable('x',-2,7); y=a.variable('y',1,5); b=a.variable('b',0,1,integer=True)
            a.le_if({x:1,y:-1},-1,b,'edge');a.materialize()
            self.assertLess(a.violations([7,1,0])['row'],1e-12)
            self.assertGreater(a.violations([7,1,1])['row'],0)
            self.assertLess(a.violations([0,1,1])['row'],1e-12)
            self.assertTrue(math.isfinite(a.ms[0]['M']))

        def test_02_assignment_age_equality(self):
            a=Algebra(); u=a.variable('u',0,10); t=a.variable('t',0,10); d=a.variable('d',0,10); b=a.variable('b',0,1,integer=True)
            a.eq_if({u:1,t:-1,d:1},2,b,'link');a.materialize()
            self.assertLess(a.violations([4,5,3,1])['row'],1e-12)
            self.assertGreater(a.violations([5,5,3,1])['row'],.9)
            self.assertLess(a.violations([10,0,10,0])['row'],1e-12)

        def test_03_order_cycle_and_restart_free(self):
            a=Algebra();p=a.variable('p',0,3);q=a.variable('q',0,3);x=a.variable('x',0,1,integer=True)
            a.row({p:1,q:-1,x:4},upper=3,tag='mtz');a.materialize()
            self.assertEqual(a.violations([1,2,1])['row'],0)
            self.assertGreater(a.violations([2,1,1])['row'],0)
            self.assertEqual(a.violations([3,0,0])['row'],0)

        def test_04_all_arcs_and_new_routes(self):
            groups=slot_members([(0,(1,2)),(2,(3,))],{4,5},5)
            self.assertEqual(len(groups),4)
            for group in groups:
                arcs=complete_arcs(group)
                self.assertEqual(len(arcs),len(group)*(len(group)-1)+2*len(group))
                self.assertEqual(len(arcs),len(set(arcs)))
                self.assertTrue(all((0,i) in arcs and (i,-1) in arcs for i in group))
            self.assertEqual(groups[-1],(4,5))

        def test_05_projection_empty_and_direction(self):
            before=[[1,4,2],[5],[3]]
            self.assertEqual(skeletons(before,[4,5]),[(0,(1,2)),(2,(3,))])
            self.assertTrue(structural_membership(before,[4,5],[[4,1,2],[3],[5]],5))
            with self.assertRaises(ValueError):structural_membership(before,[4,5],[[2,1],[3,4,5]],5)
            with self.assertRaises(ValueError):structural_membership(before,[4,5],[[1,3,2],[4,5]],5)

        def test_06_objective_bridge_direction(self):
            c=np.asarray([2.,1.,.5,-.5]);x=np.asarray([4.,3.,12.,2.])
            nominal=100.; loss=float(c@x)
            self.assertEqual(nominal-loss,84.)
            lower_loss=loss-2
            self.assertGreater(nominal-lower_loss,nominal-loss)

        def test_07_decode_only_returned_endpoint(self):
            a=Algebra(); z={0:a.variable('z',0,1,integer=True)}
            y={(0,i):a.variable(('y',i),0,1,integer=True) for i in (1,2)}
            arcs={(0,i,j):a.variable(('arc',i,j),0,1,integer=True) for i,j in complete_arcs((1,2))}
            a.materialize();v=np.zeros(len(a.names));v[z[0]]=1
            for i in (1,2):v[y[0,i]]=1
            for edge in ((0,1),(1,2),(2,-1)):v[arcs[(0,)+edge]]=1
            m=LocalModel(a,[],[(1,2)],z,y,{},arcs,{},{},{},{},0,{})
            self.assertEqual(m.decode(v),[[1,2]])
            v[arcs[0,2,1]]=1
            with self.assertRaises(ValueError):m.decode(v)

        def test_08_pool_conservation(self):
            ledger=Ledger();ledger.count['strict']=1600
            with self.assertRaises(RuntimeError):ledger.take('strict')
            self.assertEqual(ledger.count['independent'],0)
            ledger.take('independent')
            self.assertEqual(ledger.count['independent'],1)
            ledger.count['solver_calls']=8
            with self.assertRaises(RuntimeError):ledger.take('solver_calls')

        def test_09_deadline_no_resumed_solve(self):
            clock=[0.];phase=Phase(lambda:clock[0]);phase.begin('solve',120)
            clock[0]=120.
            with self.assertRaises(TimeoutError):phase.check()
            phase.begin('endpoint_audit',30);phase.check()
            clock[0]=150.
            with self.assertRaises(TimeoutError):phase.check()

        def test_10_inactive_slot_bounds_and_storage(self):
            a=Algebra();d=a.variable('D',-.1,10);z=a.variable('z',0,1,integer=True)
            a.row({d:1,z:-10},upper=0);a.row({d:1,z:.1},lower=0);a.materialize()
            self.assertEqual(a.violations([0,0])['row'],0)
            self.assertGreater(a.violations([1,0])['row'],0)
            self.assertEqual(a.violations([5,1])['row'],0)
            stream=io.StringIO();json.dump({'elapsed_s':3.,'phase_elapsed_s':1.,'unknown':None},stream)
            self.assertIsNone(json.loads(stream.getvalue())['unknown'])

    start=time.perf_counter();suite=unittest.defaultTestLoader.loadTestsFromTestCase(Checks)
    result=unittest.TextTestRunner(verbosity=2).run(suite)
    record=dict(status='PASS' if result.wasSuccessful() else 'FAIL',tests=result.testsRun,
        failures=len(result.failures),errors=len(result.errors),elapsed_s=time.perf_counter()-start,
        real_instance_loads=0,weight_loads=0,forwards=0,route_evaluations=0,solver_calls=0,
        description='algebraic coefficient/graph interface arrays only; no customer instances generated')
    save(OUT/'tests.json',record)
    return 0 if result.wasSuccessful() else 1


def main():
    parser=argparse.ArgumentParser();parser.add_argument('mode',choices=('tests','numeric'));parser.add_argument('--cpu',type=int,required=True)
    args=parser.parse_args()
    import psutil
    process=psutil.Process();process.cpu_affinity([args.cpu])
    if process.cpu_affinity()!=[args.cpu]:raise RuntimeError('worker CPU affinity mismatch')
    if args.mode=='tests':return run_tests()
    return run_numeric()


if __name__=='__main__':
    try:
        raise SystemExit(main())
    except Exception as exc:
        save(OUT/'entry_failure.json',dict(type=type(exc).__name__,message=str(exc),traceback=traceback.format_exc()))
        traceback.print_exc();raise SystemExit(1)
