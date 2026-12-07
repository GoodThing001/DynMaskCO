"""Single-core XTW cross-method comparison. All reported incumbents finish audit by 60 s."""
import datetime as dt
import gzip
import hashlib
import json
import math
import os
from pathlib import Path
import random
import sys
import time
import traceback
from unittest.mock import patch

HERE = Path(__file__).resolve().parent
ROOT = Path('/home/hzeng/project/MASKCO-Main')
C = ROOT / '_route_split_C_20261118'
EXT = 'C-VRP_Cold-chainVehicleRoutingProblem'
STAGES = ROOT / EXT / 'research/comparison_stage3_20261022'
RUN10 = STAGES / 'run10_six_methods_dev72/recovery_preparation/workspace'
SPECIAL = {'RouteFinder':'run09_rf_gpu1_paired', 'CaDA':'run07_cada_acceptance_rf_analysis'}
ARCH = ('ALNS', 'REFERENCE', 'PREFILTER')
PROXY = ('OR-Tools', 'PyVRP')


def read(path):
    return json.loads(path.read_text(encoding='utf-8-sig'))


def save(path, data):
    with path.open('x', encoding='utf-8') as f:
        json.dump(data, f, ensure_ascii=False, allow_nan=False)


def setup(method):
    plan = read(C/'plan.json')
    workspace = STAGES/SPECIAL[method]/'workspace' if method in SPECIAL else RUN10
    scripts = Path(plan['frozen_root'])/EXT/'scripts'
    sys.path.insert(0, str(C))
    sys.path.insert(0, str(scripts/'static_profit'))
    import experiment_scope
    if method not in ARCH:
        sys.path.insert(0,str(workspace/EXT/'scripts/static_profit'))
    import profit_core
    import xtw_adapter
    xtw_adapter.install(plan)
    for path in (workspace/EXT/'scripts/comparison_methods',workspace/EXT/'scripts/comparison_methods_v2',workspace/EXT/'tools',RUN10/EXT/'tools'):
        sys.path.append(str(path))
    return plan, workspace, experiment_scope, profit_core


def load_policy(method, binding, workspace):
    import torch
    import policy_v2
    from environment_v2 import rollout
    checkpoint = Path(binding['checkpoint'])
    if hashlib.sha256(checkpoint.read_bytes()).hexdigest() != binding['checkpoint_sha256']:
        raise ValueError('Checkpoint differs from registered asset')
    data = torch.load(checkpoint, map_location='cpu', weights_only=False)
    if data['method'] != method or data['cursor'] != binding['cursor']:
        raise ValueError('Checkpoint method or cursor mismatch')
    if method in SPECIAL:
        sys.path.insert(0,str(workspace/EXT/'tools'))
        import comparison_run06_runtime_r2 as repaired
        if method == 'RouteFinder':
            import paired_routefinder_run08
            paired_routefinder_run08.install_policy(repaired)
        policy = repaired.policy_class()(method, data['recipe'])
    else:
        policy = policy_v2.Policy(method, torch.device('cpu'))
    policy.load_state_dict(data['model'], strict=True)
    policy.eval()
    return policy, rollout


def neural(policy, rollout, task, clock):
    import torch
    from profit_search import BudgetExpired
    iterations = 0
    clock.initialize()
    try:
        with torch.no_grad():
            while time.perf_counter() < clock.deadline:
                rr, ss, _, _ = rollout(policy,task,starts=4,sample=iterations>0,
                    encode=iterations==0 or policy.method!='DeepACO',deadline=clock.deadline,diagnostic=False)
                candidates = [(r,'MODEL_CONSTRUCTION') for r in rr]
                if policy.method=='CaR':
                    for routes in rr:
                        if time.perf_counter()>=clock.deadline:
                            raise BudgetExpired()
                        improved,_,_=policy.improve(task,routes)
                        if improved is not None:
                            candidates.append((improved,'MODEL_NATIVE_IMPROVEMENT'))
                for routes,origin in candidates:
                    clock.candidate_source=origin
                    clock.offer(routes,iterations+1)
                if policy.method=='DeepACO':
                    policy.update_pheromone(rr,ss)
                iterations+=1
    except BudgetExpired:
        pass
    return clock.finish(policy.method,iterations)


