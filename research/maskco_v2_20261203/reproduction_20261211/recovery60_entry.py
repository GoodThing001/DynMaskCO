"""Extend the registered cold-chain baselines to all original instance panels."""
import argparse
from functools import lru_cache
import gzip
import inspect
import json
from pathlib import Path
import random
import sys
from textwrap import dedent
from time import perf_counter
from types import SimpleNamespace
from unittest.mock import patch

import numpy as np


HERE = Path(__file__).resolve().parent
ROOT = HERE.parent
PANEL = ROOT / "all_panels_20261210"
OLD = ROOT / "final_external_20261210_attempt03"
sys.path[:0] = [str(PANEL), str(OLD)]
from external import Case, SEED
import legacy

LEARNED = (*legacy.TRAINED, "RouteFinder", "CaDA", "MVMoE", "RRNCO")
STRONG = ("ALNS_plus", "NDS_Econ", "PyVRP_HGS")
ALL = (*legacy.METHODS, *STRONG)


def replace(function, substitutions):
    function = inspect.unwrap(function)
    source = dedent(inspect.getsource(function))
    for before, after in substitutions:
        if before not in source:
            raise ValueError(f"{function.__qualname__} has no {before}")
        source = source.replace(before, after)
    scope = {}
    exec(compile(source, inspect.getsourcefile(function), "exec"), function.__globals__, scope)
    return scope[function.__name__]


class Task:
    def __init__(self, case, routes):
        self.case = case
        self.ids = (0, *sorted(i for route in routes for i in route))
        self.index = {i: j for j, i in enumerate(self.ids)}
        self.n = len(self.ids)-1
        self.starting = tuple(tuple(self.index[i] for i in route) for route in routes)
        self.nominal = sum(case.nodes[i, 3] for i in self.ids)*case.model.price
        self.c = case.row["config"]
        self.condition = case.row["condition"]
        self.row = dict(case.row, N=self.n)
        self.fold, self.role, self.model = 0, "development", case.model
        self.model.max_age = (1-self.model.minimum)/self.model.rate
        self.nodes = case.nodes[list(self.ids)].copy()
        matrix = np.ix_(self.ids, self.ids)
        self.minutes, self.km = case.minutes[matrix], case.km[matrix]
        self.distance = self.minutes*self.c["routing"]["speed_km_per_min"]
        if case.row["group"] == "雅典四车" and self.n > 1:
            d = (self.km+self.km.T)/2
            squared = d*d
            gram = -.5*(squared-squared.mean(0)-squared.mean(1)[:, None]+squared.mean())
            val, vec = np.linalg.eigh(gram)
            self.nodes[:, 1:3] = vec[:, -2:]*np.sqrt(np.maximum(val[-2:], 0))
        self.volume = case.volume[list(self.ids)]
        self.route = lru_cache(maxsize=16000)(self.route)
        self.ins = dict(nodes=self.nodes.tolist(), distance=self.distance, name=case.row["case"])

    def initial(self):
        return self.starting

    def identity(self):
        return {k:self.row[k] for k in ("N", "case", "source", "mother")}

    def original(self, route):
        return tuple(self.ids[i] for i in route)

    def route(self, route):
        result = self.case._route(self.original(route))
        if result is None:
            return SimpleNamespace(feasible=False, net_benefit=0., reason="STRICT_ROUTE")
        return IndexedRoute(self, route, result)

    def evaluate(self, routes, *, audit=False):
        if sorted(i for route in routes for i in route) != list(range(1, self.n+1)):
            raise ValueError("Incomplete block coverage")
        priced = [self.route(tuple(route)) for route in routes]
        if not all(r.feasible for r in priced):
            raise ValueError("Infeasible block route")
        u = sum(r.net_benefit for r in priced)
        return dict(net_benefit_U=u,equivalent_loss_cost_U=self.nominal-u,independently_audited=audit)


