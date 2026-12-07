"""Test exact economic recutting after two-route fragment exchanges at frozen ALNS endpoints."""

import argparse
from collections import Counter
from itertools import combinations
import json
from math import fsum
from pathlib import Path
import sys
from time import perf_counter

from alns_incumbent_diagnostic import CONTROL, FreightDevTask, TOLERANCE_U, audit_delta, np, psutil, read

HERE = Path(__file__).resolve().parent
sys.path.insert(0, str(HERE.parent / "round02"))
from incremental_split import split
from vector_features import prepare_features

MAX_PAIRS = 8
MAX_FRAGMENT = 3
POOL = 32
NEAREST = 16
SEED_BASE = 72325


def write(path, content):
    path.write_text(json.dumps(content, indent=2, allow_nan=False) + "\n", encoding="utf-8")


def boundaries(route):
    for start in range(len(route)):
        for stop in range(start + 1, min(len(route), start + MAX_FRAGMENT) + 1):
            if start == 0 and stop == len(route):
                kind = "entire"
            elif start == 0:
                kind = "prefix"
            elif stop == len(route):
                kind = "suffix"
            else:
                kind = "internal"
            yield start, stop, kind


def route_pairs(routes, distance):
    return sorted((min(distance[i][j] for i in routes[left] for j in routes[right]), left, right)
                  for left, right in combinations(range(len(routes)), 2))[:MAX_PAIRS]


def path_length(order, distance):
    return distance[0][order[0]] + distance[order[-1]][0] + fsum(
        distance[first][second] for first, second in zip(order, order[1:])
    )


def candidate_pool(left, right, distance, seed):
    base = left + right
    length = path_length(base, distance)
    unique = {}
    for a, b, left_kind in boundaries(left):
        for c, d, right_kind in boundaries(right):
            first, second = left[a:b], right[c:d]
            order = left[:a] + second + left[b:] + right[:c] + first + right[d:]
            if order == base or order in unique:
                continue
            unique[order] = {"left_cut": (a, b), "right_cut": (c, d),
                             "left_type": left_kind, "right_type": right_kind,
                             "distance_delta_giant_tour_km": path_length(order, distance) - length,
                             "order": order}
    ranked = sorted(unique.values(), key=lambda row: (row["distance_delta_giant_tour_km"], row["order"]))
    selected = [(row, "distance") for row in ranked[:NEAREST]]
    remaining = ranked[NEAREST:]
    rng = np.random.default_rng(seed)
    selected.extend((remaining[int(index)], "random")
                    for index in rng.choice(len(remaining), min(POOL - NEAREST, len(remaining)), replace=False))
    return base, selected, len(unique)


def exact_pair(task, fleet, left, right, order, fixed_value):
    value, local_routes = split(task, order)
    if tuple(customer for route in local_routes for customer in route) != order:
        raise ValueError("Exact Split changed the directed paired customer sequence")
    whole = fleet[:left] + local_routes + tuple(route for i, route in enumerate(fleet[left + 1:], left + 1)
                                               if i != right)
    checked = task.evaluate(whole, audit=True)
    error = abs(checked["net_benefit_U"] - fsum((fixed_value, value)))
    if error > TOLERANCE_U:
        raise ValueError("Exact pair Split disagrees with the independent full-fleet audit")
    return checked, local_routes, error


def original_route_context(task, route, cut):
    start, stop = cut
    totals = task.route(route)
    nodes = task.ins["nodes"]
    return {
        "route_mass_kg": fsum(nodes[i][3] for i in route),
        "fragment_mass_kg": fsum(nodes[i][3] for i in route[start:stop]),
        "minimum_route_quality": totals.min_quality,
        "suffix_weighted_age_kg_min": fsum(nodes[i][3] * (row["completion"] - totals.departure)
                                           for i, row in zip(route[stop:], totals.stops[stop:])),
        "suffix_waiting_min": fsum(row["wait"] for row in totals.stops[stop:]),
        "minimum_suffix_start_slack_min": min(
            (nodes[i][5] - row["start"] for i, row in zip(route[stop:], totals.stops[stop:])), default=None),
    }


def evaluate_pair(task, fleet, parent, left, right, proximity, seed):
    a, b = fleet[left], fleet[right]
    base, candidates, universe = candidate_pool(a, b, task.ins["distance"], seed)
    fixed_value = fsum(task.route(route).net_benefit for i, route in enumerate(fleet) if i not in (left, right))
    reference, reference_routes, error = exact_pair(task, fleet, left, right, base, fixed_value)
    difference = audit_delta(task, parent, reference)
    if difference["U"] < -TOLERANCE_U:
        raise ValueError("Unedited exact pair recut falls below the parent incumbent")
    features = prepare_features(task, base)
    rows = []
    for candidate, selection in candidates:
        order = candidate["order"]
        outcome, local_routes, actual_error = exact_pair(task, fleet, left, right, order, fixed_value)
        error = max(error, actual_error)
        da, db = candidate["left_cut"], candidate["right_cut"]
        distance, economy, directional = features(order)
        candidate.update(
            selection=selection,
            left_ids=a[slice(*da)], right_ids=b[slice(*db)],
            left_original_source_ids=[task.source_node_ids[i] for i in a[slice(*da)]],
            right_original_source_ids=[task.source_node_ids[i] for i in b[slice(*db)]],
            left_context=original_route_context(task, a, da), right_context=original_route_context(task, b, db),
            features={"distance_U": distance, "economy_U": economy, "directions": directional},
            score=outcome, local_routes=local_routes,
            versus_parent=audit_delta(task, parent, outcome),
            versus_unedited_split=audit_delta(task, reference, outcome),
            audit_error_U=actual_error,
        )
        rows.append(candidate)
    return {
        "route_indices_zero_based": (left, right), "original_routes": (a, b), "minimum_pair_distance_km": proximity,
        "seed": seed, "candidate_universe": universe, "candidates": rows, "reference_routes": reference_routes,
        "reference_score": reference, "reference_lift": difference,
        "maximum_dp_audit_error_U": error, "exact_split_calls": len(rows) + 1,
    }


