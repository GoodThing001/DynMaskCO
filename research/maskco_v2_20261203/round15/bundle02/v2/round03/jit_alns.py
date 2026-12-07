"""Run the pinned full-objective ALNS with JIT pricing of every eligible insertion."""

from contextlib import contextmanager
import math
import os
from pathlib import Path
import sys
from time import perf_counter, process_time
from unittest.mock import patch

for _name in ("OMP_NUM_THREADS", "OPENBLAS_NUM_THREADS", "MKL_NUM_THREADS"):
    os.environ[_name] = "1"

import numpy as np
from numba import njit

HERE = Path(__file__).resolve().parent
sys.path.insert(0, str(HERE.parent / "data"))
from admission_dev import FreightDevTask, development_entries
from experiment_scope import Scope, restricted_scope
from publication_model_v1 import EPS
import profit_search
import timed_search

sys.path.insert(0, str(HERE.parents[2] / "research/paper_preparation_20261023/bottleneck_plan/supplementary_20261127"))
from p7_native import configured_search


METHOD = "ALNS_JIT_V2"
COOLING = 0.995
REMOVE_COUNT = 10


@njit
def _route_value(nodes, distances, params, route, count):
    """Canonical latest departure, waiting, full objective and hard constraints."""
    speed, rate, minimum, price, distance_price, cold_price, capacity = params
    demand = 0.0
    for pos in range(count):
        demand += nodes[route[pos], 3]
    if demand > capacity + EPS:
        return -np.inf

    prefix = 0.0
    previous = 0
    latest = nodes[0, 5]
    for pos in range(count):
        node = route[pos]
        prefix += distances[previous, node] / speed
        latest = min(latest, nodes[node, 5] - prefix)
        prefix += nodes[node, 6]
        previous = node
    latest = min(latest, nodes[0, 5] - prefix - distances[previous, 0] / speed)
    if latest < nodes[0, 4] - EPS:
        return -np.inf

    previous = 0
    elapsed, length, revenue = latest, 0.0, 0.0
    for pos in range(count):
        node = route[pos]
        arc = distances[previous, node]
        length += arc
        service = max(elapsed + arc / speed, nodes[node, 4])
        if service > nodes[node, 5] + EPS:
            return -np.inf
        elapsed = service + nodes[node, 6]
        quality = 1.0 - rate * (elapsed - latest)
        if quality < minimum - EPS:
            return -np.inf
        revenue += price * nodes[node, 3] * quality
        previous = node
    returning = distances[previous, 0]
    length += returning
    elapsed += returning / speed
    if elapsed > nodes[0, 5] + EPS:
        return -np.inf
    cold = cold_price * (elapsed - latest)
    return revenue - length * distance_price - cold


@njit
def _enumerate(nodes, distances, params, routes, offsets, customer, gains, rids, positions):
    pending = np.empty(len(routes) + 1, dtype=np.int32)
    count = ranked_positions = requests = 0
    for rid in range(len(offsets) - 1):
        start, end = offsets[rid], offsets[rid + 1]
        old = routes[start:end]
        size = end - start
        mass = 0.0
        for pos in range(size):
            mass += nodes[old[pos], 3]
        if mass + nodes[customer, 3] > params[6]:
            continue
        before = _route_value(nodes, distances, params, old, size)
        requests += 1
        ranked_positions += size + 1
        for pos in range(size + 1):
            pending[:pos] = old[:pos]
            pending[pos] = customer
            pending[pos + 1:size + 1] = old[pos:]
            after = _route_value(nodes, distances, params, pending, size + 1)
            requests += 1
            if not np.isfinite(after):
                continue
            if not np.isfinite(before):
                return -1, ranked_positions, requests
            rids[count], positions[count], gains[count] = rid, pos, after - before
            count += 1

    pending[0] = customer
    single = _route_value(nodes, distances, params, pending, 1)
    requests += 1
    if np.isfinite(single) and len(offsets) - 1 < len(nodes) - 1:
        rids[count], positions[count], gains[count] = len(offsets) - 1, 0, single
        count += 1
    return count, ranked_positions, requests


