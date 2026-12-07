"""Compare pointwise signed-gain regression with pairwise economic preferences."""

import argparse
import csv
import json
from pathlib import Path
from time import perf_counter

from neural_preference_replay import (
    EPOCHS, L2, LEARNING_RATE, ROUND01, SEED, TIE_TOLERANCE, TOP_K, WIDTH,
    PreferenceModel, design, feature_scaling, np, optimize,
)


METHODS = ("pairwise", "pointwise")


def pointwise_loss(X, targets, weights, parameters):
    hidden_weights, hidden_bias, output_weights = parameters
    hidden = np.tanh(X @ hidden_weights + hidden_bias)
    residual = hidden @ output_weights - targets
    mse = weights @ residual**2
    penalty = 0.5 * L2 * (np.sum(hidden_weights**2) + np.sum(output_weights**2))
    score_gradient = weights * residual
    hidden_gradient = score_gradient[:, None] * output_weights * (1.0 - hidden**2)
    gradients = (
        X.T @ hidden_gradient + L2 * hidden_weights,
        hidden_gradient.sum(axis=0),
        hidden.T @ score_gradient + L2 * output_weights,
    )
    return {"regularized_loss": float(0.5 * mse + penalty), "standardized_mse": float(mse)}, gradients


def fit_pointwise(contexts):
    vectors, targets, weights = [], [], []
    for context in contexts:
        actions = context["actions"]
        gain = [a["gain_U"] for a in actions]
        if not gain or max(gain) - min(gain) <= TIE_TOLERANCE:
            continue
        vectors.extend(design(a, "learned") for a in actions)
        targets.extend(gain)
        weights.append(np.full(len(actions), 1.0 / len(actions)))
    X, y = np.asarray(vectors), np.asarray(targets)
    w = np.concatenate(weights) / len(weights)
    mean, scale = feature_scaling(X)
    standardized = (X - mean) / scale
    target_mean = w @ y
    target_scale = np.sqrt(w @ (y - target_mean)**2)
    target = (y - target_mean) / target_scale

    def objective(parameters):
        return pointwise_loss(standardized, target, w, parameters)

    parameters, trace = optimize(X.shape[1], objective)
    return PreferenceModel(mean, scale, *parameters), {
        "training_actions": len(y), "informative_contexts": len(weights),
        "target_mean_U": float(target_mean), "target_scale_U": float(target_scale), "loss_trace": trace,
    }


def evaluate(contexts, output, reference):
    prior = json.loads((reference / "metrics.json").read_text(encoding="utf-8"))
    folds = sorted({c["geometry"] for c in contexts})
    fits = {f["geometry"]: f for f in prior["fits"] if f["method"] == "learned"}
    artifacts, rows, predictions = [], [], []
    timings = {method: [] for method in METHODS}
    for fold, held_out in enumerate(folds):
        training = [c for c in contexts if c["geometry"] != held_out]
        pointwise, fit = fit_pointwise(training)
        pairwise = PreferenceModel.load(reference / fits[held_out]["artifact"])
        np.testing.assert_allclose(pointwise.mean, pairwise.mean, rtol=0, atol=1e-12)
        np.testing.assert_allclose(pointwise.scale, pairwise.scale, rtol=0, atol=1e-12)
        if fit["training_actions"] != fits[held_out]["training_actions"]:
            raise ValueError("Paired and pointwise models did not train on the same actions")
        name = f"fold{fold}_pointwise.npz"
        pointwise.save(output / name)
        artifacts.append(dict(fit, geometry=held_out, artifact=name))
        models = {"pairwise": pairwise, "pointwise": pointwise}
        for context in contexts:
            if context["geometry"] != held_out or not context["actions"]:
                continue
            actions = context["actions"]
            truth = np.asarray([a["gain_U"] for a in actions])
            X = np.asarray([design(a, "learned") for a in actions])
            fields = {key: context[key] for key in ("geometry", "case", "state", "bundle")}
            record = dict(fields, orders=[a["order"] for a in actions], gain_U=truth.tolist(),
                          utility={})
            oracle = max(0.0, float(truth.max()))
            timing_order = METHODS if len(predictions) % 2 == 0 else reversed(METHODS)
            for method in timing_order:
                started = perf_counter()
                score = models[method].predict(X)
                timings[method].append(perf_counter() - started)
                record["utility"][method] = score.tolist()
                order = np.argsort(-score, kind="stable")
                for k in TOP_K:
                    found = max(0.0, float(truth[order[:k]].max()))
                    rows.append(dict(fields, method=method, k=k, oracle_U=oracle,
                                     gain_U=found, regret_U=oracle - found))
            predictions.append(record)
    return rows, predictions, artifacts, timings, prior