def evaluate_case(case, index):
    source = CONTROL / f"{case}.json"
    control = read(source)
    task = FreightDevTask(case)
    if task.identity() != control["task"] or control["case"] != case or control["method"] != "ALNS_JIT_V2" or (
        control["seed"] != 72318 or control["timing"]["budget_s"] != 60 or control["selected_s"] > 60
        or not control["selected_incumbent_in_budget"] or not control["fresh_audit"]["final"]["independently_audited"]
    ):
        raise ValueError("Expected the completed frozen ALNS control")
    fleet = tuple(tuple(route) for route in control["routes"])
    parent = task.evaluate(fleet, audit=True)
    if abs(parent["net_benefit_U"] - control["U"]) > TOLERANCE_U:
        raise ValueError("Frozen endpoint objective differs from the strict evaluator")
    try:
        contexts = [evaluate_pair(task, fleet, parent, left, right, proximity, SEED_BASE + index + pair_index)
                    for pair_index, (proximity, left, right) in enumerate(route_pairs(fleet, task.ins["distance"]))]
    finally:
        task.route.cache_clear()
    candidates = [candidate for context in contexts for candidate in context["candidates"]]
    best = max(candidates, key=lambda row: row["versus_parent"]["U"], default=None)
    parent_gain = max((c["versus_parent"]["U"] for c in candidates), default=0.0)
    reference_gain = max((x["reference_lift"]["U"] for x in contexts), default=0.0)
    real_gain = max(parent_gain, reference_gain, 0.0)
    return {
        "case": case, "identity": task.identity(), "country": case.split("_")[1].upper(),
        "source": source.relative_to(HERE.parent).as_posix(), "parent_score": parent,
        "parent_routes": fleet, "contexts": contexts, "best_edited_candidate": best,
        "exact_split_calls": sum(context["exact_split_calls"] for context in contexts),
        "max_audit_error_U": max((context["maximum_dp_audit_error_U"] for context in contexts), default=0.0),
        "candidate_rows": len(candidates), "pair_contexts": len(contexts),
        "positive_reference_contexts": sum(x["reference_lift"]["U"] > TOLERANCE_U for x in contexts),
        "positive_edited_contexts": sum(any(c["versus_unedited_split"]["U"] > TOLERANCE_U
                                            for c in x["candidates"]) for x in contexts),
        "positive_edited_candidates": sum(c["versus_unedited_split"]["U"] > TOLERANCE_U for c in candidates),
        "best_unedited_gain_over_parent_U": reference_gain,
        "best_gain_over_parent_U": real_gain,
        "edited_boundary_counts": Counter((c["left_type"] + "/" + c["right_type"]) for c in candidates),
    }


def main():
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument("--output", type=Path, required=True)
    args = parser.parse_args()
    psutil.Process().cpu_affinity([6])
    pilot = read(CONTROL / "plan.json")
    cases = pilot["cases"]
    if len(cases) != 4 or any(not (CONTROL / f"{case}.json").exists() for case in cases):
        raise ValueError("All four completed JIT ALNS endpoint files are required")
    args.output.mkdir(exist_ok=False)
    started = perf_counter()
    rows = {}
    for index, case in enumerate(cases):
        report = evaluate_case(case, index)
        write(args.output / f"{case}.json", report)
        rows[case] = {key: value for key, value in report.items() if key not in ("contexts", "parent_routes")}
        print(f"{case}: positive edit pools={report['positive_edited_contexts']}/{report['pair_contexts']}; "
              f"best gain={report['best_gain_over_parent_U']:.6f} U", flush=True)
    calls = sum(row["exact_split_calls"] for row in rows.values())
    limit = 4 * MAX_PAIRS * (POOL + 1)
    if calls > limit:
        raise ValueError("Exact Split calls exceed the registered diagnostic allocation")
    write(args.output / "summary.json", {
        "status": "COMPLETE", "logical_cpus": psutil.Process().cpu_affinity(), "role": "four previously scored development days",
        "exact_split_calls": calls, "exact_split_call_limit": limit,
        "candidate_rows": sum(row["candidate_rows"] for row in rows.values()),
        "pair_contexts": sum(row["pair_contexts"] for row in rows.values()),
        "positive_edited_contexts": sum(row["positive_edited_contexts"] for row in rows.values()),
        "positive_reference_contexts": sum(row["positive_reference_contexts"] for row in rows.values()),
        "max_audit_error_U": max(row["max_audit_error_U"] for row in rows.values()),
        "seed_formula": "72325 + fixed_case_index_zero_based + ordered_pair_index_zero_based",
        "elapsed_s": perf_counter() - started, "cases": rows,
    })


if __name__ == "__main__":
    main()
