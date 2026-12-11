"""Replay certified route partitions and independently solve the registered small prefixes."""
import argparse
import ctypes
import json
from pathlib import Path
import sys
from time import perf_counter

import numpy as np


HERE = Path(__file__).resolve().parent
PREVIOUS = HERE.parent / "round165"
ATHENS = HERE.parent / "round166_athens"
sys.path.insert(0, str(ATHENS))
from benchmark import AthensTask, load, read_day, road, row_for, solve, trial
from native_size import ProjectionTask, specialize
from profit_core import load_config, load_original


def panels():
    cfg = load_config()
    for name in ("c101", "r201"):
        row = dict(case=name, source="Solomon", mother=name, N=100,
                   config=cfg, nodes=load_original(name, cfg)["nodes"],
                   condition=dict(profile="main_Product1", minimum_quality=.8, value_multiplier=1))
        yield row, None
    rows = json.loads((PREVIOUS / "fresh/panel.json").read_text(encoding="utf-8"))
    yield next(row for row in rows if row["N"] == 100 and "n1654" in row["case"]), None
    orders, arrays = read_day(9)
    yield row_for(9, 4, orders), arrays


def small_task(row, arrays, n, started, seconds):
    row = dict(row, case=f"{row['case']}_first{n}", N=n, nodes=row["nodes"][:n + 1])
    if arrays is None:
        row["K"] = n
        geometry = ProjectionTask(row)
        km = np.asarray(geometry.ins["distance"])
        minutes = km / geometry.c["routing"]["speed_km_per_min"]
        row["volume"] = [0.] * (n + 1)
    else:
        minutes = arrays["mostlikely"][:n + 1, :n + 1]
        km = arrays["distance_matrix"][:n + 1, :n + 1]
        row["volume"] = row["volume"][:n + 1]
    return AthensTask(row, np.ascontiguousarray(minutes), np.ascontiguousarray(km), load(n), started, seconds)


def exact(task, seconds):
    lib = ctypes.CDLL(str(HERE / ("exact.dll" if sys.platform == "win32" else "exact.so")))
    method = lib.certify
    method.argtypes = [ctypes.c_int, ctypes.c_int, *([trial.F64] * 4), ctypes.c_double, trial.I32,
                       ctypes.POINTER(ctypes.c_double), ctypes.POINTER(ctypes.c_longlong)]
    method.restype = ctypes.c_int
    n = task.row["N"]
    nodes = np.column_stack((task.nodes[:, 3], task.volumes, task.nodes[:, 4:7]))
    parameters = np.array([task.params[6], task.params[4], task.params[5], task.params[3], task.params[1],
                           task.params[2], task.volume_limit])
    output = np.full(2 * n + 1, -1, np.int32)
    loss, visits = ctypes.c_double(), ctypes.c_longlong()
    started = perf_counter()
    status = method(n, task.row["K"], np.ascontiguousarray(nodes), task.geometry, task.minutes,
                    parameters, seconds, output, ctypes.byref(loss), ctypes.byref(visits))
    elapsed = perf_counter() - started
    if status != 1:
        if status == -1:
            return dict(status="PROVED_INFEASIBLE", elapsed_s=elapsed, prefixes=visits.value)
        # Nonnegative costs give a universal upper bound. The assignment relaxation uses triangle inequality.
        if task.row["source"] == "Athens_3PL":
            from scipy.optimize import linear_sum_assignment
            from scipy.sparse.csgraph import floyd_warshall
            # A path cover on at most K depot copies relaxes route connectivity and scheduling.
            ids=np.r_[np.arange(1,n+1),np.zeros(task.row["K"],dtype=int)]
            cost=(task.params[4]*task.geometry + task.params[5]*task.minutes)[np.ix_(ids,ids)]
            cost[np.arange(n),np.arange(n)]=np.inf
            r,c=linear_sum_assignment(cost)
            shortest=floyd_warshall(np.ma.masked_array(task.minutes,mask=np.eye(n+1,dtype=bool)))
            service=task.nodes[1:,6]
            age_loss=task.params[3]*task.params[1]*np.dot(task.nodes[1:,3],shortest[0,1:]+service)
            upper=task.nominal-(cost[r,c].sum()+task.params[5]*service.sum()+age_loss)+1e-6
        else:
            bound = solve.load_module("projection_assignment_bound", PREVIOUS / "bounds/calculate.py")
            upper = bound.certify(task.row)[0]["benefit_upper_U"]
        return dict(status="TIME_LIMIT", elapsed_s=elapsed, prefixes=visits.value, upper_U=upper)
    routes = trial.unpacked(np.r_[output[:np.flatnonzero(output == -1)[0] - 1], np.int32(-1)])
    value = task.evaluate(routes, audit=True)["net_benefit_U"]
    if abs(value - (task.nominal - loss.value)) > 1e-6:
        raise ValueError("Route partition objective disagrees with the strict evaluator")
    return dict(status="PROVED_OPTIMAL", elapsed_s=elapsed, prefixes=visits.value,
                upper_U=value, lower_U=value, routes=routes)


