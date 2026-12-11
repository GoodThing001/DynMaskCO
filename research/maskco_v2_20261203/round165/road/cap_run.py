"""Construct and improve a road-feasible fleet under the original vehicle limit."""
from concurrent.futures import ThreadPoolExecutor
import ctypes
import json
import os
from pathlib import Path
import subprocess
import sys
from time import perf_counter

import numpy as np

import run as baseline
from pricing import RoadTask, nearest

HERE = Path(__file__).resolve().parent


def capped_source(original=None):
    import trial
    if original is None:
        original = (HERE / "regret.cpp").read_text()
    function = original[original.index("EXPORTED int repair_exact_cached"):]
    return trial.replace(function, [
        ("int repair_exact_cached(", "int road_repair_limited("),
        ("int n,bool regret,", "int n,int vehicle_limit,bool regret,"),
        ("pair.push({regret?singleton[i].gain:e.value(Route{removed[i]}),int(routes.size()),0});",
         "if (int(routes.size()) < vehicle_limit) "
         "pair.push({regret?singleton[i].gain:e.value(Route{removed[i]}),int(routes.size()),0});"),
        ("if (pair.first.route<0) return -1;", "if (pair.first.route<0) return -2;"),
    ])


class FleetOperators(baseline.Operators):
    def __init__(self, task):
        super().__init__(task)
        self.limit = task.row["K"]
        self.no_slot = 0

    def insert_limited(self, nodes, params, partial, ids, count, limit, regret, seconds, output, stats):
        result = self.task.library.road_repair_limited(
            nodes, self.task.native_inputs, params, partial, ids, count, limit, regret, seconds, output, stats)
        if result == -2:
            self.no_slot += 1
            return 0
        return result

    def repair_exact_cached(self, nodes, distance, params, partial, ids, count, regret, seconds, output, stats):
        return self.insert_limited(nodes, params, partial, ids, count, self.limit, regret, seconds, output, stats)


class LimitedRoadTask(RoadTask):
    search_active = False
    enforce_search_limit = True
    max_search_vehicles = 0
    search_evaluations = 0
    excess_search_evaluations = 0

    def evaluate(self,routes,*,audit=False):
        if self.search_active:
            if len(routes)>self.row["K"]:
                self.excess_search_evaluations+=1
                if self.enforce_search_limit:
                    raise ValueError("Post-construction search exceeded the source fleet limit")
            self.max_search_vehicles=max(self.max_search_vehicles,len(routes))
            self.search_evaluations+=1
        return super().evaluate(routes,audit=audit)


def consolidate(task, operators, routes, cutoff):
    import trial
    n = task.row["N"]
    output, stats = np.empty(2*n+1, dtype=np.int32), np.zeros(2,dtype=np.int64)
    attempts = 0
    while len(routes) > operators.limit and perf_counter() < cutoff:
        for idx in sorted(range(len(routes)), key=lambda i: (len(routes[i]),i)):
            left = cutoff - perf_counter()
            if left <= .01:
                return routes, attempts
            ids = np.asarray(routes[idx], dtype=np.int32)
            partial = routes[:idx] + routes[idx+1:]
            attempts += 1
            result = operators.insert_limited(task.nodes, task.params, trial.packed(partial,n), ids, len(ids),
                                              len(partial), True, min(.5,left-.005), output, stats)
            if result:
                routes = trial.unpacked(output)
                if len(routes) != len(partial):
                    raise ValueError("Route elimination changed the intended number of vehicles")
                task.evaluate(routes,audit=True)
                break
        else:
            break
    return routes, attempts


