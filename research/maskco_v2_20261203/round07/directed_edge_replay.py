"""Profile and evaluate the matched directed-edge preference models."""

import argparse
from collections import Counter, defaultdict
import csv
import json
from pathlib import Path
from statistics import fmean
from time import perf_counter

from directed_edge_data import HERE, load_external, load_freight, np
from directed_edge import EdgeUtility, Pool, score_features
from neural_preference_replay import feature_scaling, pair_weights_for_pool
from state_search import psutil
from scipy.sparse import block_diag


SEED = 12225
EPOCHS = 300
RATE = 0.01
L2 = 0.001
EPS = 1e-7
K = (1, 4, 8)
MODES = ("delta", "edges")
METHODS = ("distance", "economy", *MODES)
FIRST_DAY = "BE_FR_2_F"


def informative(rows):
    retained = []
    for row in rows:
        gain = row["gain"]
        win, lose = np.nonzero(gain[:, None] - gain[None, :] > EPS)
        if len(win):
            retained.append((row, win, lose))
    return retained


def components(old, freight):
    external, new = informative(old), informative(freight)
    sources = defaultdict(lambda: defaultdict(set))
    old_pools = Counter()
    for row, _, _ in external:
        sources[row["source"]][row["geometry"]].add(row["case"])
        old_pools[row["case"]] += 1
    new_pools = Counter(row["source_delivery_day"] for row, _, _ in new)
    if len(sources) != 3 or sum(len(mothers) for mothers in sources.values()) != 20 or len(new_pools) != 9:
        raise ValueError("Training weights must cover the registered three sources, twenty mothers and nine active days")
    old_rows, new_rows = [], []
    for row, win, lose in external:
        mothers = sources[row["source"]]
        cases = mothers[row["geometry"]]
        mass = 0.5 / len(sources) / len(mothers) / len(cases) / old_pools[row["case"]]
        old_rows.append((row, win, lose, mass))
    for row, win, lose in new:
        mass = 0.5 / len(new_pools) / new_pools[row["source_delivery_day"]]
        new_rows.append((row, win, lose, mass))
    np.testing.assert_allclose((sum(row[-1] for row in old_rows), sum(row[-1] for row in new_rows)),
                               (0.5, 0.5), atol=1e-12, rtol=0)
    return old_rows + new_rows


def training(old, freight):
    pools, winners, losers, weights = [], [], [], []
    offset = 0
    for row, win, lose, mass in components(old, freight):
        pools.append(row["pool"])
        winners.append(win + offset)
        losers.append(lose + offset)
        gap = row["gain"][win] - row["gain"][lose]
        weights.append(pair_weights_for_pool(gap, mass, True))
        offset += len(row["gain"])
    raw = np.concatenate([p.delta for p in pools])
    mean, scale = feature_scaling(raw)
    pool = Pool(
        (raw - mean) / scale, np.concatenate([p.edge for p in pools]),
        block_diag([p.inserted for p in pools], format="csr"),
        block_diag([p.removed for p in pools], format="csr"),
    )
    return pool, np.concatenate(winners), np.concatenate(losers), np.concatenate(weights), mean, scale


def initialize(mode):
    rng = np.random.default_rng(SEED)
    common = rng.normal(scale=1 / np.sqrt(12), size=(12, 16))
    output = rng.normal(scale=0.25, size=16)
    if mode == "delta":
        return common, np.zeros(16), output, np.empty((0, 0)), np.empty(0)
    W = np.concatenate((common, np.zeros((16, 16))))
    return W, np.zeros(16), output, rng.normal(scale=0.25, size=(16, 8)), np.zeros(8)