class JitOptions:
    def __init__(self, task):
        self.task = task
        self.nodes = np.ascontiguousarray(task.ins["nodes"], dtype=np.float64)
        self.distances = np.ascontiguousarray(task.ins["distance"], dtype=np.float64)
        routing, money = task.c["routing"], task.c["money"]
        model = task.model
        self.params = np.array((routing["speed_km_per_min"], model.rate, model.minimum, model.price,
                                money["distance_U_per_km"], model.cold, routing["capacity_kg"]))
        self.calls = self.route_requests = 0

    def __call__(self, task, routes, customer, heatmap=None, topk=8, *,
                 deadline=math.inf, stats=None, fallback=True):
        if task is not self.task or heatmap is not None:
            raise ValueError("JIT insertion expects its bound task without a heatmap")
        profit_search.check_time(deadline)
        packed = np.fromiter((node for route in routes for node in route), dtype=np.int32)
        offsets = np.empty(len(routes) + 1, dtype=np.int32)
        offsets[0] = 0
        np.cumsum([len(route) for route in routes], dtype=np.int32, out=offsets[1:])
        buffer_size = len(packed) + len(routes) + 1
        values = np.empty(buffer_size)
        rids = np.empty(buffer_size, dtype=np.int32)
        positions = np.empty(buffer_size, dtype=np.int32)
        count, inspected, requests = _enumerate(self.nodes, self.distances, self.params, packed, offsets,
                                               customer, values, rids, positions)
        self.calls += 1
        self.route_requests += requests
        if count < 0:
            raise ValueError("Strict insertion requires a feasible partial route")
        if stats is not None:
            stats["ranked_positions"] = stats.get("ranked_positions", 0) + inspected
            stats["exact_positions"] = stats.get("exact_positions", 0) + inspected
        profit_search.check_time(deadline)
        choices = []
        for index in range(count):
            rid, pos = int(rids[index]), int(positions[index])
            new = ((customer,) if rid == len(routes) else routes[rid][:pos] + (customer,) + routes[rid][pos:])
            choices.append((float(values[index]), rid, pos, new))
        choices.sort(key=lambda choice: (-choice[0], choice[1], choice[2]))
        return choices


@contextmanager
def search_scope(case):
    if case not in development_entries():
        raise ValueError("ALNS control expects a registered VRPPDL development day")
    scope = Scope("maskco_v2_alns_development", frozenset({(0, "development", case)}),
                  frozenset({"search", "initialize"}))
    with restricted_scope(scope):
        yield


def load_pinned_alns():
    path = profit_search.EXTENSION_ROOT / "comparisons/static_coldchain/upstream/ALNS"
    sys.path.insert(0, str(path))
    import alns
    from alns.accept import SimulatedAnnealing
    from alns.select import RouletteWheel
    if not Path(alns.__file__).resolve().is_relative_to(path.resolve()):
        raise ValueError("Expected the pinned original ALNS library")


def solve(case, initial, seconds, seed):
    """Use the admitted common start and retain only audited, in-budget states."""
    with search_scope(case):
        task = FreightDevTask(case)
        if task.initial() != initial:
            raise ValueError("ALNS common start differs from the registered initializer")
        started = perf_counter()
        load_pinned_alns()
        insertion = JitOptions(task)
        insertion(task, ((2,),), 1)
        insertion.calls = insertion.route_requests = 0
        configured = configured_search(profit_search.alns_search, COOLING)
        setup_s = perf_counter() - started

        def search(task, **kwargs):
            return configured(task, remove_count=REMOVE_COUNT, **kwargs)

        task.route.cache_clear()
        cpu_started = process_time()
        with patch.object(task, "initial", lambda: initial), \
                patch.object(profit_search, "alns_search", search), \
                patch.object(profit_search, "insertion_options", insertion):
            row = timed_search.classical_search(task, "alns", seconds=seconds, iterations=1000000, seed=seed)
        if row["failure"] or not row["selected_incumbent_in_budget"]:
            raise ValueError(f"JIT ALNS has no valid online result for {case}: {row['failure']}")
        selected = row["history"][-1]
        return dict(row, method=METHOD, case=case, seed=seed, selected_s=selected["elapsed_s"],
                    initial_routes=initial, initial_U=row["initial"]["net_benefit_U"],
                    U=row["final"]["net_benefit_U"], setup_s=setup_s, cpu_s=process_time() - cpu_started,
                    cooling=COOLING, remove_count=REMOVE_COUNT,
                    jit_insertion_calls=insertion.calls, jit_route_requests=insertion.route_requests)