def average_regret(rows):
    geometries = sorted({row["geometry"] for row in rows})
    groups = {}
    for geometry in geometries:
        subset = [row for row in rows if row["geometry"] == geometry]
        cases = sorted({row["case"] for row in subset})
        groups[geometry] = {}
        for method in METHODS:
            regret = {}
            for k in TOP_K:
                by_case = [
                    np.mean([row["regret_U"] for row in subset
                             if row["case"] == case and row["method"] == method and row["k"] == k])
                    for case in cases
                ]
                regret[k] = float(np.mean(by_case))
            groups[geometry][method] = regret
    aggregate = {
        method: {k: float(np.mean([groups[g][method][k] for g in geometries])) for k in TOP_K}
        for method in METHODS
    }
    return groups, aggregate


def run(actions_file, output, reference):
    contexts = [json.loads(line) for line in actions_file.read_text(encoding="utf-8").splitlines()]
    output.mkdir()
    started = perf_counter()
    rows, predictions, fits, timings, prior = evaluate(contexts, output, reference)
    groups, aggregate = average_regret(rows)
    for geometry, result in groups.items():
        expected = prior["regret_U_by_geometry"][geometry]["learned"]
        np.testing.assert_allclose([result["pairwise"][k] for k in TOP_K],
                                   [expected[str(k)] for k in TOP_K], rtol=0, atol=1e-12)
    metrics = {
        "evidence_role": "repeated development panel; leave-one-geometry-out",
        "contexts": len(contexts),
        "labeled_actions": sum(len(c["actions"]) for c in contexts),
        "geometry_groups": len(groups),
        "fixed_optimizer": {
            "seed": SEED, "width": WIDTH, "epochs": EPOCHS, "learning_rate": LEARNING_RATE,
            "l2_weight_penalty": L2, "tie_tolerance_U": TIE_TOLERANCE,
        },
        "fits": fits,
        "regret_U_by_geometry": groups,
        "regret_U_equal_geometry": aggregate,
        "prepared_matrix_prediction_timing": {
            method: {"contexts": len(samples), "total_s": float(sum(samples)),
                     "median_ms_per_context": 1000.0 * float(np.median(samples))}
            for method, samples in timings.items()
        },
        "elapsed_s": perf_counter() - started,
    }
    (output / "metrics.json").write_text(json.dumps(metrics, indent=2) + "\n", encoding="utf-8")
    (output / "predictions.jsonl").write_text(
        "".join(json.dumps(row) + "\n" for row in predictions), encoding="utf-8",
    )
    with (output / "paired.csv").open("w", encoding="utf-8", newline="") as handle:
        writer = csv.DictWriter(handle, fieldnames=list(rows[0]))
        writer.writeheader()
        writer.writerows(rows)
    return metrics


def main():
    parser = argparse.ArgumentParser(description=__doc__)
    folder = Path(__file__).resolve().parent
    parser.add_argument("--output", type=Path, default=folder / "objective_ablation01")
    args = parser.parse_args()
    args.output.mkdir(parents=True, exist_ok=False)
    for name, source in (("local", "result01"), ("archive", "archive_result01")):
        metrics = run(ROUND01 / source / "actions.jsonl", args.output / name,
                      folder / "neural_pairwise01" / name)
        print(name, json.dumps(metrics["regret_U_equal_geometry"]), flush=True)


if __name__ == "__main__":
    main()
