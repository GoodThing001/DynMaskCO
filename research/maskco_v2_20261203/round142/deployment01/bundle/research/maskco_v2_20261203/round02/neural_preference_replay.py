"""Fit compact neural preferences on the two archived development replays."""

import argparse
import csv
import json
from pathlib import Path
import sys
from time import perf_counter

# replay constrains BLAS thread counts before importing NumPy.
ROUND01 = Path(__file__).resolve().parent.parent / "round01"
sys.path.insert(0, str(ROUND01))
from replay import METHODS, MODEL_FEATURES, TOP_K, design, group_summary

import numpy as np

from neural_preference import PreferenceModel


SEED = 12204
WIDTH = 16
EPOCHS = 300
LEARNING_RATE = 0.01
L2 = 1e-3
TIE_TOLERANCE = 1e-7
BETA1 = 0.9
BETA2 = 0.999


def pair_weights_for_pool(gaps, mass, economic):
    """Split a fixed pool's mass across its strictly ordered pairs."""
    if economic:
        return mass * (gaps / gaps.sum())
    return np.full(len(gaps), mass / len(gaps))


def training_pairs(contexts, method, *, economic=False):
    vectors, winners, losers, weights = [], [], [], []
    offset = 0
    for context in contexts:
        actions = context["actions"]
        utility = np.asarray([action["gain_U"] for action in actions])
        winner, loser = np.nonzero(utility[:, None] - utility[None, :] > TIE_TOLERANCE)
        if len(winner):
            # Once per unordered strict preference, with total weight 1 per pool.
            vectors.extend(design(action, method) for action in actions)
            winners.append(winner + offset)
            losers.append(loser + offset)
            gaps = utility[winner] - utility[loser]
            weights.append(pair_weights_for_pool(gaps, 1.0, economic))
            offset += len(actions)
    pair_weights = np.concatenate(weights) / len(weights)
    return np.asarray(vectors), np.concatenate(winners), np.concatenate(losers), pair_weights, len(weights)


def loss_and_gradients(X, winner, loser, pair_weight, parameters):
    hidden_weights, hidden_bias, output_weights = parameters
    hidden = np.tanh(X @ hidden_weights + hidden_bias)
    score = hidden @ output_weights
    difference = score[winner] - score[loser]
    loss = pair_weight @ np.logaddexp(0.0, -difference)
    regularization = 0.5 * L2 * (np.sum(hidden_weights**2) + np.sum(output_weights**2))
    difference_gradient = -pair_weight * np.exp(-np.logaddexp(0.0, difference))
    score_gradient = (
        np.bincount(winner, weights=difference_gradient, minlength=len(X))
        - np.bincount(loser, weights=difference_gradient, minlength=len(X))
    )
    hidden_gradient = score_gradient[:, None] * output_weights * (1.0 - hidden**2)
    gradients = (
        X.T @ hidden_gradient + L2 * hidden_weights,
        hidden_gradient.sum(axis=0),
        hidden.T @ score_gradient + L2 * output_weights,
    )
    accuracy = pair_weight @ (1.0 * (difference > 0.0) + 0.5 * (difference == 0.0))
    return float(loss + regularization), float(accuracy), gradients


def feature_scaling(X):
    mean, scale = X.mean(axis=0), X.std(axis=0)
    # Repeated non-integer constants can have nonzero std from a rounded mean.
    constant = np.ptp(X, axis=0) == 0.0
    mean[constant] = X[0, constant]
    scale[constant] = 1.0
    return mean, scale


def optimize(inputs, objective):
    rng = np.random.default_rng(SEED)
    parameters = (
        rng.normal(scale=(1 / inputs) ** 0.5, size=(inputs, WIDTH)),
        np.zeros(WIDTH),
        rng.normal(scale=(1 / WIDTH) ** 0.5, size=WIDTH),
    )
    first_moment = [np.zeros_like(value) for value in parameters]
    second_moment = [np.zeros_like(value) for value in parameters]
    trace = []
    for epoch in range(EPOCHS + 1):
        diagnostics, gradients = objective(parameters)
        if epoch % 25 == 0:
            trace.append({
                "epoch": epoch, **diagnostics,
                "gradient_norm": float(np.sqrt(sum(np.sum(g**2) for g in gradients))),
            })
        if epoch == EPOCHS:
            break
        step = epoch + 1
        for value, gradient, first, second in zip(parameters, gradients, first_moment, second_moment):
            first *= BETA1
            first += (1.0 - BETA1) * gradient
            second *= BETA2
            second += (1.0 - BETA2) * gradient**2
            corrected_first = first / (1.0 - BETA1**step)
            corrected_second = second / (1.0 - BETA2**step)
            value -= LEARNING_RATE * corrected_first / (np.sqrt(corrected_second) + 1e-8)
    return parameters, trace