def proxy(method, task, clock, seed, mapped):
    """Distance optimisation in native solver. Exact source capacity units; timed strict selection."""
    clock.initialize()
    nodes=task.ins['nodes']
    scale=10000
    mass_scale=mapped['demand_scale']
    loads=[round(row[3]/mass_scale) for row in nodes]
    capacity=round(mapped['source_capacity'])
    if any(abs(row[3]/mass_scale-load)>1e-7 for row,load in zip(nodes,loads)) or abs(capacity*mass_scale-20000)>1e-6:
        raise ValueError('Non-integral source demands or capacity')
    distances=[[round(d*scale) for d in row] for row in task.ins['distance']]
    travel=[[math.ceil(d*scale) for d in row] for row in task.ins['distance']]
    if method=='PyVRP':
        from pyvrp import Model
        from pyvrp.stop import MaxRuntime
        model=Model()
        loc=[model.add_depot(round(nodes[0][1]*scale),round(nodes[0][2]*scale),tw_early=0,tw_late=round(nodes[0][5]*scale))]
        for i,r in enumerate(nodes[1:],1):
            loc.append(model.add_client(round(r[1]*scale),round(r[2]*scale),delivery=loads[i],
                tw_early=round(r[4]*scale),tw_late=round(r[5]*scale),service_duration=round(r[6]*scale)))
        model.add_vehicle_type(num_available=100,capacity=capacity,fixed_cost=0,tw_early=0,tw_late=round(nodes[0][5]*scale))
        for i in range(len(loc)):
            for j in range(len(loc)):
                model.add_edge(loc[i],loc[j],distance=distances[i][j],duration=travel[i][j])
        left=clock.deadline-time.perf_counter()-0.5
        if left<=0:raise TimeoutError('No native search budget')
        result=model.solve(MaxRuntime(left),seed=seed,display=False,collect_stats=False)
        routes=[list(map(int,r.visits())) for r in result.best.routes()] if result.best.is_feasible() else []
        count=result.num_iterations
    else:
        from ortools.constraint_solver import pywrapcp,routing_enums_pb2
        manager=pywrapcp.RoutingIndexManager(len(nodes),100,0)
        model=pywrapcp.RoutingModel(manager)
        idx=manager.IndexToNode
        cost=model.RegisterTransitCallback(lambda a,b:distances[idx(a)][idx(b)])
        model.SetArcCostEvaluatorOfAllVehicles(cost)
        dem=model.RegisterUnaryTransitCallback(lambda a:loads[idx(a)])
        model.AddDimensionWithVehicleCapacity(dem,0,[capacity]*100,True,'Capacity')
        services=[round(r[6]*scale) for r in nodes]
        transit=model.RegisterTransitCallback(lambda a,b:services[idx(a)]+travel[idx(a)][idx(b)])
        horizon=round(nodes[0][5]*scale)
        model.AddDimension(transit,horizon,horizon,False,'Time')
        dim=model.GetDimensionOrDie('Time')
        for i in range(1,len(nodes)):
            dim.CumulVar(manager.NodeToIndex(i)).SetRange(round(nodes[i][4]*scale),round(nodes[i][5]*scale))
        params=pywrapcp.DefaultRoutingSearchParameters()
        params.first_solution_strategy=routing_enums_pb2.FirstSolutionStrategy.PARALLEL_CHEAPEST_INSERTION
        params.local_search_metaheuristic=routing_enums_pb2.LocalSearchMetaheuristic.GUIDED_LOCAL_SEARCH
        left=clock.deadline-time.perf_counter()-0.5
        if left<=0:raise TimeoutError('No native search budget')
        params.time_limit.FromMilliseconds(int(left*1000))
        sol=model.SolveWithParameters(params)
        routes=[]
        if sol is not None:
            for v in range(100):
                seq=[];i=model.Start(v)
                while not model.IsEnd(i):
                    if idx(i):seq.append(idx(i))
                    i=sol.Value(model.NextVar(i))
                if seq:routes.append(seq)
        count=1 if sol is not None else 0
    reasons=[]
    if not routes:
        reasons.append('NO_NATIVE_SOLUTION')
    elif sorted(i for r in routes for i in r)!=list(range(1,101)):
        reasons.append('COVERAGE')
    else:
        reasons=sorted({v.reason for r in routes if not (v:=task.route(tuple(r))).feasible})
    if not reasons:
        clock.candidate_source='DISTANCE_SOLVER'
        clock.offer(routes,1)
    return clock.finish(method,count,native_routes=routes,native_reasons=reasons,native_s=left)


