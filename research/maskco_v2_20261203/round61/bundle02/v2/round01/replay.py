"""Screen directed cross-route relocation under a common exact Split budget."""

import argparse
import csv
import json
import os
from pathlib import Path
import sys
from time import perf_counter

os.environ["OPENBLAS_NUM_THREADS"] = "1"
os.environ["OMP_NUM_THREADS"] = "1"
os.environ["MKL_NUM_THREADS"] = "1"

import numpy as np
from sklearn.ensemble import HistGradientBoostingRegressor

from directed_features import prepare_features

ROOT = Path(__file__).resolve().parents[3]
sys.path.insert(0, str(ROOT / "C-VRP_Cold-chainVehicleRoutingProblem/scripts/static_profit"))
from experiment_scope import Scope, identity, restricted_scope
from profit_core import ProfitTask

ARCHIVE = ROOT / "research/paper_preparation_20261023/bottleneck_plan/supplementary_20261127/p7_native_dev03"
CASES = ("r101", "r112", "r211", "rc101", "rc108", "rc208")
SEEDS = (68311, 68312)
TOP_K = (1, 4, 8)
CONTEXTS_PER_STATE = 4
CANDIDATES_PER_CONTEXT = 32


def exact_split(task, order):
    # There is no fleet cardinality restriction beyond the number of customers.
    best = [0.0] + [-np.inf] * len(order)
    previous = [-1] * (len(order) + 1)
    for start in range(len(order)):
        for stop in range(start + 1, len(order) + 1):
            route = task.route(order[start:stop])
            if route.feasible and best[start] + route.net_benefit > best[stop] + 1e-7:
                best[stop] = best[start] + route.net_benefit
                previous[stop] = start
    routes = []
    stop = len(order)
    while stop:
        start = previous[stop]
        if start < 0:
            raise ValueError("No strict partition for relocation order")
        routes.append(order[start:stop])
        stop = start
    return best[-1], tuple(reversed(routes))


def states(index, case, task):
    snapshots = []
    seen = set()
    for seed in SEEDS:
        with (ARCHIVE / f"{index}_{seed}_native_0995.json").open(encoding="utf-8") as handle:
            record = json.load(handle)
        if record["case"] != case or record["seed"] != seed:
            raise ValueError("Archive endpoint identity differs from registered case/seed")
        for name, field, score in (("initial", "initial_routes", "initial_U"),
                                   (f"alns_{seed}", "routes", "U")):
            routes = tuple(sorted(tuple(route) for route in record[field]))
            if routes in seen:
                continue
            actual = task.evaluate(routes, audit=True)["net_benefit_U"]
            if abs(actual - record[score]) > 1e-7:
                raise ValueError(f"Archived solution objective mismatch for {case}/{name}")
            snapshots.append((name, routes, actual))
            seen.add(routes)
    return snapshots


def nearby_bundles(task, routes, rng):
    coordinates = np.asarray([row[1:3] for row in task.ins["nodes"]])
    distances = np.linalg.norm(coordinates[:, None] - coordinates[None, :], axis=-1)
    used = set()
    for origin in rng.permutation(len(routes)):
        first = routes[origin]
        nearest = sorted((distances[np.ix_(first, route)].min(), i)
                         for i, route in enumerate(routes) if i != origin)
        selected = [int(origin)]
        customers = len(first)
        for _, index in nearest:
            if customers + len(routes[index]) <= 24:
                selected.append(index)
                customers += len(routes[index])
                if len(selected) == 4:
                    break
        bundle = tuple(sorted(selected))
        if len(bundle) > 1 and bundle not in used:
            used.add(bundle)
            yield bundle
            if len(used) == CONTEXTS_PER_STATE:
                return


def candidate_orders(parts, rng):
    base = tuple(customer for route in parts for customer in route)
    owners = tuple(i for i, route in enumerate(parts) for _ in route)
    moves = [(source, target, side)
             for source in range(len(base)) for target in range(len(base))
             if owners[source] != owners[target] for side in (0, 1)]
    seen = {base}
    for index in rng.permutation(len(moves)):
        source, target, side = moves[index]
        order = list(base)
        order.pop(source)
        order.insert(target - int(source < target) + side, base[source])
        order = tuple(order)
        if order not in seen:
            seen.add(order)
            yield order
            if len(seen) == CANDIDATES_PER_CONTEXT + 1:
                return