def loss_grad(mode, pool, winner, loser, pair_weight, parameters, transpose):
    W, bias, output, encoder, encoder_bias = parameters
    X, encoded = score_features(pool.delta, pool.edge, pool.inserted, pool.removed, encoder, encoder_bias, mode)
    hidden = np.tanh(X @ W + bias)
    score = hidden @ output
    gap = score[winner] - score[loser]
    penalty = 0.5 * L2 * (np.sum(W**2) + np.sum(output**2) + np.sum(encoder**2))
    loss = pair_weight @ np.logaddexp(0.0, -gap) + penalty
    pair_gradient = -pair_weight * np.exp(-np.logaddexp(0.0, gap))
    score_gradient = (
        np.bincount(winner, weights=pair_gradient, minlength=len(X))
        - np.bincount(loser, weights=pair_gradient, minlength=len(X))
    )
    hidden_gradient = score_gradient[:, None] * output * (1.0 - hidden**2)
    d_encoder, d_encoder_bias = np.zeros_like(encoder), np.zeros_like(encoder_bias)
    if encoded is not None:
        grad_aggregate = hidden_gradient @ W[12:].T
        grad_edge = transpose[0] @ grad_aggregate[:, :8] + transpose[1] @ grad_aggregate[:, 8:]
        grad_encoder = grad_edge * (1.0 - encoded**2)
        d_encoder = pool.edge.T @ grad_encoder + L2 * encoder
        d_encoder_bias = grad_encoder.sum(axis=0)
    correct = pair_weight @ ((gap > 0.0) + 0.5 * (gap == 0.0))
    return float(loss), float(correct), (
        X.T @ hidden_gradient + L2 * W, hidden_gradient.sum(axis=0), hidden.T @ score_gradient + L2 * output,
        d_encoder, d_encoder_bias,
    )


def fit(mode, arrays, epochs):
    pool, win, lose, weights, mean, scale = arrays
    params = initialize(mode)
    m = [np.zeros_like(val) for val in params]
    v = [np.zeros_like(val) for val in params]
    transpose = (pool.inserted.T.tocsr(), pool.removed.T.tocsr()) if mode == "edges" else ()
    trace = []
    for epoch in range(epochs + 1):
        value, accuracy, gradient = loss_grad(mode, pool, win, lose, weights, params, transpose)
        if epoch % 25 == 0 or epoch == epochs:
            trace.append({"epoch": epoch, "weighted_pair_loss": value, "weighted_pair_accuracy": accuracy,
                          "gradient_norm": float(np.sqrt(sum(np.sum(g**2) for g in gradient)))})
        if epoch == epochs:
            break
        step = epoch + 1
        for parameter, g, first, second in zip(params, gradient, m, v):
            first *= 0.9
            first += 0.1 * g
            second *= 0.999
            second += 0.001 * g**2
            parameter -= RATE * (first / (1.0 - 0.9**step)) / (np.sqrt(second / (1.0 - 0.999**step)) + 1e-8)
    return EdgeUtility(mode, mean, scale, *params), trace


def gradient_check(row):
    p = row["pool"]
    length = 6
    i, j = p.inserted[:length], p.removed[:length]
    edges = np.union1d(i.indices, j.indices)
    pool = Pool(p.delta[:length] / np.maximum(1, p.delta[:length].std(axis=0)), p.edge[edges],
                i[:, edges], j[:, edges])
    gains = row["gain"][:length]
    win, lose = np.nonzero(gains[:, None] - gains[None, :] > EPS)
    assert len(win)
    mass = pair_weights_for_pool(gains[win] - gains[lose], 1.0, True)
    result = {}
    for mode in MODES:
        params = initialize(mode)
        params[0][12:] = np.random.default_rng(SEED + 1).normal(scale=0.1, size=params[0][12:].shape)
        transpose = (pool.inserted.T.tocsr(), pool.removed.T.tocsr())
        _, _, gradient = loss_grad(mode, pool, win, lose, mass, params, transpose)
        difference = 0.0
        epsilon = 1e-6
        for param, expected in zip(params, gradient):
            for index in np.ndindex(param.shape):
                original = param[index]
                param[index] = original + epsilon
                upper = loss_grad(mode, pool, win, lose, mass, params, transpose)[0]
                param[index] = original - epsilon
                lower = loss_grad(mode, pool, win, lose, mass, params, transpose)[0]
                param[index] = original
                difference = max(difference, abs((upper - lower) / (2 * epsilon) - expected[index]))
        if difference > 1e-8:
            raise ValueError(f"Directed-edge finite-difference check failed for {mode}: {difference}")
        result[mode] = difference
    return result


def pack(path, value):
    path.write_text(json.dumps(value, indent=2, allow_nan=False) + "\n", encoding="utf-8")