def execute(method, geometry, block_seed, directory, qualify=False):
    plan,workspace,scope,core=setup(method)
    binding=read(HERE/'matrix.json')['methods'][method]
    cell=next(c for c in plan['cells'] if c['geometry']==f'XTW-n{geometry}' and c['block_seed']==block_seed and c['arm']==(method if method in ARCH else 'ALNS'))
    case,seed=cell['case'],cell['search_seed']
    from timed_search import SearchClock
    from run_dev72_clock import clock_type,semantic_check
    semantic_check(SearchClock)
    policy=rollout=None
    setup_start=time.perf_counter()
    if method not in (*ARCH,*PROXY,'VNS'):
        import torch
        import numpy as np
        torch.set_num_threads(1);torch.set_num_interop_threads(1)
        torch.use_deterministic_algorithms(True)
        policy,rollout=load_policy(method,binding,workspace)
        with scope.restricted_scope(scope.Scope('train-warmup',frozenset([(0,'train','r101')]),frozenset(['initialize','infer','warmup']))), torch.no_grad():
            random.seed(1000);np.random.seed(1000);torch.manual_seed(1000)
            rollout(policy,core.ProfitTask('r101',fold=0,role='train'),starts=4,sample=False,diagnostic=False)
        random.seed(seed);np.random.seed(seed);torch.manual_seed(seed)
    elif method in PROXY:
        if method=='OR-Tools':
            from ortools.constraint_solver import pywrapcp,routing_enums_pb2
        else:
            from pyvrp import Model
            from pyvrp.stop import MaxRuntime
    elif method in ARCH:
        import online_worker
        from canonical_split_runtime import Pools
        from canonical_split_bindings import solve_alns
        online_worker.configure_runtime(plan)
        if method!='ALNS':
            import native_tail, ctypes
            ctypes.CDLL(str(C/'regroup.so'))
    setup_s=time.perf_counter()-setup_start
    if qualify:
        return dict(method=method,qualified=True,setup_s=setup_s)
    cpu_start=time.process_time()
    with scope.restricted_scope(scope.Scope('external-xtw-fixed',frozenset([(0,'validation',case)]),frozenset(['initialize','infer','search']))):
        if method in ARCH:
            for name in ('cells','children','audit','loads'):
                (directory/name).mkdir()
            quota=Pools(plan['limits'],plan['stage_limits'])
            if method=='ALNS':
                solve_alns({'cell':cell},directory,quota)
                with gzip.open(directory/'cells'/cell['id']/'terminal.json.gz','rt') as f:
                    result=json.load(f)
            else:
                result=online_worker.solve_timing(cell,None,quota,directory)
            best=None
        else:
            import timed_search
            t0=time.perf_counter(); utc=dt.datetime.now(dt.timezone.utc)
            task=core.ProfitTask(case,fold=0,role='validation')
            clock=clock_type(SearchClock)(task,start=t0,utc=utc)
            if method=='VNS':
                clock.candidate_source='CLASSICAL_SEARCH'
                with patch.object(timed_search,'SearchClock',lambda *a,**kw:clock):
                    result=timed_search.classical_search(task,'vns',seconds=60.,iterations=1000000,seed=seed)
            elif method in PROXY:
                result=proxy(method,task,clock,seed,read(C/(case+'.json')))
            else:
                result=neural(policy,rollout,task,clock)
            best=clock.model_best
        events=result.get('output_frontier',result['history'])
        accepted=[e for e in events if e['elapsed_s']<=60 and e['score']['independently_audited']]
        if not accepted or result['failure'] or not result['selected_incumbent_in_budget']:
            raise ValueError('Incomplete search: '+str(result['failure']))
        event=max(accepted,key=lambda e:e['score']['net_benefit_U'])
        task=core.ProfitTask(case,fold=0,role='validation')
        audit=task.evaluate(result['routes'],audit=True)
        for s in (result['final'],event['score']):
            if abs(s['net_benefit_U']-audit['net_benefit_U'])>1e-7:raise ValueError('Closing independent audit mismatch')
        if not result['initial']['independently_audited']:raise ValueError('Unverified common start')
        return dict(method=method,geometry=geometry,block_seed=block_seed,search_seed=seed,status='COMPLETE',
            final=audit,routes=result['routes'],common_initial_U=result['initial']['net_benefit_U'],accepted_s=event['elapsed_s'],
            improvement=audit['net_benefit_U']>result['initial']['net_benefit_U']+1e-7,
            native_best=best['score']['net_benefit_U'] if best else None,
            native_routes=result.get('native_routes'),native_reasons=result.get('native_reasons'),iterations=result['iterations'],
            native_budget_s=result.get('native_s'),setup_s=setup_s,accounting=result['timing'],
            online_and_post_cpu_s=time.process_time()-cpu_start,cpu=list(os.sched_getaffinity(0)),utc=dt.datetime.now(dt.timezone.utc).isoformat())


if __name__=='__main__':
    method,geometry,seed,output,mode=sys.argv[1:]
    out=Path(output)
    out.mkdir(parents=True,exist_ok=False)
    try:
        save(out/'result.json',execute(method,int(geometry),int(seed),out,mode=='qualify'))
    except BaseException:
        save(out/'failure.json',dict(method=method,error=traceback.format_exc()))
        raise
