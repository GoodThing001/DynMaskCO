"""Run the held-day route context ablation without evaluating candidate solutions."""

import argparse
from collections import Counter
import csv
import json
from pathlib import Path
from statistics import fmean
from time import perf_counter

from route_context_data import HERE, np, prepare_data
from route_conditioned import RouteUtility, input_features
from neural_preference_replay import feature_scaling
from state_search import psutil


MODES = ("delta", "flat", "shared")
METHODS = ("distance", "economy", *MODES)
K = (1, 4, 8)
SEED = 12224
EPOCHS = 300
RATE = 0.01
L2 = 0.001
EPS = 1e-7


def training_arrays(sources):
    delta, nodes, winners, losers, weights = [], [], [], [], []
    offset = 0
    for source in sources:
        eligible = []
        for context in source:
            gains = context["gain"]
            win, lose = np.nonzero(gains[:, None] - gains[None, :] > EPS)
            if len(win):
                eligible.append((context, win, lose))
        cases = Counter(context["case"] for context, _, _ in eligible)
        for context, win, lose in eligible:
            delta.append(context["delta"])
            nodes.append(context["nodes"])
            winners.append(win + offset)
            losers.append(lose + offset)
            mass = 0.5 / len(cases) / cases[context["case"]]
            gap = context["gain"][win] - context["gain"][lose]
            weights.append(mass * gap / gap.sum())
            offset += len(context["gain"])
    return tuple(np.concatenate(arrays) for arrays in (delta, nodes, winners, losers, weights))


def initialize(mode):
    rng = np.random.default_rng(SEED)
    act = rng.normal(scale=1 / np.sqrt(12), size=(12, 16))
    out = rng.normal(scale=0.25, size=16)
    hidden_weights = np.concatenate((act, np.zeros(({"delta": 0, "flat": 30, "shared": 40}[mode], 16))))
    encoder = rng.normal(scale=1 / np.sqrt(6), size=(6, 8)) if mode == "shared" else np.empty((0, 0))
    return hidden_weights, np.zeros(16), out, encoder, np.zeros(encoder.shape[1])


def objective(mode, delta, nodes, winner, loser, weights, parameters):
    W, bias, out, encoder, encoder_bias = parameters
    X, encoded = input_features(delta, nodes, encoder, encoder_bias, mode)
    hidden = np.tanh(X @ W + bias)
    score = hidden @ out
    gap = score[winner] - score[loser]
    penalty = 0.5 * L2 * (np.sum(W**2) + np.sum(out**2) + np.sum(encoder**2))
    loss = weights @ np.logaddexp(0.0, -gap) + penalty
    pair_gradient = -weights * np.exp(-np.logaddexp(0.0, gap))
    score_gradient = (
        np.bincount(winner, weights=pair_gradient, minlength=len(X))
        - np.bincount(loser, weights=pair_gradient, minlength=len(X))
    )
    hidden_gradient = score_gradient[:, None] * out * (1.0 - hidden**2)
    d_encoder, d_encoder_bias = np.zeros_like(encoder), np.zeros_like(encoder_bias)
    if encoded is not None:
        d_encoded = (hidden_gradient @ W[12:].T).reshape(encoded.shape) * (1.0 - encoded**2)
        d_flat = d_encoded.reshape(-1, 8)
        d_encoder = nodes.reshape(-1, 6).T @ d_flat + L2 * encoder
        d_encoder_bias = d_flat.sum(axis=0)
    accuracy = weights @ ((gap > 0.0) + 0.5 * (gap == 0.0))
    return float(loss), float(accuracy), (
        X.T @ hidden_gradient + L2 * W, hidden_gradient.sum(axis=0),
        hidden.T @ score_gradient + L2 * out, d_encoder, d_encoder_bias,
    )