def describe(arrays):
    pool, win, _, w, _, _ = arrays
    return {"actions": len(pool.delta), "unique_state_edges": len(pool.edge), "strict_pairs": len(win),
            "sparse_inserted": pool.inserted.nnz, "sparse_removed": pool.removed.nnz,
            "pool_weight": float(w.sum())}


def scores_for(context, models):
    pool, gain = context["pool"], context["gain"]
    scores = {"distance": -pool.delta[:, 0], "economy": -pool.delta[:, 1],
              **{mode: model.predict(pool) for mode, model in models.items()}}
    perm = np.random.default_rng(SEED).permutation(len(gain))
    permuted = Pool(pool.delta[perm], pool.edge, pool.inserted[perm], pool.removed[perm])
    for mode, model in models.items():
        np.testing.assert_allclose(model.predict(permuted), scores[mode][perm], atol=1e-12, rtol=0)
    oracle = max(0.0, float(gain.max()))
    ids = {key: context[key] for key in ("case", "country", "source_delivery_day", "geometry", "state", "bundle")}
    prediction = dict(ids, scores={key: arr.tolist() for key, arr in scores.items()},
                      label_U=gain.tolist(), orders=context["orders"])
    paired = []
    for method, estimate in scores.items():
        plan = np.argsort(-estimate, kind="stable")
        for k in K:
            best = max(0.0, float(gain[plan[:k]].max()))
            paired.append(dict(ids, method=method, k=k, regret_U=oracle - best))
    return paired, prediction


def run_fold(day, old, freight, output, callbacks, reuse):
    testing = [p for p in freight if p["source_delivery_day"] == day]
    rest = [p for p in freight if p["source_delivery_day"] != day]
    geometry, = {p["geometry"] for p in testing}
    if geometry in {p["geometry"] for p in old + rest}:
        raise ValueError("Evaluation geometry occurs in the training corpus")
    arrays = training(old, rest)
    directory = output / day
    directory.mkdir()
    models, fits = {}, {}
    recorded = None
    if reuse is not None and day == FIRST_DAY:
        past, = json.loads((reuse / "metrics.json").read_text(encoding="utf-8"))["folds"]
        if (
            past["held_out_day"] != day or past["geometry"] != geometry or past["training"] != describe(arrays)
            or past["training_days"] != sorted({row["source_delivery_day"] for row in rest})
            or any(past["fits"][mode]["trace"][-1]["epoch"] != EPOCHS for mode in MODES)
        ):
            raise ValueError("Reusable functional fold differs from the registered full run")
        recorded = {
            (row["case"], row["state"], row["bundle"]): row
            for row in map(json.loads, (reuse / "predictions.jsonl").read_text(encoding="utf-8").splitlines())
        }
    for mode in MODES:
        if recorded is None:
            before = perf_counter()
            model, trace = fit(mode, arrays, EPOCHS)
            fit_duration = perf_counter() - before
        else:
            item = past["fits"][mode]
            model = EdgeUtility.load(reuse / day / item["artifact"])
            trace, fit_duration = item["trace"], item["elapsed_s"]
            np.testing.assert_array_equal(model.mean, arrays[-2])
            np.testing.assert_array_equal(model.scale, arrays[-1])
            for context in testing:
                record = recorded[(context["case"], context["state"], context["bundle"])]
                np.testing.assert_allclose(model.predict(context["pool"]), record["scores"][mode], atol=1e-12, rtol=0)
        path = directory / f"{mode}.npz"
        model.save(path)
        restored = EdgeUtility.load(path)
        for row in testing:
            np.testing.assert_allclose(restored.predict(row["pool"]), model.predict(row["pool"]), atol=1e-12, rtol=0)
        models[mode] = restored
        fits[mode] = {"artifact": path.name,
                      "parameters": sum(value.size for value in initialize(mode)), "trace": trace,
                      "elapsed_s": fit_duration}
    folds, paired, predictions = callbacks
    for context in testing:
        rows, record = scores_for(context, models)
        paired.extend(rows)
        predictions.append(record)
    folds.append({"held_out_day": day, "geometry": geometry, "fits": fits, "training": describe(arrays),
                  "training_days": sorted({row["source_delivery_day"] for row in rest}),
                  "reused_full_optimizer_fold": recorded is not None})
    print("Completed", day, {mode: round(fit["elapsed_s"], 2) for mode, fit in fits.items()}, flush=True)