def build_capped_routes(task, limit, rng, cutoff):
    """Insert tight-window orders into a fixed fleet, with one displaced stop allowed."""
    clock = task.minutes
    nodes = task.nodes
    n = task.row["N"]
    fleet = [()] * limit
    duties = [0.] * limit
    balance = rng.uniform(0., .25)
    jitter = max(1., np.median(clock[0,1:])) * rng.uniform(.5, 3.)
    priority = nodes[1:,5] - rng.uniform(0., 1.5)*clock[0,1:] + rng.uniform(0., jitter, n)

    def insert(stop):
        choices = []
        for i, route in enumerate(fleet):
            prev = 0
            for pos, nxt in enumerate((*route,0)):
                extra = clock[prev,stop] + clock[stop,nxt] - clock[prev,nxt]
                choices.append((extra + balance*duties[i], i, pos, extra))
                prev = nxt
        for _, i, pos, extra in sorted(choices):
            if perf_counter() >= cutoff:
                break
            route = fleet[i]
            candidate = route[:pos] + (stop,) + route[pos:]
            if task.route(candidate).feasible:
                fleet[i] = candidate
                duties[i] += extra + nodes[stop,6]
                return True
        return False

    for item in np.argsort(priority):
        stop = int(item)+1
        if perf_counter()>=cutoff:
            return None
        if insert(stop):
            continue
        # Move a blocker elsewhere when the next order has no feasible insertion.
        positions = [(i,j) for i,route in enumerate(fleet) for j in range(len(route))]
        rng.shuffle(positions)
        for i,j in positions:
            if perf_counter()>=cutoff:
                return None
            route = fleet[i]
            displaced = route[j]
            replacement = route[:j] + (stop,) + route[j+1:]
            if not task.route(replacement).feasible:
                continue
            old_duty = duties[i]
            prev = route[j-1] if j else 0
            nxt = route[j+1] if j+1<len(route) else 0
            duties[i] += (clock[prev,stop]+clock[stop,nxt]+nodes[stop,6]
                          -clock[prev,displaced]-clock[displaced,nxt]-nodes[displaced,6])
            fleet[i] = replacement
            if insert(displaced):
                break
            fleet[i], duties[i] = route, old_duty
        else:
            return None
    return tuple(route for route in fleet if route)


def recover_vehicle_limit(task, operators, routes, cutoff, seed, *, rebuild=True):
    """Remove one route at a time, allowing customers on the receiving routes to move."""
    import trial
    rng = np.random.default_rng(seed)
    n = task.row["N"]
    output = np.empty(2*n+1, dtype=np.int32)
    stats = np.zeros(2, dtype=np.int64)
    attempts = 0
    while len(routes) > operators.limit and cutoff - perf_counter() > .01:
        if rebuild and attempts % 4 == 0:
            attempts += 1
            candidate = build_capped_routes(task,operators.limit,rng,cutoff-.008)
            if candidate is not None and perf_counter() < cutoff:
                task.evaluate(candidate,audit=True)
                return candidate, attempts
            continue
        # A fixed receiving route may have no slot. Rebuild a different part of it on each try.
        donor = min(rng.choice(len(routes), size=min(3,len(routes)), replace=False),
                    key=lambda i: len(routes[i]))
        pending = list(routes[donor])
        partial = []
        fraction = rng.uniform(.10, .65)
        for i, route in enumerate(routes):
            if i == donor:
                continue
            keep = []
            for stop in route:
                if rng.random() < fraction:
                    pending.append(stop)
                else:
                    keep.append(stop)
            if keep:
                partial.append(tuple(keep))
        attempts += 1
        # With directed travel times, skipping a stop can make a partial route infeasible.
        if any(not task.route(r).feasible for r in partial):
            continue
        rng.shuffle(pending)
        left = cutoff - perf_counter() - .008
        if left <= 0:
            break
        result = operators.insert_limited(
            task.nodes, task.params, trial.packed(partial,n), np.asarray(pending,dtype=np.int32),
            len(pending), len(routes)-1, attempts % 2 == 1, left, output, stats)
        if result == 1 and perf_counter() < cutoff:
            candidate = trial.unpacked(output)
            task.evaluate(candidate,audit=True)
            routes = candidate
    return routes, attempts


