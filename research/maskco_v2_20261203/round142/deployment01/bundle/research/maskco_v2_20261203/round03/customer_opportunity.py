"""Expand fixed-state order proposals to directed cross-route customer moves."""

import argparse
import csv
from functools import partial
import json
from pathlib import Path
from statistics import fmean
from time import perf_counter

from neighborhood_opportunity import (
    HERE, METHODS, NEAR, POOL_SIZE, TOLERANCE, evaluate, freight_results, np,
    old_results, prepare_features, psutil, summarize,
)


CHUNK = 256


def customer_relocations(routes, distance):
    """Map distinct moved orders to their boundary distance change in km."""
    base = tuple(customer for route in routes for customer in route)
    owners = tuple(index for index, route in enumerate(routes) for _ in route)
    edged = (0, *base, 0)
    proposals = {}
    for source, customer in enumerate(base):
        left, right = edged[source], edged[source + 2]
        removed = distance[left][right] - distance[left][customer] - distance[customer][right]
        remainder = base[:source] + base[source + 1:]
        with_depot = (0, *remainder, 0)
        # Targets on either side of the same remaining boundary give one order.
        gaps = set()
        for target, owner in enumerate(owners):
            if owner != owners[source]:
                index = target - int(source < target)
                gaps.update((index, index + 1))
        gaps.discard(source)
        for gap in sorted(gaps):
            left, right = with_depot[gap:gap + 2]
            added = distance[left][customer] + distance[customer][right] - distance[left][right]
            order = remainder[:gap] + (customer,) + remainder[gap:]
            proposals.setdefault(order, removed + added)
    return base, proposals


def choose(task, routes, model, seed):
    started = perf_counter()
    base, dist = customer_relocations(routes, task.ins["distance"])
    orders = list(dist)
    enumeration_time = perf_counter() - started
    count = min(POOL_SIZE, len(orders))
    started = perf_counter()
    nearest = sorted(range(len(orders)), key=lambda i: (dist[orders[i]], orders[i]))
    near = nearest[:NEAR]
    remaining = nearest[NEAR:]
    rng = np.random.default_rng(seed)
    control = near + [remaining[i] for i in rng.permutation(len(remaining))[:count - len(near)]]
    distance_time = perf_counter() - started

    started = perf_counter()
    score_order = prepare_features(task, base)
    feature_time = perf_counter() - started
    prediction_time = 0.0
    scores = np.empty(len(orders))
    distance_cost = np.empty((len(orders), 1))
    for start in range(0, len(orders), CHUNK):
        stop = min(start + CHUNK, len(orders))
        involved = orders[start:stop]
        started = perf_counter()
        features = score_order.score_many(involved)
        matrix = np.asarray([(d, e, *x) for d, e, x in features])
        feature_time += perf_counter() - started
        started = perf_counter()
        scores[start:stop] = model.predict(matrix)
        prediction_time += perf_counter() - started
        distance_cost[start:stop, 0] = matrix[:, 0]

    distance_price = task.model.c["money"]["distance_U_per_km"]
    np.testing.assert_allclose(distance_cost[:, 0], np.fromiter(dist.values(), dtype=float) * distance_price,
                               rtol=0, atol=1e-8)
    started = perf_counter()
    rank = np.argsort(-scores, kind="stable").tolist()
    near_set = set(near)
    hybrid = near + [i for i in rank if i not in near_set][:count - len(near)]
    selection = {"distance_random": control, "neural": rank[:count], "distance_neural": hybrid}
    neural_sort_time = perf_counter() - started
    if any(len(ids) != count or len(set(ids)) != count for ids in selection.values()):
        raise ValueError("Every method must use the same distinct exact-evaluation budget")
    return base, orders, distance_cost, scores, selection, {
        "full_pool_enumeration_s": enumeration_time,
        "distance_control_selection_s": distance_time, "full_raw_features_s": feature_time,
        "full_neural_prediction_s": prediction_time, "neural_selection_s": neural_sort_time,
    }