def aggregate(rows):
    def average(records):
        return {m: {k: fmean(r["regret_U"] for r in records if r["method"] == m and r["k"] == k)
                    for k in K} for m in METHODS}
    days = {}
    for day in sorted({row["source_delivery_day"] for row in rows}):
        subset = [row for row in rows if row["source_delivery_day"] == day]
        days[day] = {"country": subset[0]["country"], "regret_U": average(subset)}
    def combine(sets):
        return {m: {k: fmean(x[m][k] for x in sets) for k in K} for m in METHODS}
    countries = {c: combine([day["regret_U"] for day in days.values() if day["country"] == c])
                 for c in sorted({day["country"] for day in days.values()})}
    return days, countries, combine(list(countries.values()))


def main():
    parser = argparse.ArgumentParser(description=__doc__)
    group = parser.add_mutually_exclusive_group(required=True)
    group.add_argument("--profile", action="store_true")
    group.add_argument("--fold")
    group.add_argument("--all", action="store_true")
    parser.add_argument("--output", type=Path, required=True)
    parser.add_argument("--reuse-pilot", type=Path, help="Reuse the identically configured first-day fold in a complete run")
    args = parser.parse_args()
    if args.reuse_pilot is not None and not args.all:
        parser.error("reuse is available only for the complete registered comparison")
    process = psutil.Process()
    process.cpu_affinity([5])
    args.output.mkdir(parents=True, exist_ok=False)
    started = perf_counter()
    old = load_external()
    freight = load_freight(exclude_day=FIRST_DAY if args.profile else None)
    old_sources = {
        source: {"case_count": len({c["case"] for c in old if c["source"] == source}),
                 "mother_count": len({c["geometry"] for c in old if c["source"] == source})}
        for source in sorted({row["source"] for row in old})
    }
    sample = next(row for row in old if np.ptp(row["gain"][:6]) > EPS)
    checks = gradient_check(sample)
    print("Gradient errors:", checks, flush=True)
    if args.profile:
        arrays = training(old, freight)
        times = {}
        for mode in MODES:
            before = perf_counter()
            fit(mode, arrays, 30)
            times[mode] = perf_counter() - before
        memory = process.memory_info()
        metrics = {"held_day": FIRST_DAY, "held_day_scored": False, "epochs_profiled": 30, "timings_s": times,
                   "training": describe(arrays), "gradient_check": checks, "rss_bytes": memory.rss,
                   "peak_wset_bytes": getattr(memory, "peak_wset", None), "elapsed_s": perf_counter() - started}
        pack(args.output / "metrics.json", metrics)
        print(json.dumps(metrics, indent=2))
        return
    available = sorted({row["source_delivery_day"] for row in freight})
    selected = available if args.all else [args.fold]
    if not set(selected) <= set(available):
        raise ValueError("Unknown delivery day")
    folds, rows, predictions = [], [], []
    for day in selected:
        run_fold(day, old, freight, args.output, (folds, rows, predictions), args.reuse_pilot)
    daily, countries, total = aggregate(rows)
    pack(args.output / "metrics.json", {
        "scope": "repeated development days", "folds": folds, "gradient_check": checks,
        "training_external_sources": old_sources,
        "optimizer": {"epochs": EPOCHS, "seed": SEED, "learning_rate": RATE, "L2": L2, "tie_tolerance_U": EPS},
        "regret_U_by_day": daily, "regret_U_by_country": countries, "regret_U_equal_country": total,
        "held_out_contexts": len(predictions), "held_out_actions": sum(len(row["orders"]) for row in predictions),
        "elapsed_s": perf_counter() - started,
    })
    (args.output / "predictions.jsonl").write_text("".join(json.dumps(row) + "\n" for row in predictions),
                                                    encoding="utf-8")
    with (args.output / "paired.csv").open("w", encoding="utf-8", newline="") as handle:
        writer = csv.DictWriter(handle, fieldnames=list(rows[0]))
        writer.writeheader()
        writer.writerows(rows)
    print(json.dumps(total, indent=2))


if __name__ == "__main__":
    main()