class IndexedRoute:
    def __init__(self, task, route, priced):
        self.task, self.ids = task, route
        self.net_benefit, self.distance, _, _, _, self.min_quality = priced
        self.feasible, self.reason = True, None

    @property
    def schedule(self):
        nodes, minutes = self.task.nodes, self.task.minutes
        at, after = nodes[0,5], 0
        for i in reversed(self.ids):
            at = min(nodes[i,5], at-minutes[i,after]-nodes[i,6])
            after = i
        departure = at-minutes[0,after]
        at, previous, stops = departure, 0, []
        for i in self.ids:
            at = max(at+minutes[previous,i], nodes[i,4])+nodes[i,6]
            stops.append(dict(customer=i, completion=at,
                              quality=1-self.task.model.rate*(at-departure)))
            previous = i
        return departure, stops

    @property
    def departure(self):
        return self.schedule[0]

    @property
    def stops(self):
        return self.schedule[1]


def grouping(case, routes, max_size):
    """Pack complete routes by their bearing from the depot; keep all original stops."""
    if case.n <= max_size:
        return [routes]
    xy = case.nodes[:,1:3]-case.nodes[0,1:3]
    def bearing(route):
        x, y = xy[list(route)].mean(axis=0)
        return np.arctan2(y,x)
    batches = [[]]
    count = 0
    for route in sorted(routes, key=bearing):
        if count and count+len(route)>max_size:
            batches.append([])
            count = 0
        batches[-1].append(route)
        count += len(route)
    return batches