def heuristic(task, seed, seconds):
    geometric = road.nearest(task)
    economic, _ = trial.economic(task, task.distance)
    valued = [(task.evaluate(f, audit=True)["net_benefit_U"], f) for f in (geometric, economic)]
    allowed = [(u, f) for u, f in valued if len(f) <= task.row["K"]]
    ops = road.FleetOperators(task)
    if allowed:
        u, first = max(allowed)
    else:
        first = min((f for _, f in valued), key=len)
        first, _ = road.recover_vehicle_limit(task, ops, first, task.started + seconds, seed)
        u = task.evaluate(first, audit=True)["net_benefit_U"]
    if len(first) <= task.row["K"] and perf_counter() - task.started < seconds:
        improve = specialize(trial.improve, [("width = 16", "width = min(16, n-1)")],
                             trial.improve.__globals__.copy())
        task.search_active = True
        history = [dict(routes=first, U=u, elapsed_s=perf_counter()-task.started)]
        improve(task, task.distance, ops, history, seed, task.started, seconds)
    return task.accepted[-1] if task.accepted else None


def audit_source(task, matrices, result):
    if matrices is None:
        reference=ProjectionTask(task.row)
        replay=lambda routes:reference.evaluate(routes,audit=True)["net_benefit_U"]
    else:
        source=solve.load_module("athens_source_check", ATHENS/"report.py").AuditDay(9)
        n=task.row["N"]
        source.ids=source.ids[:n]
        source.kg=source.kg[:n+1]
        replay=lambda routes:source.fleet("mostlikely",task.row["K"],routes)["U"]
    if result.get("routes") and abs(replay(result["routes"])-result["upper_U"])>1e-6:
        raise ValueError("The original-source audit disagrees with the exact certificate")
    end=result.get("V2")
    if end and abs(replay(end["routes"])-end["U"])>1e-6:
        raise ValueError("The original-source audit disagrees with the V2 endpoint")


def run(n, cpu, seconds, probe):
    folder = HERE / ("tiny_validation" if probe else "small_exact")
    folder.mkdir(exist_ok=True)
    with solve.on_cpu(cpu):
        for row, matrices in panels():
            task = small_task(row, matrices, n, perf_counter(), 0.)
            path=folder/f"{task.row['case']}.json"
            if path.exists() and not probe:
                continue
            result = exact(task, 25.)
            if probe:
                from itertools import permutations
                best = [-np.inf]*(1<<n)
                best[0]=0.
                for k in range(1, n+1):
                    for order in permutations(range(1,n+1), k):
                        value=task.route(order)
                        if value.feasible:
                            mask=sum(1<<(i-1) for i in order)
                            best[mask]=max(best[mask],value.net_benefit)
                base=[0.] + [-np.inf]*((1<<n)-1)
                for _ in range(task.row["K"]):
                    table=base.copy()
                    for mask in range(1,1<<n):
                        first=mask&-mask
                        sel=mask
                        while sel:
                            if sel&first:
                                table[mask]=max(table[mask],best[sel]+base[mask^sel])
                            sel=(sel-1)&mask
                    base=table
                if result["status"]!="PROVED_OPTIMAL" or abs(result["upper_U"]-base[-1])>1e-6:
                    raise ValueError("Independent permutation oracle differs")
            else:
                task = small_task(row, matrices, n, perf_counter(), seconds)
                missing=[i for i in range(1,n+1) if not task.route((i,)).feasible]
                end=heuristic(task,74401,seconds) if not missing and result["status"]!="PROVED_INFEASIBLE" else None
                result.update(V2=end, budget_s=seconds, constructor_ineligible_clients=missing)
                if end is not None:
                    result.setdefault("lower_U", end["U"])
                    if result["upper_U"] < end["U"] - 1e-6:
                        raise ValueError("Heuristic violates the valid upper bound")
            audit_source(task,matrices,result)
            result.update(case=task.row["case"],source=row["source"], n=n, nominal_U=task.nominal)
            path.write_text(json.dumps(result, indent=2), encoding="utf-8")
            print(task.row["case"], result["status"], result.get("upper_U"), result.get("V2",{}).get("U") if result.get("V2") else None, flush=True)


if __name__ == "__main__":
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument("n", type=int, choices=[7,10,15,20])
    parser.add_argument("--cpu", type=int, default=0)
    parser.add_argument("--seconds", type=float, default=60.)
    args = parser.parse_args()
    run(args.n,args.cpu,args.seconds,args.n==7)
