"""Paired 60-second development search with exact economic Split and frozen rankers."""

import argparse
import json
from pathlib import Path
import sys
from time import perf_counter, process_time

HERE = Path(__file__).resolve().parent
sys.path.insert(0, str(HERE.parent / "round01"))
from replay import ARCHIVE, CASES, ProfitTask, Scope, design, exact_split, identity, restricted_scope
from directed_features import prepare_features
from neural_preference import PreferenceModel

import joblib
import numpy as np
import psutil

GEOMETRIES = sorted(("a7bbeeb04d345d13ad57759daab80b6bc067c6c7a3e5093bfcccc9c0b1fd4346",
                     "a939a385528ec731cbd83803ec5eb3943ca6122a3bb0b40e8cfdc16acba6058b"))
ARMS = ("distance", "learned_proxy", "learned", "neural")
POOL_SIZE = 16
EXACT_BUDGET = 4


def pool(task, routes, rng):
    """Relocate one complete route within the giant tour, preserving its direction."""
    distance = task.ins["distance"]
    base = tuple(customer for route in routes for customer in route)
    proposals = {}
    for source in range(len(routes)):
        remainder = routes[:source] + routes[source + 1:]
        for target in range(len(remainder) + 1):
            moved = remainder[:target] + (routes[source],) + remainder[target:]
            order = tuple(customer for route in moved for customer in route)
            if order == base:
                continue
            length = distance[0][order[0]] + distance[order[-1]][0]
            length += sum(distance[a][b] for a, b in zip(order, order[1:]))
            proposals[order] = length
    nearest = sorted(proposals, key=lambda order: (proposals[order], order))
    selected = nearest[:POOL_SIZE // 2]
    remaining = nearest[POOL_SIZE // 2:]
    for index in rng.permutation(len(remaining))[:POOL_SIZE - len(selected)]:
        selected.append(remaining[index])
    return base, tuple(selected)


def ranked(model, task, base, candidates, arm):
    scorer = prepare_features(task, base)
    matrix = []
    costs = []
    for order in candidates:
        distance, economy, features = scorer(order)
        feature_method = "learned" if arm == "neural" else arm
        matrix.append(design(dict(distance=distance, economy=economy, features=features), feature_method))
        costs.append(distance)
    if arm == "distance":
        return np.argsort(costs, kind="stable")
    matrix = np.asarray(matrix)
    if arm == "neural":
        return np.argsort(-model.predict(matrix), kind="stable")
    delta = matrix[:, None] - matrix[None, :]
    probabilities = model.predict_proba(delta.reshape(-1, matrix.shape[-1]))[:, 1].reshape(len(matrix), len(matrix))
    scores = ((probabilities + 1 - probabilities.T) / 2).sum(axis=1)
    return np.argsort(-scores, kind="stable")


def solve(task, initial, model, arm, seed, seconds):
    task.route.cache_clear()
    started = perf_counter()
    cpu_started = process_time()
    deadline = started + seconds
    value = task.evaluate(initial, audit=True)["net_benefit_U"]
    initial_value = value
    routes = initial
    rng = np.random.default_rng(seed)
    history = [{"elapsed_s": perf_counter() - started, "U": value, "origin": "initial"}]
    timing = {"candidates_s": 0.0, "ranking_s": 0.0, "exact_and_audit_s": 0.0}
    exact_calls = epochs = 0
    while perf_counter() < deadline - .01:
        begin = perf_counter()
        base, candidates = pool(task, routes, rng)
        timing["candidates_s"] += perf_counter() - begin
        if not candidates or perf_counter() >= deadline:
            break
        begin = perf_counter()
        chosen = ranked(model, task, base, candidates, arm)
        timing["ranking_s"] += perf_counter() - begin
        for origin, order in [("uncut", base)] + [("relocate", candidates[i]) for i in chosen[:EXACT_BUDGET]]:
            if perf_counter() >= deadline:
                break
            begin = perf_counter()
            proposed_value, proposed_routes = exact_split(task, order)
            actual = task.evaluate(proposed_routes, audit=True)["net_benefit_U"]
            if abs(actual - proposed_value) > 1e-7:
                raise ValueError("Exact Split objective differs from the independent whole-solution audit")
            elapsed = perf_counter() - started
            exact_calls += 1
            timing["exact_and_audit_s"] += perf_counter() - begin
            if elapsed <= seconds and actual > value + 1e-7:
                routes, value = proposed_routes, actual
                history.append({"elapsed_s": elapsed, "U": value, "origin": origin})
        epochs += 1
    finished = perf_counter() - started
    final = task.evaluate(routes, audit=True)
    if abs(final["net_benefit_U"] - value) > 1e-7:
        raise ValueError("Returned incumbent changed during the final audit")
    return {"case": task.ins["name"], "geometry": task.ins["geometry_sha256"],
            "arm": arm, "seed": seed, "seconds": seconds, "routes": routes,
            "initial_routes": initial, "initial_U": initial_value, "U": value,
            "gain_U": value - initial_value, "epochs": epochs, "exact_calls": exact_calls,
            "timing": timing, "history": history, "search_finished_s": finished,
            "cpu_s": process_time() - cpu_started, "selected_s": history[-1]["elapsed_s"],
            "logical_cpu": psutil.Process().cpu_affinity(), "final": final}


def main():
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument("--case", choices=CASES, required=True)
    parser.add_argument("--seed", type=int, default=72303)
    parser.add_argument("--seconds", type=float, default=60)
    parser.add_argument("--cpu", type=int, required=True)
    parser.add_argument("--output", type=Path, required=True)
    args = parser.parse_args()
    psutil.Process().cpu_affinity([args.cpu])
    args.output.mkdir(parents=True, exist_ok=False)
    scope = Scope("maskco_v2_online_development", frozenset((identity(args.case, 0, "train"),)))
    with restricted_scope(scope):
        task = ProfitTask(args.case, fold=0, role="train")
        with (ARCHIVE / f"{CASES.index(args.case)}_68311_native_0995.json").open(encoding="utf-8") as handle:
            record = json.load(handle)
        initial = tuple(tuple(route) for route in record["initial_routes"])
        if abs(task.evaluate(initial, audit=True)["net_benefit_U"] - record["initial_U"]) > 1e-7:
            raise ValueError("Common initial solution differs from the registered archive")
        fold = GEOMETRIES.index(task.ins["geometry_sha256"])
        arms = list(ARMS)
        np.random.default_rng(args.seed + CASES.index(args.case)).shuffle(arms)
        models = {arm: joblib.load(HERE.parent / "round01/pairwise_archive01" / f"fold{fold}_{arm}.joblib")
                  for arm in ("learned_proxy", "learned")}
        models["neural"] = PreferenceModel.load(HERE / "neural_pairwise01/archive" / f"fold{fold}_learned.npz")
        for arm in arms:
            row = solve(task, initial, models.get(arm), arm, args.seed, args.seconds)
            (args.output / f"{arm}.json").write_text(json.dumps(row, indent=2) + "\n", encoding="utf-8")
            print(f"{args.case} {arm} U={row['U']:.6f} calls={row['exact_calls']}", flush=True)


if __name__ == "__main__":
    main()