def runtime(method):
    sys.path.insert(0, str(legacy.REFERENCES))
    import trial
    trial.sized_evaluator(100)
    if method in legacy.TRAINED:
        script = legacy.WORKSPACE / "C-VRP_Cold-chainVehicleRoutingProblem/scripts"
        sys.path.insert(0, str(script))
        sys.modules.pop("project_paths", None)
        from project_paths import configure_imports
        configure_imports(("comparison_methods_v2", "comparison_methods", "static_profit"))
        import policy_v2
        import frozen_construct
        import environment_v2
        if method in ("AttentionModel","POMO"):
            policy_v2.parent.ROOT = legacy.WORKSPACE / "restored"
        state = frozen_construct.ConstructState
        state.__init__ = replace(state.__init__, [("range(1,101)", "range(1,len(task.ins['nodes']))")])
        state.allowed = replace(state.allowed, [("np.zeros(101", "np.zeros(len(self.task.ins['nodes'])")])
        environment_v2.rollout = replace(environment_v2.rollout, [
            ("range(201)", "range(2*len(task.ins['nodes'])-1)"),
            ("np.arange(101)", "np.arange(len(task.ins['nodes']))")])
        parent = policy_v2.parent.Policy
        parent.encode = replace(parent.encode, [("torch.arange(101", "torch.arange(len(task.ins['nodes'])")])
        if method=="CaR":
            pieces = [("if self.method!='CaR':", "n=len(task.ins['nodes'])-1\n    if self.method!='CaR':"),
                      ("int(i)+99", "int(i)+n-1"), ("i-99", "i-n+1"), ("node-99", "node-n+1")]
            for old, new in [("problem_size=100","problem_size=n"),("routes),100)","routes),n)"),
                             ("range(200)","range(2*n)"),("empty(1,200","empty(1,2*n"),
                             ("integers(100,200)","integers(n,2*n)"),("integers(0,200)","integers(0,2*n)"),
                             ("<100","<n")]:
                pieces.append((old,new))
            parent.improve = replace(parent.improve,pieces)
        trainer = legacy.load("trained_native", legacy.WORKSPACE / "trained_native.py")
        bind = json.loads((legacy.WORKSPACE/"bindings.json").read_text())[method]
        policy, rollout = trainer.load_policy(method,bind,legacy.WORKSPACE)
        if method=="CaR":
            eps = policy.car_env.CVRPEnv.__init__.__globals__["EPSILON"]
            def solve_car(task,clock):
                eps.setdefault(task.n,eps[100])
                return trainer.neural(policy,rollout,task,clock)
            return solve_car
        return lambda task,clock: trainer.neural(policy,rollout,task,clock)
    if method in ("RouteFinder","CaDA","MVMoE","RRNCO"):
        sys.path.insert(0, str(legacy.ASSETS))
        import os
        os.environ["RECENT5_ASSETS"] = str(legacy.ASSETS)
        import torch
        if method in ("RouteFinder","CaDA"):
            import neural_methods as adapter
            adapter.source_features = replace(adapter.source_features,[
                ("scale = np.ptp(xy, axis=0).max()\n    if scale <= 0:\n        raise ValueError(\"No spatial scale in instance\")",
                 "scale = np.ptp(xy, axis=0).max() or 1.0")])
        else:
            import other_methods as adapter
            cls = adapter.Batch
            original = cls.__init__
            def initialize(batch,clock,oracle,starts,stats):
                original(batch,clock,oracle,starts,stats)
                batch.n = oracle.task.n
                for lane in batch.lanes:
                    lane.remaining = set(range(1,batch.n+1))
            cls.__init__ = initialize
            adapter.mvmoe_decode = replace(adapter.mvmoe_decode,[("problem_size=100","problem_size=b.n")])
            adapter.rrnco_decode = replace(adapter.rrnco_decode,[('"num_loc":100','"num_loc":b.n')])
            adapter.rrnco_input = replace(adapter.rrnco_input,[("f.xy/f.xy.max()","f.xy/f.xy.max().clamp_min(1e-6)")])
            adapter.search = replace(adapter.search,[("np.arange(1, 101)","np.arange(1, task.n+1)"),
                ("range(0, 100, 8)","range(0, task.n, 8)")])
        class StrictMask:
            def __init__(self, task, device):
                self.task, self.device = task, device
            def allowed(self, states):
                data = np.zeros((len(states),self.task.n+1), dtype=bool)
                for k,state in enumerate(states):
                    data[k,0] = bool(state.current) or state.done
                    if not state.done:
                        for i in state.remaining:
                            data[k,i] = self.task.route((*state.current,i)).feasible
                return torch.as_tensor(data,device=self.device)
        adapter.MaskOracle = StrictMask
        policy = adapter.prepare(method,legacy.WORKSPACE)
        if method=="RRNCO":
            for module in policy.model.modules():
                if type(module).__name__=="DistanceExpert":
                    cls = type(module)
                    cls._sample_indices = replace(cls._sample_indices,[
                        ("replacement=False","replacement=N<self.sample_size")])
                    break
        return lambda task,clock: (clock.initialize(),adapter.search(policy,task,clock,SEED))
    if method == "NDS_Econ":
        import references
        adapter = references.external
        policy = adapter.scaled_policy()
        return lambda task,clock: adapter.nds_economic.search(policy,task,clock,SEED)
    if method == "PyVRP_legacy":
        sys.path.insert(0,str(legacy.ASSETS))
        import recent_or
        native = recent_or.prepare("PyVRP",legacy.WORKSPACE)
        recent_or.build_data = replace(recent_or.build_data,[
            ('task.ins["distance"]','task.km'), ('km / task.c["routing"]["speed_km_per_min"]','task.minutes'),
            ("delivery=[loads[i]]","delivery=[loads[i]]+([round(1e6*task.volume[i])] if task.case.volume_limit is not None else [])"),
            ("num_available=len(clients), capacity=[native_capacity]","num_available=task.fleet_limit, capacity=[native_capacity]+([round(1e6*task.case.volume_limit)] if task.case.volume_limit is not None else [])")])
        return lambda task,clock: recent_or.search(native,task,clock,SEED)
    if method == "PyVRP_HGS":
        return run_hgs
    if method == "ALNS_plus":
        import references
        return lambda task,clock: run_enhanced(references.v2_arms,task,clock)
    return lambda task,clock: run_classical(method,task,clock)