def fit(contexts, method):
    X, winner, loser, pair_weight, used_contexts = training_pairs(contexts, method)
    mean, scale = feature_scaling(X)
    X = (X - mean) / scale

    def objective(parameters):
        loss, accuracy, gradients = loss_and_gradients(X, winner, loser, pair_weight, parameters)
        return {"regularized_log_loss": loss, "pair_accuracy": accuracy}, gradients

    parameters, trace = optimize(X.shape[1], objective)
    model = PreferenceModel(mean, scale, *parameters)
    return model, {
        "inputs": X.shape[1], "parameters": sum(v.size for v in parameters),
        "training_contexts": len(contexts), "informative_contexts": used_contexts,
        "training_actions": len(X), "training_pairs": len(winner), "loss_trace": trace,
    }


def evaluate(contexts, output):
    rows, predictions, fits = [], [], []
    timings = {method: [] for method in MODEL_FEATURES}
    geometries = sorted({context["geometry"] for context in contexts})
    for fold, held_out in enumerate(geometries):
        training_contexts = [c for c in contexts if c["geometry"] != held_out]
        models = {}
        for method in MODEL_FEATURES:
            model, diagnostics = fit(training_contexts, method)
            artifact = f"fold{fold}_{method}.npz"
            model.save(output / artifact)
            fits.append(dict(diagnostics, geometry=held_out, method=method, artifact=artifact))
            models[method] = model
        for context in contexts:
            actions = context["actions"]
            if context["geometry"] != held_out or not actions:
                continue
            fields = {key: context[key] for key in ("geometry", "case", "state", "bundle")}
            true = np.asarray([a["gain_U"] for a in actions])
            ranks = {method: np.asarray([a[method] for a in actions])
                     for method in ("distance", "economy")}
            record = dict(fields, orders=[a["order"] for a in actions],
                          gain_U=true.tolist(), utility={})
            for method, model in models.items():
                # Same prepared candidate features as the prior pairwise tree.
                started = perf_counter()
                scores = model.predict([design(action, method) for action in actions])
                timings[method].append(perf_counter() - started)
                ranks[method] = -scores
                record["utility"][method] = scores.tolist()
            predictions.append(record)
            oracle = max(0.0, float(true.max()))
            for method, rank in ranks.items():
                order = np.argsort(rank, kind="stable")
                for k in TOP_K:
                    gain = max(0.0, float(true[order[:k]].max()))
                    rows.append(dict(fields, method=method, k=k, oracle_U=oracle,
                                     gain_U=gain, regret_U=oracle - gain))
    return rows, predictions, fits, timings


def run_dataset(actions_file, output):
    contexts = [json.loads(line) for line in actions_file.read_text(encoding="utf-8").splitlines()]
    output.mkdir()
    started = perf_counter()
    rows, predictions, fits, timings = evaluate(contexts, output)
    summary = group_summary(rows)
    metrics = {
        "evidence_role": "repeated development panel; leave-one-geometry-out",
        "cases": sorted({context["case"] for context in contexts}),
        "contexts": len(contexts),
        "labeled_actions": sum(len(c["actions"]) for c in contexts),
        "geometry_groups": len(summary),
        "fixed_optimizer": {
            "seed": SEED, "width": WIDTH, "epochs": EPOCHS, "learning_rate": LEARNING_RATE,
            "l2_weight_penalty": L2, "tie_tolerance_U": TIE_TOLERANCE,
        },
        "regret_U_by_geometry": summary,
        "regret_U_equal_geometry": {
            method: {k: float(np.mean([group[method][k] for group in summary.values()]))
                     for k in TOP_K}
            for method in METHODS
        },
        "prepared_design_and_prediction_timing": {
            method: {"contexts": len(samples), "total_s": float(sum(samples)),
                     "median_ms_per_context": 1000.0 * float(np.median(samples))}
            for method, samples in timings.items()
        },
        "fits": fits,
        "elapsed_s": perf_counter() - started,
    }
    (output / "metrics.json").write_text(json.dumps(metrics, indent=2) + "\n", encoding="utf-8")
    with (output / "paired.csv").open("w", encoding="utf-8", newline="") as handle:
        writer = csv.DictWriter(handle, fieldnames=list(rows[0]))
        writer.writeheader()
        writer.writerows(rows)
    with (output / "predictions.jsonl").open("w", encoding="utf-8") as handle:
        for record in predictions:
            handle.write(json.dumps(record) + "\n")
    return metrics


def main():
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument("--output", type=Path, default=Path(__file__).parent / "neural_pairwise01")
    args = parser.parse_args()
    args.output.mkdir(parents=True, exist_ok=False)
    for name, source in (("local", "result01"), ("archive", "archive_result01")):
        results = run_dataset(ROUND01 / source / "actions.jsonl", args.output / name)
        print(name, "geometry-equal regret (U):",
              json.dumps(results["regret_U_equal_geometry"]), flush=True)


if __name__ == "__main__":
    main()