def train(mode, arrays):
    delta, nodes, winner, loser, weights = arrays
    center, scale = feature_scaling(delta)
    node_center, node_scale = feature_scaling(nodes.reshape(-1, 6))
    delta = (delta - center) / scale
    nodes = (nodes - node_center) / node_scale
    parameters = initialize(mode)
    m = [np.zeros_like(value) for value in parameters]
    v = [np.zeros_like(value) for value in parameters]
    trace = []
    for epoch in range(EPOCHS + 1):
        loss, accuracy, gradients = objective(mode, delta, nodes, winner, loser, weights, parameters)
        if epoch % 25 == 0:
            trace.append({"epoch": epoch, "loss": loss, "weighted_pair_accuracy": accuracy,
                          "gradient_norm": float(np.sqrt(sum(np.sum(g**2) for g in gradients)))})
        if epoch == EPOCHS:
            break
        step = epoch + 1
        for value, gradient, mt, vt in zip(parameters, gradients, m, v):
            mt *= 0.9
            mt += 0.1 * gradient
            vt *= 0.999
            vt += 0.001 * gradient**2
            value -= RATE * (mt / (1.0 - 0.9**step)) / (np.sqrt(vt / (1.0 - 0.999**step)) + 1e-8)
    model = RouteUtility(mode, center, scale, node_center, node_scale, *parameters)
    return model, {"trace": trace, "parameters": sum(value.size for value in parameters)}


def gradient_check(context):
    idx = np.arange(7)
    d, x, y = context["delta"][idx], context["nodes"][idx], context["gain"][idx]
    d = (d - d.mean(axis=0)) / np.maximum(1.0, d.std(axis=0))
    win, lose = np.nonzero(y[:, None] - y[None, :] > EPS)
    assert len(win) > 0
    gap = y[win] - y[lose]
    w = gap / gap.sum()
    report = {}
    eps = 1e-6
    for mode in MODES:
        parameters = initialize(mode)
        # Nonzero context head weights exercise the encoder gradient.
        parameters[0][12:] = np.random.default_rng(SEED + 1).normal(scale=0.1, size=parameters[0][12:].shape)
        _, _, analytic = objective(mode, d, x, win, lose, w, parameters)
        error = 0.0
        for parameter, gradient in zip(parameters, analytic):
            for index in np.ndindex(parameter.shape):
                value = parameter[index]
                parameter[index] = value + eps
                high = objective(mode, d, x, win, lose, w, parameters)[0]
                parameter[index] = value - eps
                low = objective(mode, d, x, win, lose, w, parameters)[0]
                parameter[index] = value
                error = max(error, abs((high - low) / (2 * eps) - gradient[index]))
        if error > 1e-8:
            raise ValueError(f"Invalid analytic gradient for {mode}: {error}")
        report[mode] = error
    return report


def key(row):
    return row["case"], row["state"], json.dumps(row["bundle"])


def predict(context, models):
    delta, nodes, truth = (context[name] for name in ("delta", "nodes", "gain"))
    fields = {name: context[name] for name in ("case", "state", "bundle", "country", "source_delivery_day", "geometry")}
    values = {"distance": -delta[:, 0], "economy": -delta[:, 1], **{
        name: model.predict(delta, nodes) for name, model in models.items()
    }}
    oracle = max(0.0, float(truth.max()))
    rows = []
    for method, score in values.items():
        order = np.argsort(-score, kind="stable")
        for k in K:
            best = max(0.0, float(truth[order[:k]].max()))
            rows.append(dict(fields, method=method, k=k, regret_U=oracle - best, gain_U=best))
    return rows, dict(fields, labels_U=truth.tolist(), scores={name: score.tolist() for name, score in values.items()})


def summarize(rows):
    days = {}
    for day in sorted({row["source_delivery_day"] for row in rows}):
        selected = [row for row in rows if row["source_delivery_day"] == day]
        days[day] = dict(country=selected[0]["country"], regret_U={
            m: {k: fmean(row["regret_U"] for row in selected if row["method"] == m and row["k"] == k)
                for k in K}
            for m in METHODS
        })
    def average(groups):
        return {m: {k: fmean(group[m][k] for group in groups) for k in K} for m in METHODS}
    countries = {c: average([day["regret_U"] for day in days.values() if day["country"] == c])
                 for c in ("BE", "NL")}
    return days, countries, average(list(countries.values()))


def aliases(contexts, predictions):
    index = {key(row): row for row in contexts}
    estimated = {key(row): row for row in predictions}
    evidence = json.loads((HERE.parent / "round04/context_identifiability01/metrics.json").read_text(encoding="utf-8"))
    result = []
    for pair in evidence["pairs"]:
        if pair["left"]["source"] != "freight_customer" or pair["right"]["source"] != "freight_customer":
            continue
        left, right = pair["left"], pair["right"]
        a, b = key(left), key(right)
        ia, ib = left["candidate_index_zero_based"], right["candidate_index_zero_based"]
        l, r = index[a], index[b]
        raw_difference = float(np.max(np.abs(l["delta"][ia] - r["delta"][ib])))
        physical_difference = float(np.max(np.abs(l["nodes"][ia] - r["nodes"][ib])))
        result.append({
            "case": left["case"], "left": [left["bundle"], ia], "right": [right["bundle"], ib],
            "gain_U": [left["gain_U"], right["gain_U"]], "maximum_delta_difference": raw_difference,
            "maximum_physical_difference": physical_difference,
            "raw_scores": {name: [estimated[a]["scores"][name][ia], estimated[b]["scores"][name][ib]]
                           for name in MODES},
        })
    return result