def run_classical(method, task, clock):
    import profit_search
    import timed_search
    name = "vns" if method=="VNS" else "alns"
    if name=="alns":
        profit_search.alns_search = replace(profit_search.alns_search, [
            ("range(1,101)","range(1,task.n+1)"), ("integers(1,101)","integers(1,task.n+1)"),
            ("nominal = task.model", "remove_count=min(remove_count,task.n)\n    nominal = task.model")])
    else:
        profit_search.vns_search = replace(profit_search.vns_search,[("np.arange(1,101)","np.arange(1,task.n+1)")])
    profit_search.insertion_options = replace(profit_search.insertion_options,[
        ("> 20000","> task.c['routing']['capacity_kg']"),("len(routes) < 100","len(routes) < task.n")])
    with patch.object(timed_search, "SearchClock", lambda *_:clock):
        result = timed_search.classical_search(task,name,seconds=max(.005,clock.deadline-perf_counter()),
                                              iterations=1_000_000,seed=SEED)
    if result["failure"]:
        raise RuntimeError(result["failure"])


def run_enhanced(arms,task,clock):
    arms.load_pinned_alns()
    staged = arms.core.staged
    kernel = arms.search_for_size(task.n)
    original = replace(staged.jit_alns.profit_search.insertion_options,
        [("> 20000","> task.c['routing']['capacity_kg']"),("len(routes) < 100","len(routes) < task.n")])
    def insert(*args,**kwargs):
        insert.calls += 1
        return original(*args,**kwargs)
    with patch.object(staged.jit_alns,"search_scope",lambda _:arms.core.operation_scope(task)), \
         patch.object(staged.jit_alns.timed_search,"SearchClock",lambda *_args,**_kw:clock):
        staged.SEED=SEED
        staged.alns_phase(task,task.initial(),insert,kernel,clock.deadline,clock.start)


def run_hgs(task, clock):
    """Run PyVRP 0.11 HGS with the declared road-time matrix and fleet bounds."""
    import importlib
    import pyvrp
    module = importlib.import_module("pyvrp.solve")
    case = task.case
    factor = 1000
    def tick(v):
        return round(factor*v)
    dem = [[tick(task.nodes[i,3])] for i in range(len(task.ids))]
    caps = [tick(case.mass_limit)]
    if case.volume_limit is not None:
        caps.append(round(1e6*case.volume_limit))
        for i,value in enumerate(task.volume):
            dem[i].append(round(1e6*value))
    xy = [[tick(a),tick(b)] for a,b in task.nodes[:,1:3]]
    clients = [pyvrp.Client(*xy[i],delivery=dem[i],service_duration=tick(s),tw_early=tick(a),tw_late=tick(b))
               for i,(*_,a,b,s) in enumerate(task.nodes) if i]
    depot = pyvrp.Depot(*xy[0])
    vehicle = pyvrp.VehicleType(num_available=clock.limit,capacity=caps,tw_early=tick(task.nodes[0,4]),
               tw_late=tick(task.nodes[0,5]),unit_distance_cost=max(1,tick(case.money)),
               unit_duration_cost=max(1,tick(case.model.cold)))
    d = np.rint(factor*task.km).astype(np.int64)
    np.fill_diagonal(d,0)
    t = np.rint(factor*task.minutes).astype(np.int64)
    instance = pyvrp.ProblemData(clients,[depot],[vehicle],[d],[t])
    initial = pyvrp.Solution(instance,[list(r) for r in task.initial()])
    calls = 0
    class Observed(module.GeneticAlgorithm):
        def __init__(self,data,pm,rng,pop,ls,xover,initial_solutions,params):
            super().__init__(data,pm,rng,pop,ls,xover,[initial,*initial_solutions[1:]],params)
        def run(self,stop,collect_stats,display):
            seen = None
            def observe(cost):
                nonlocal seen,calls
                if perf_counter()>=clock.deadline:
                    return True
                if self._best.is_feasible() and self._best is not seen:
                    seen = self._best
                    routes = []
                    for route in seen.routes():
                        part = ()
                        for i in route.visits():
                            if part and not task.route((*part,i)).feasible:
                                routes.append(part)
                                part = ()
                            part = (*part,i)
                        routes.append(part)
                    calls += 1
                    clock.offer(routes,calls)
                return perf_counter()>=clock.deadline
            return super().run(observe,collect_stats,display)
    clock.initialize()
    with patch.object(module,"GeneticAlgorithm",Observed):
        module.solve(instance,lambda _:perf_counter()>=clock.deadline,SEED,False)