def solve(row, minutes, lib, seed, cap, *, capped=True):
    import trial
    from native_size import specialize
    improve = trial.improve
    if row["N"] != 100:
        improve = specialize(improve, [
            ("ids = [anchor, *map(int, peers[anchor, :int(rng.integers(3, 10))])]",
             "ids = [anchor, *map(int, near[anchor][(near[anchor] != anchor) & (near[anchor] != 0)][:17])]")],
            improve.__globals__.copy())
    started = perf_counter()
    task = LimitedRoadTask(row,minutes,lib,started,cap)
    task.enforce_search_limit=capped
    operators = FleetOperators(task)
    constructions = []
    for name in ("nearest", "economic"):
        if name == "nearest":
            routes = nearest(task)
        else:
            routes, _ = trial.economic(task,task.distance)
        routes = tuple(tuple(r) for r in routes)
        score = task.evaluate(routes,audit=True)["net_benefit_U"]
        constructions.append((routes,dict(origin=name,U=score,vehicles=len(routes),elapsed_s=perf_counter()-started)))
    eligible = [x for x in constructions if len(x[0])<=operators.limit]
    if eligible:
        first, opening = max(eligible,key=lambda x:x[1]["U"])
    else:
        first, opening = min(constructions,key=lambda x:(len(x[0]),-x[1]["U"]))
    tries = 0
    if len(first) > operators.limit:
        first, tries = consolidate(task,operators,first,started+min(15,cap))
    recovery_attempts = 0
    if len(first) > operators.limit:
        first, recovery_attempts = recover_vehicle_limit(task,operators,first,started+cap,seed)
    initial = task.evaluate(first,audit=True)["net_benefit_U"]
    first_s = perf_counter() - started
    search = {}
    if first_s < cap and len(first) <= operators.limit:
        task.search_active=True
        history = [dict(routes=first,U=initial,elapsed_s=first_s,origin="selected_start")]
        search_ops=operators if capped else baseline.Operators(task)
        search = improve(task,task.distance,search_ops,history,seed,started,cap)
    return dict(**task.identity(),seed=seed,arm="K_V2" if capped else "dual_open",core=list(os.sched_getaffinity(0)),
                source_vehicle_limit=row["K"],cap_s=cap,wall_s=perf_counter()-started,
                construct_s=first_s,construct_vehicles=len(first),construct_U=initial,
                openings=[x[1] for x in constructions],opening_selected=opening["origin"],search=search |
                dict(consolidate_attempts=tries,recovery_attempts=recovery_attempts,no_feasible_slot=operators.no_slot,
                     max_search_vehicles=task.max_search_vehicles,search_evaluations=task.search_evaluations,
                     excess_search_evaluations=task.excess_search_evaluations),
                history=task.accepted,least_vehicles_state=task.least)


def blocks(mode):
    return baseline.blocks("pilot01" if mode == "cap_gate01" else "main01")


def lane(mode,index):
    import trial
    row,seed = blocks(mode)[index]
    lib = baseline.load_library(row["N"])
    args = list(lib.repair_exact_cached.argtypes)
    args.insert(6,ctypes.c_int)
    lib.road_repair_limited.argtypes = args
    lib.road_repair_limited.restype = ctypes.c_int
    trial.sized_evaluator(row["N"])
    with np.load(HERE/"minutes.npz") as inputs:
        minutes = inputs[row["case"]]
    if mode == "cap_gate01":
        gate = baseline.qualify(row,minutes,lib)
        (HERE/mode/f"{row['case']}.qualification.json").write_text(json.dumps(gate))
    raw = solve(row,minutes,lib,seed,30 if mode == "cap_gate01" else 60,capped=mode!="cap_ablation01")
    trial.write_result(HERE/mode/f"{row['case']}_{seed}_{raw['arm']}.json.gz",raw)
    print(row["case"],seed,raw["construct_vehicles"],row["K"],len(raw["history"]),flush=True)


def main(mode,cpus):
    baseline.compile_kernels(capped_source())
    output = HERE/mode
    output.mkdir()
    def worker(slot):
        for index in range(slot,len(blocks(mode)),len(cpus)):
            with (output/f"block{index:03}.log").open("x") as log:
                subprocess.run(["taskset","-c",str(cpus[slot]),sys.executable,"-B",str(Path(__file__).resolve()),
                                "lane",mode,str(index)],stdout=log,stderr=subprocess.STDOUT,check=True)
    with ThreadPoolExecutor(len(cpus)) as pool:
        list(pool.map(worker,range(len(cpus))))
    if len(list(output.glob("*.json.gz"))) != len(blocks(mode)):
        raise RuntimeError("Incomplete vehicle-capped benchmark")


if __name__ == "__main__":
    if sys.argv[1] == "lane":
        lane(sys.argv[2],int(sys.argv[3]))
    else:
        main(sys.argv[1],list(map(int,sys.argv[2:])))