def read_jsonl(path):
    return [json.loads(line) for line in path.read_text(encoding="utf-8").splitlines()]


def main():
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument("--output", type=Path, default=HERE / "customer_opportunity01")
    args = parser.parse_args()
    psutil.Process().cpu_affinity([5])
    args.output.mkdir(parents=True, exist_ok=False)
    started = perf_counter()
    reference = {row["case"]: row for row in read_jsonl(HERE / "neighborhood_opportunity01/states.jsonl")}
    evaluate_customer = partial(evaluate, choose_candidates=choose)
    cases = []
    with (args.output / "states.jsonl").open("w", encoding="utf-8") as handle:
        for source, results in (("R_RC", old_results(evaluator=evaluate_customer)),
                                ("VRPPDL", freight_results(evaluator=evaluate_customer))):
            for result in results:
                case = result["case"]
                original = reference[case]
                if (tuple(map(tuple, original["initial_routes"])) != result["initial_routes"]
                        or original["seed"] != result["seed"] or original["model"] != result["model"]
                        or abs(original["unedited_split"]["strict_U"] -
                               result["unedited_split"]["strict_U"]) > TOLERANCE):
                    raise ValueError(f"Route and customer opportunity states differ for {case}")
                result["source"] = source
                result["matched_whole_route_control_gain_U"] = original["methods"]["distance_random"]["best_gain_U"]
                result["customer_minus_whole_route_control_gain_U"] = (
                    result["methods"]["distance_random"]["best_gain_U"] - result["matched_whole_route_control_gain_U"]
                )
                cases.append(result)
                handle.write(json.dumps(result, allow_nan=False) + "\n")
                handle.flush()
    summary = summarize(cases)
    family_change = {
        group: fmean(case["customer_minus_whole_route_control_gain_U"] for case in cases if case["group"] == group)
        for group in summary
    }
    metrics = {
        "evidence_role": "fixed common initial states on repeated development cases",
        "cases": len(cases), "pool_size_per_arm": POOL_SIZE, "feature_chunk_size": CHUNK,
        "relocations": sum(case["relocations"] for case in cases),
        "exact_calls": sum(case["exact_calls"] for case in cases),
        "independent_audits": sum(case["exact_calls"] + 1 for case in cases),
        "maximum_audit_error_U": max(case["maximum_audit_error_U"] for case in cases),
        "by_group": summary,
        "control_gain_change_customer_minus_whole_route_U_by_group": family_change,
        "equal_group_gain_U_by_source": {
            source: {method: fmean(summary[group][method]["gain_U"] for group in groups)
                     for method in METHODS}
            for source, groups in (("R_RC", ("R", "RC")), ("VRPPDL", ("BE", "NL")))
        },
        "timing_totals_s": {key: sum(case["timing"][key] for case in cases) for key in cases[0]["timing"]},
        "logical_cpus": psutil.Process().cpu_affinity(), "elapsed_s": perf_counter() - started,
    }
    (args.output / "metrics.json").write_text(json.dumps(metrics, indent=2, allow_nan=False) + "\n",
                                               encoding="utf-8")
    with (args.output / "paired.csv").open("w", encoding="utf-8", newline="") as handle:
        writer = csv.writer(handle)
        writer.writerow(("source", "group", "case", "relocations", "exact_calls", *METHODS,
                         "matched_whole_route_control_gain_U", "customer_minus_whole_route_control_gain_U"))
        for case in cases:
            writer.writerow((*[case[key] for key in ("source", "group", "case", "relocations", "exact_calls")],
                             *[case["methods"][method]["best_gain_U"] for method in METHODS],
                             case["matched_whole_route_control_gain_U"],
                             case["customer_minus_whole_route_control_gain_U"]))
    print(json.dumps(metrics, indent=2))


if __name__ == "__main__":
    main()