def run(row, method, budget):
    import os
    random.seed(SEED)
    np.random.seed(SEED)
    if method in (*LEARNED,"NDS_Econ"):
        import torch
        torch.set_num_threads(1)
        torch.set_num_interop_threads(1)
        torch.manual_seed(SEED)
    solve = runtime(method)
    from experiment_scope import Scope, restricted_scope
    from timed_search import SearchClock
    case = Case(row,budget)
    first = case.initial()
    case.offer(first,"common_feasible_opening") if first else None
    if case.history:
        size = 100 if method in LEARNED else case.n
        fleet = [tuple(routes) for routes in grouping(case,first,size)]
        best = {}
        class BlockClock(SearchClock):
            def offer(clock, routes, iteration):
                if iteration:
                    case.counts["adapter_candidates"] += 1
                if len(routes)>clock.limit or any(not clock.task.route(tuple(r)).feasible for r in routes):
                    return False
                if iteration:
                    case.counts["adapter_strict_candidates"] += 1
                result = super().offer(routes,iteration)
                if result and iteration:
                    case.counts["adapter_improvements"] += 1
                    candidate = tuple(clock.task.original(r) for r in routes)
                    case.offer([r for group in best.values() for r in group]+list(candidate),method)
                return result
        with restricted_scope(Scope("single-table",frozenset({(0,"development",row["case"])}),
                                   frozenset({"initialize","infer","search"}))):
            best.update(enumerate(fleet))
            for i in range(len(fleet)):
                span = case.remaining()/(len(fleet)-i)-.02
                if span<=.02:
                    break
                current = best.pop(i)
                task = Task(case,current)
                if task.n<=1:
                    best[i]=current
                    continue
                clock = BlockClock(task,span)
                clock.deadline=min(clock.deadline,case.deadline-.02)
                clock.limit = case.limit-sum(len(group) for group in best.values())
                task.fleet_limit = clock.limit
                solve(task,clock)
                best[i] = tuple(task.original(r) for r in clock.events[-1]["routes"]) if clock.events else current
    wall = perf_counter()-case.start
    last = case.history[-1] if case.history else None
    score = case.score(last["routes"],audit=True) if last else None
    result = dict(case=row["case"],group=row["group"],N=row["N"],family=row.get("family"),arm=method,
                  seed=SEED,cpu=min(os.sched_getaffinity(0)),budget_s=budget,wall_s=wall,
                  status="FEASIBLE" if score else "NO_FEASIBLE_INCUMBENT",history=case.history,
                  terminal_U=last["U"] if last else None,terminal_score=score,
                  solver_candidates=dict(case.counts),final_origin=last["origin"] if last else None)
    return result


def main():
    p=argparse.ArgumentParser(description=__doc__)
    p.add_argument("method",choices=ALL)
    p.add_argument("case")
    p.add_argument("budget",type=float)
    p.add_argument("output",type=Path)
    args=p.parse_args()
    row=next(r for r in json.loads((PANEL/"panel.json").read_text(encoding="utf-8")) if r["case"]==args.case)
    result=run(row,args.method,args.budget)
    with gzip.open(args.output,"xt",encoding="utf-8") as out:
        json.dump(result,out,allow_nan=False)
    print(args.method,args.case,result["status"],result["terminal_U"],result["solver_candidates"],flush=True)


if __name__=="__main__":
    main()
