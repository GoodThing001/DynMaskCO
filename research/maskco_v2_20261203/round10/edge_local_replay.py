"""Match the edge and delta rankers on local customer relocations only."""

import argparse
from collections import Counter
import csv
import json
from pathlib import Path
from statistics import fmean
import sys
from time import perf_counter


HERE = Path(__file__).resolve().parent
sys.path[:0] = [str(HERE.parent / part) for part in ("round07", "round05")]
from directed_edge_data import load_freight, np
from directed_edge import EdgeUtility, Pool, build_pool
from directed_edge_replay import (
    EPOCHS, EPS, MODES, aggregate, describe, feature_scaling, fit, gradient_check, informative,
    pair_weights_for_pool, scores_for,
)
from route_context_data import CASES, OLD, ProfitTask, Scope, extract, identity, read_jsonl, restricted_scope, states
from route_conditioned import parent_context
from state_search import psutil
from scipy.sparse import block_diag


BOOTSTRAP_SEED = 12226
REPLICATES = 10000


def load_local():
    corpus = read_jsonl(OLD)
    scope = Scope("maskco_v2_edge_local_replay", frozenset(identity(case, 0, "train") for case in CASES))
    prepared = []
    with restricted_scope(scope):
        for case_id, case in enumerate(CASES):
            task = ProfitTask(case, fold=0, role="train")
            parents = {name: routes for name, routes, _ in states(case_id, case, task)}
            for context in (row for row in corpus if row["case"] == case):
                routes = parents[context["state"]]
                active = tuple(routes[route_id] for route_id in context["bundle"])
                checked = extract(task, context, routes, active)
                orders = [action["order"] for action in context["actions"]]
                pool = build_pool(task, context["base_order"], orders, parent_context(task, routes), checked["delta"])
                prepared.append(dict(case=case, geometry=checked["geometry"], gain=checked["gain"], pool=pool))
            task.route.cache_clear()
    if len(prepared) != 68 or sum(len(row["gain"]) for row in prepared) != 2137:
        raise ValueError("Original local customer-action corpus is incomplete")
    return prepared


def prepare_training(local, freight):
    pools, winners, losers, weights = [], [], [], []
    offset = 0
    for source in (local, freight):
        chosen = informative(source)
        case_count = Counter(row["case"] for row, _, _ in chosen)
        src_weight = 0.0
        for row, winner, loser in chosen:
            mass = 0.5 / len(case_count) / case_count[row["case"]]
            src_weight += mass
            pools.append(row["pool"])
            winners.append(winner + offset)
            losers.append(loser + offset)
            gap = row["gain"][winner] - row["gain"][loser]
            weights.append(pair_weights_for_pool(gap, mass, True))
            offset += len(row["gain"])
        np.testing.assert_allclose(src_weight, 0.5, atol=1e-12, rtol=0)
    raw = np.concatenate([p.delta for p in pools])
    mean, scale = feature_scaling(raw)
    pool = Pool((raw - mean) / scale, np.concatenate([p.edge for p in pools]),
                block_diag([p.inserted for p in pools], format="csr"),
                block_diag([p.removed for p in pools], format="csr"))
    return pool, np.concatenate(winners), np.concatenate(losers), np.concatenate(weights), mean, scale


def compare(days):
    rng = np.random.default_rng(BOOTSTRAP_SEED)
    groups = [[day["regret_U"] for day in days.values() if day["country"] == country]
              for country in ("BE", "NL")]
    if any(len(group) != 5 for group in groups):
        raise ValueError("Expected five held-out days in each country")
    bootstrap = [rng.integers(0, len(group), size=(REPLICATES, len(group))) for group in groups]
    result = {}
    for control in ("delta", "distance"):
        pairs = [np.array([row["edges"][4] - row[control][4] for row in group]) for group in groups]
        flat = np.concatenate(pairs)
        sampled = np.mean([group[idx].mean(axis=1) for group, idx in zip(pairs, bootstrap)], axis=0)
        wins, losses = int((flat < -EPS).sum()), int((flat > EPS).sum())
        result[f"edges_minus_{control}_top4_U"] = {
            "country_equal_mean_U": fmean(float(g.mean()) for g in pairs),
            "descriptive_ci_95_U": np.quantile(sampled, (.025, .975)).tolist(),
            "wins": wins, "ties": len(flat) - wins - losses, "losses": losses,
        }
    return result