def dump(path, value):
    path.write_text(json.dumps(value, indent=2, allow_nan=False) + "\n", encoding="utf-8")


def main():
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument("--output", type=Path, default=HERE / "route_context01")
    args = parser.parse_args()
    psutil.Process().cpu_affinity([5])
    args.output.mkdir(parents=True, exist_ok=False)
    started = perf_counter()
    old, freight = prepare_data()
    sample = next(row for row in freight if np.ptp(row["gain"][:7]) > EPS)
    checks = gradient_check(sample)
    dump(args.output / "gradient.json", checks)
    print("Gradient finite-difference errors:", checks, flush=True)
    prepared = [dict(c, **{k: c[k].tolist() for k in ("delta", "nodes", "vertices", "gain")}) for c in old + freight]
    (args.output / "contexts.jsonl").write_text(
        "".join(json.dumps(row, allow_nan=False) + "\n" for row in prepared), encoding="utf-8",
    )
    days = sorted({row["source_delivery_day"] for row in freight})
    folds, rows, predictions = [], [], []
    n_reloaded = 0
    for day in days:
        test = [row for row in freight if row["source_delivery_day"] == day]
        training = [row for row in freight if row["source_delivery_day"] != day]
        heldout, = {row["geometry"] for row in test}
        if heldout in {row["geometry"] for row in old + training}:
            raise ValueError("A holdout geometry entered route-context training")
        arrays = training_arrays((old, training))
        np.testing.assert_allclose(arrays[-1].sum(), 1.0, atol=1e-12, rtol=0)
        fit_dir = args.output / day
        fit_dir.mkdir()
        models, fits = {}, {}
        for mode in MODES:
            model, result = train(mode, arrays)
            path = fit_dir / f"{mode}.npz"
            model.save(path)
            models[mode] = RouteUtility.load(path)
            for context in test:
                d, x = context["delta"], context["nodes"]
                np.testing.assert_allclose(model.predict(d, x), models[mode].predict(d, x), atol=1e-12, rtol=0)
                n_reloaded += len(d)
            fits[mode] = dict(result, artifact=path.name)
        folds.append({"held_out_day": day, "held_out_geometry": heldout,
                      "training_freight_days": sorted(set(days) - {day}),
                      "training_actions": len(arrays[0]), "training_pairs": len(arrays[2]), "fits": fits})
        for context in test:
            paired, prediction = predict(context, models)
            rows.extend(paired)
            predictions.append(prediction)
        print(f"Completed {day}", flush=True)
    by_day, by_country, aggregate = summarize(rows)
    alias_rows = aliases(freight, predictions)
    dump(args.output / "aliases.json", alias_rows)
    dump(args.output / "metrics.json", {
        "evidence_role": "repeated development days; held-out day and geometry; known current parents",
        "contexts": len(freight), "actions": sum(len(row["gain"]) for row in freight),
        "old_contexts": len(old), "old_actions": sum(len(row["gain"]) for row in old),
        "folds": folds, "rematerialized_predictions": n_reloaded,
        "checked_alias_pairs": len(alias_rows),
        "alias_pairs_physically_separated": sum(r["maximum_physical_difference"] > 1e-8 for r in alias_rows),
        "regret_U_by_day": by_day, "regret_U_by_country": by_country, "regret_U_equal_country": aggregate,
        "elapsed_s": perf_counter() - started,
    })
    (args.output / "predictions.jsonl").write_text(
        "".join(json.dumps(row, allow_nan=False) + "\n" for row in predictions), encoding="utf-8",
    )
    with (args.output / "paired.csv").open("w", newline="", encoding="utf-8") as handle:
        writer = csv.DictWriter(handle, fieldnames=list(rows[0]))
        writer.writeheader()
        writer.writerows(rows)
    print(json.dumps(aggregate, indent=2))


if __name__ == "__main__":
    main()