def collect():
    results = []
    scope = Scope("maskco_v2_round01", frozenset(identity(c, 0, "train") for c in CASES))
    with restricted_scope(scope):
        for index, case in enumerate(CASES):
            task = ProfitTask(case, fold=0, role="train")
            geometry = task.ins["geometry_sha256"]
            rng = np.random.default_rng(12203 + index)
            for label, routes, parent_value in states(index, case, task):
                for bundle in nearby_bundles(task, routes, rng):
                    parts = tuple(routes[i] for i in bundle)
                    unmodified = tuple(routes[i] for i in range(len(routes)) if i not in bundle)
                    base = tuple(customer for route in parts for customer in route)
                    base_value, base_routes = exact_split(task, base)
                    unchanged_value = sum(task.route(route).net_benefit for route in unmodified)
                    audited = task.evaluate(unmodified + base_routes, audit=True)["net_benefit_U"]
                    if abs(audited - unchanged_value - base_value) > 1e-7 or audited < parent_value - 1e-7:
                        raise ValueError("Unedited Split failed the objective or parent-route audit")
                    actions = []
                    rank_started = perf_counter()
                    score_order = prepare_features(task, base)
                    orders = tuple(candidate_orders(parts, rng))
                    for order in orders:
                        distance, economy, directed = score_order(order)
                        actions.append({"order": order, "distance": distance, "economy": economy,
                                        "features": directed})
                    rank_seconds = perf_counter() - rank_started
                    exact_started = perf_counter()
                    for action in actions:
                        value, split_routes = exact_split(task, action["order"])
                        checked = task.evaluate(unmodified + split_routes, audit=True)["net_benefit_U"]
                        if abs(checked - unchanged_value - value) > 1e-7:
                            raise ValueError("Relocated order failed the independent full-solution audit")
                        action["gain_U"] = value - base_value
                    results.append({"case": case, "geometry": geometry, "state": label,
                                    "bundle": bundle, "base_order": base,
                                    "base_split_lift_U": audited - parent_value, "actions": actions,
                                    "candidate_scoring_s": rank_seconds,
                                    "oracle_and_audit_s": perf_counter() - exact_started})
            print(f"Collected and audited {case}", flush=True)
    return results


MODEL_FEATURES = ("learned_proxy", "learned")
METHODS = ("distance", "economy", *MODEL_FEATURES)


def design(row, method):
    proxy = (row["distance"], row["economy"])
    return proxy + tuple(row["features"]) if method == "learned" else proxy


def evaluate(contexts):
    folds = sorted({context["geometry"] for context in contexts})
    if len(folds) < 2:
        raise ValueError("Geometry separation requires at least two groups")
    rows = []
    for held_out in folds:
        train = [action for context in contexts if context["geometry"] != held_out
                 for action in context["actions"]]
        models = {}
        for method in MODEL_FEATURES:
            model = HistGradientBoostingRegressor(max_iter=60, max_leaf_nodes=7,
                                                   min_samples_leaf=16, random_state=12203)
            model.fit([design(action, method) for action in train], [action["gain_U"] for action in train])
            models[method] = model
        for context in contexts:
            if context["geometry"] != held_out:
                continue
            actions = context["actions"]
            true = np.asarray([action["gain_U"] for action in actions])
            if not len(true):
                continue
            ranks = {"distance": [action["distance"] for action in actions],
                     "economy": [action["economy"] for action in actions]}
            for method, model in models.items():
                ranks[method] = -model.predict([design(action, method) for action in actions])
            oracle = max(0.0, float(true.max()))
            for method, rank in ranks.items():
                indices = np.argsort(rank, kind="stable")
                for k in TOP_K:
                    found = max(0.0, float(true[indices[:k]].max()))
                    rows.append({"geometry": held_out, "case": context["case"],
                                 "state": context["state"], "bundle": context["bundle"],
                                 "method": method, "k": k, "oracle_U": oracle,
                                 "gain_U": found, "regret_U": oracle - found})
    return rows


def group_summary(rows):
    summary = {}
    for geometry in sorted({row["geometry"] for row in rows}):
        summary[geometry] = {}
        for method in METHODS:
            summary[geometry][method] = {}
            for k in TOP_K:
                subset = [r for r in rows if r["geometry"] == geometry and r["method"] == method and r["k"] == k]
                case_means = [np.mean([r["regret_U"] for r in subset if r["case"] == case])
                              for case in sorted({r["case"] for r in subset})]
                summary[geometry][method][k] = float(np.mean(case_means))
    return summary


def main():
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument("--output", type=Path, required=True)
    args = parser.parse_args()
    args.output.mkdir(parents=True, exist_ok=False)
    start = perf_counter()
    contexts = collect()
    rows = evaluate(contexts)
    summary = group_summary(rows)
    metrics = {"contexts": len(contexts), "labeled_moves": sum(len(c["actions"]) for c in contexts),
               "geometry_groups": len(summary), "cases": CASES, "elapsed_s": perf_counter() - start,
               "candidate_scoring_s": sum(c["candidate_scoring_s"] for c in contexts),
               "oracle_and_audit_s": sum(c["oracle_and_audit_s"] for c in contexts),
               "regret_U_by_geometry": summary,
               "regret_U_equal_geometry": {m: {k: float(np.mean([g[m][k] for g in summary.values()]))
                                                for k in TOP_K} for m in METHODS}}
    (args.output / "metrics.json").write_text(json.dumps(metrics, indent=2) + "\n", encoding="utf-8")
    with (args.output / "paired.csv").open("w", encoding="utf-8", newline="") as handle:
        writer = csv.DictWriter(handle, fieldnames=list(rows[0]))
        writer.writeheader()
        writer.writerows(rows)
    with (args.output / "actions.jsonl").open("w", encoding="utf-8") as handle:
        for context in contexts:
            handle.write(json.dumps(context) + "\n")
    print(json.dumps(metrics, indent=2))


if __name__ == "__main__":
    main()