def pack(path, records):
    path.write_text(json.dumps(records, indent=2, allow_nan=False) + "\n", encoding="utf-8")


def main():
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument("--output", type=Path, default=HERE / "edge_local01")
    args = parser.parse_args()
    psutil.Process().cpu_affinity([5])
    args.output.mkdir(parents=True, exist_ok=False)
    started = perf_counter()
    local, freight = load_local(), load_freight()
    sample = next(row for row in local if np.ptp(row["gain"][:6]) > EPS)
    gradient = gradient_check(sample)
    pack(args.output / "gradient.json", gradient)
    print("Exact local loader:", len(local), sum(len(row["gain"]) for row in local),
          "gradient absolute errors:", gradient, flush=True)
    folds, rows, predictions = [], [], []
    restored = 0
    for day in sorted({row["source_delivery_day"] for row in freight}):
        held = [row for row in freight if row["source_delivery_day"] == day]
        rest = [row for row in freight if row["source_delivery_day"] != day]
        geometry, = {r["geometry"] for r in held}
        if geometry in {r["geometry"] for r in local + rest}:
            raise ValueError("Held-out geometry appears in local training")
        arrays = prepare_training(local, rest)
        np.testing.assert_allclose(arrays[3].sum(), 1.0, atol=1e-12, rtol=0)
        folder = args.output / day
        folder.mkdir()
        models, reports = {}, {}
        for mode in MODES:
            step_started = perf_counter()
            model, trace = fit(mode, arrays, EPOCHS)
            artifact = f"{mode}.npz"
            model.save(folder / artifact)
            reloaded = EdgeUtility.load(folder / artifact)
            for context in held:
                np.testing.assert_allclose(model.predict(context["pool"]), reloaded.predict(context["pool"]),
                                           atol=1e-12, rtol=0)
                restored += len(context["gain"])
            models[mode] = reloaded
            reports[mode] = {
                "artifact": artifact,
                "parameters": sum(w.size for w in (model.weights, model.bias, model.output, model.encoder, model.encoder_bias)),
                "training_trace": trace, "elapsed_s": perf_counter() - step_started,
            }
        for context in held:
            paired, prediction = scores_for(context, models)
            rows.extend(paired)
            predictions.append(prediction)
        folds.append({
            "held_out_day": day, "held_out_geometry": geometry,
            "training_freight_days": sorted({row["source_delivery_day"] for row in rest}),
            "training": describe(arrays), "fits": reports,
        })
        pack(folder / "fold.json", folds[-1])
        print("Completed", day, {mode: round(r["elapsed_s"], 2) for mode, r in reports.items()}, flush=True)
    days, countries, summary = aggregate(rows)
    report = {
        "scope": "exposed development days; matching customer-action training only",
        "local_pools": len(local), "local_labels": sum(len(row["gain"]) for row in local),
        "freight_pools": len(freight), "freight_labels": sum(len(row["gain"]) for row in freight),
        "folds": folds, "reloaded_held_out_scores": restored, "gradient_max_abs_error": gradient,
        "regret_U_by_day": days, "regret_U_by_country": countries, "regret_U_equal_country": summary,
        "bootstrap_seed": BOOTSTRAP_SEED, "bootstrap_replicates": REPLICATES,
        "matched_contrasts": compare(days), "elapsed_s": perf_counter() - started,
    }
    pack(args.output / "metrics.json", report)
    (args.output / "predictions.jsonl").write_text(
        "".join(json.dumps(row, allow_nan=False) + "\n" for row in predictions), encoding="utf-8",
    )
    with (args.output / "paired.csv").open("w", encoding="utf-8", newline="") as handle:
        writer = csv.DictWriter(handle, fieldnames=list(rows[0]))
        writer.writeheader()
        writer.writerows(rows)
    print(json.dumps({"regret": summary, "contrasts": report["matched_contrasts"]}, indent=2))


if __name__ == "__main__":
    main()
