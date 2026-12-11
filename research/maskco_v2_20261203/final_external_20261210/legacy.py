"""Run the previously registered 100-customer adapters against the common task."""
import argparse
from contextlib import nullcontext
from importlib import metadata
import json
import os
from pathlib import Path
import random
import sys
from time import perf_counter
from unittest.mock import patch

from run import HERE, REFERENCES, SEED, load


CLASSICAL = ("ALNS_legacy", "VNS")
TRAINED = ("CaR", "DeepACO", "POMO", "AttentionModel")
RECENT = ("RouteFinder", "CaDA", "MVMoE", "RRNCO", "PyVRP_legacy")
METHODS = (*CLASSICAL, *TRAINED, *RECENT)
WORKSPACE = HERE / "legacy_workspace"
ASSETS = WORKSPACE / "recent"


def run_one(method, row, cap, dest):
    sys.path.insert(0, str(REFERENCES))
    import trial
    from construct import nearest
    from experiment_scope import Scope, restricted_scope
    from native_size import ProjectionTask
    from timed_search import SearchClock, classical_search
    import numpy as np

    random.seed(SEED)
    np.random.seed(SEED)
    trial.sized_evaluator(100)
    trial.nearest_constructor(100)
    setup = perf_counter()
    if row["group"] == "Solomon":
        screen = ProjectionTask(row)
        certificate = [i for i in range(1, 101) if not screen.route((i,)).feasible]
        if certificate:
            trial.write_result(dest,dict(history=[],terminal_U=None,terminal_score=None,case=row["case"],
                                        group=row["group"],family=row["family"],N=100,arm=method,seed=SEED,
                                        cpu=min(os.sched_getaffinity(0)),wall_s=0,budget_s=cap,
                                        certificate_customers=certificate,status="CERTIFIED_INFEASIBLE"))
            return
    if method not in (*CLASSICAL, "PyVRP_legacy"):
        import torch

        torch.set_num_threads(1)
        torch.set_num_interop_threads(1)
        torch.manual_seed(SEED)
    kwargs = {}
    if method in TRAINED:
        script_root = WORKSPACE / "C-VRP_Cold-chainVehicleRoutingProblem/scripts"
        sys.path.insert(0, str(script_root))
        sys.modules.pop("project_paths", None)
        from project_paths import configure_imports
        configure_imports(("comparison_methods_v2", "comparison_methods", "static_profit"))
        if method in ("AttentionModel", "POMO"):
            import policy_v2
            policy_v2.parent.ROOT = WORKSPACE / "restored"
        neural = load("trained_native", WORKSPACE / "trained_native.py")
        binding = json.loads((WORKSPACE / "bindings.json").read_text())[method]
        policy, rollout = neural.load_policy(method, binding, WORKSPACE)
        kwargs = {"checkpoint": binding["checkpoint"]}
    elif method in RECENT:
        sys.path.insert(0, str(ASSETS))
        os.environ["RECENT5_ASSETS"] = str(ASSETS)
        if method in ("MVMoE", "RRNCO"):
            import other_methods as adapter
        elif method in ("RouteFinder", "CaDA"):
            import neural_methods as adapter
        else:
            import recent_or as adapter
        policy = adapter.prepare("PyVRP" if method=="PyVRP_legacy" else method, WORKSPACE)
    prep_seconds = perf_counter() - setup
    with restricted_scope(Scope("final-external", frozenset({(0, "development", row["case"])}),
                           frozenset({"initialize", "infer", "search"}))):
        start = perf_counter()
        task = ProjectionTask(row)
        task.initial = lambda: nearest(task)
        task.identity = lambda: {k: row[k] for k in ("case", "source", "N", "mother")}
        clock = SearchClock(task, cap)
        clock.start, clock.deadline = start, start + cap
        context = nullcontext()
        if method in CLASSICAL:
            import timed_search
            context = patch.object(timed_search, "SearchClock", lambda *args, **kwargs: clock)
        with context:
            if method in CLASSICAL:
                result = classical_search(task, "alns" if method=="ALNS_legacy" else "vns", seconds=cap,
                                          iterations=1_000_000, seed=SEED)
                if result.get("failure"):
                    raise RuntimeError(result["failure"])
            elif method in TRAINED:
                neural.neural(policy, rollout, task, clock)
            else:
                clock.initialize()
                adapter.search(policy, task, clock, SEED)
        wall = perf_counter()-start
        history = [dict(U=e["score"]["net_benefit_U"], elapsed_s=e["elapsed_s"], routes=e["routes"])
                   for e in clock.events if e["elapsed_s"] <= cap]
        trial.replay(row, history, cap)
        score = task.evaluate(history[-1]["routes"], audit=True) if history else None
        route_metrics = {}
        if history:
            routes = [task.route(tuple(r)) for r in history[-1]["routes"]]
            stops = [s for route in routes for s in route.stops]
            weights = np.asarray([row["nodes"][s["customer"]][3] for s in stops])
            quality = np.asarray([s["quality"] for s in stops])
            km = sum(r.distance for r in routes)
            route_metrics = dict(km=km, vehicles=len(routes), waiting_min=sum(s["wait"] for s in stops),
                drive_min=km/task.c["routing"]["speed_km_per_min"],route_min=sum(r.returned-r.departure for r in routes),
                mean_load=weights.sum()/(len(routes)*task.c["routing"]["capacity_kg"]),
                weighted_quality=float(np.average(quality, weights=weights)), min_quality=float(quality.min()))
    result = dict(history=history, terminal_score=score, terminal_U=history[-1]["U"] if history else None,
                  case=row["case"], group=row["group"], family=row.get("family"), N=100, arm=method, seed=SEED,
                  cpu=min(os.sched_getaffinity(0)), wall_s=wall, setup_s=prep_seconds, budget_s=cap,route_metrics=route_metrics,
                  status="FEASIBLE" if score else "NO_FEASIBLE_INCUMBENT", **kwargs)
    if method == "PyVRP_legacy":
        result["version"] = metadata.version("pyvrp")
    trial.write_result(dest, result)
    print(method, row["case"], result["status"], result["terminal_U"], flush=True)


def main():
    p=argparse.ArgumentParser(description=__doc__)
    p.add_argument("method", choices=METHODS)
    p.add_argument("case")
    p.add_argument("budget",type=float,choices=(8,60))
    p.add_argument("output",type=Path)
    a=p.parse_args()
    row=next(r for r in json.loads((HERE/"panel.json").read_text()) if r["case"]==a.case and r["N"]==100)
    run_one(a.method,row,a.budget,a.output)


if __name__=="__main__":
    main()
