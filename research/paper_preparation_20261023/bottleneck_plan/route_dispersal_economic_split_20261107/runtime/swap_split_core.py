"""One endpoint-adjacent swap per directed segment of canonical economic Split."""
from __future__ import annotations

import math

from split_core import (EPS, Partition, concatenate, dag_partition,
                        enumerate_arcs)


def mileage(route, distance):
    depot = float(distance[0][route[0]]) + float(distance[route[-1]][0])
    internal = math.fsum(float(distance[a][b]) for a, b in zip(route, route[1:]))
    return depot, depot + internal


def solution_mileage(routes, distance, expected_total):
    depot = internal = 0.0
    for route in routes:
        d, total = mileage(tuple(route), distance)
        depot += d
        internal += total - d
    if not math.isclose(depot + internal, expected_total, rel_tol=0, abs_tol=1e-7):
        raise ValueError('directed mileage differs from strict complete solution')
    return dict(roundtrip_depot_km=depot, customer_internal_km=internal,
                total_km=depot + internal)


def select_swap(segment, distance):
    """Use distance only to select one strict-oracle candidate, with fixed ties."""
    segment = tuple(segment)
    if len(segment) < 3:
        return None
    base_depot, base_total = mileage(segment, distance)
    candidates = []
    first = (segment[1], segment[0], *segment[2:])
    last = (*segment[:-2], segment[-1], segment[-2])
    for end, route in (("first", first), ("last", last)):
        depot, total = mileage(route, distance)
        if depot < base_depot and total <= base_total:
            candidates.append((-(base_depot - depot), total, 0 if end == "first" else 1,
                               route, end, base_depot - depot))
    if not candidates:
        return None
    _, _, _, route, end, saving = min(candidates)
    return dict(route=route, end=end, depot_saving_km=saving)


def _original_bounds(permutation, bounds):
    if bounds is not None:
        bounds.validate(permutation)


def joint_split(routes, provider, *, expected, budget, work, bounds, distance):
    ordered, permutation, cuts = concatenate(routes, "S_C", expected=expected, budget=budget)
    _original_bounds(permutation, bounds)
    n = len(permutation)
    original, best, actual = {}, {}, {}
    metrics = dict(preselected=0, variant_feasible=0, variant_better=0,
                   original_infeasible_variant_feasible=0, variant_oracle_seconds=0.0)
    for i in range(n):
        demand = service = 0.0
        for j in range(i + 1, n + 1):
            budget.check()
            segment = tuple(permutation[i:j])
            if bounds is not None:
                customer = permutation[j - 1]
                demand += bounds.demands[customer]
                service += bounds.services[customer]
                if demand > math.nextafter(bounds.capacity + bounds.eps, math.inf):
                    work.capacity_pruned_segments += n - j + 1
                    break
                if service > bounds.maximum_age:
                    work.quality_pruned_segments += n - j + 1
                    break
            value = provider(i, j, segment)
            if value is not None:
                original[i, j] = value
                best[i, j], actual[i, j] = value, segment
            choice = select_swap(segment, distance)
            if choice is None:
                continue
            metrics["preselected"] += 1
            started = budget.now()
            variant = provider(i, j, choice["route"])
            metrics["variant_oracle_seconds"] += budget.now() - started
            if variant is None:
                continue
            metrics["variant_feasible"] += 1
            if value is None:
                metrics["original_infeasible_variant_feasible"] += 1
            if value is None or variant > value + EPS:
                metrics["variant_better"] += 1
                best[i, j], actual[i, j] = variant, choice["route"]
    canonical = dag_partition(permutation, original, cuts, budget=budget, work=work)
    selected = dag_partition(permutation, best, cuts, budget=budget, work=work)
    returned, previous = [], 0
    for end in selected.cuts:
        returned.append(actual[previous, end])
        previous = end
    selected = Partition(tuple(returned), selected.cuts, selected.value,
                         selected.original_value, selected.arcs)
    metrics.update(canonical_cuts=list(canonical.cuts), selected_cuts=list(selected.cuts),
                   changed_boundaries=len(set(canonical.cuts[:-1]) ^ set(selected.cuts[:-1])),
                   selected_swaps=sum(tuple(permutation[i:j]) != actual[i, j]
                                      for i, j in zip((0, *selected.cuts[:-1]), selected.cuts)),
                   selected_swap_routes=[list(actual[i, j]) for i, j in
                                         zip((0, *selected.cuts[:-1]), selected.cuts)
                                         if tuple(permutation[i:j]) != actual[i, j]],
                   input_original_U=canonical.original_value,
                   canonical_U=canonical.value)
    return ordered, permutation, selected, metrics


def after_split(routes, provider, *, expected, budget, work, bounds, distance):
    ordered, permutation, cuts = concatenate(routes, "S_C", expected=expected, budget=budget)
    original = enumerate_arcs(permutation, provider, budget=budget, bounds=bounds, work=work)
    canonical = dag_partition(permutation, original, cuts, budget=budget, work=work)
    selected = []
    values = []
    metrics = dict(preselected=0, variant_feasible=0, variant_better=0,
                   original_infeasible_variant_feasible=0, variant_oracle_seconds=0.0)
    previous = 0
    for end in canonical.cuts:
        budget.check()
        segment = tuple(permutation[previous:end])
        original_value = original[previous, end]
        route, value = segment, original_value
        choice = select_swap(segment, distance)
        if choice is not None:
            metrics["preselected"] += 1
            started = budget.now()
            variant = provider(previous, end, choice["route"])
            metrics["variant_oracle_seconds"] += budget.now() - started
            if variant is not None:
                metrics["variant_feasible"] += 1
                if variant > original_value + EPS:
                    metrics["variant_better"] += 1
                    route, value = choice["route"], variant
        selected.append(route)
        values.append(value)
        previous = end
    result = Partition(tuple(selected), canonical.cuts, math.fsum(values),
                       canonical.original_value, canonical.arcs)
    metrics.update(canonical_cuts=list(canonical.cuts), selected_cuts=list(result.cuts),
                   changed_boundaries=0,
                   selected_swaps=sum(tuple(permutation[i:j]) != route
                                      for i, j, route in zip((0, *result.cuts[:-1]),
                                                             result.cuts, result.routes)),
                   selected_swap_routes=[list(route) for i, j, route in
                                         zip((0, *result.cuts[:-1]), result.cuts, result.routes)
                                         if tuple(permutation[i:j]) != route],
                   input_original_U=canonical.original_value,
                   canonical_U=canonical.value)
    return ordered, permutation, result, metrics
