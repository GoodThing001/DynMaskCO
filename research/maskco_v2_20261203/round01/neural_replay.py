"""Compare small neural order rankers using the original geometry-held-out replay."""

import argparse
import csv
import json
from pathlib import Path
from time import perf_counter
import warnings

# replay fixes thread counts before importing NumPy or scikit-learn.
from replay import (
    METHODS, MODEL_FEATURES, TOP_K, ProfitTask, Scope, design, group_summary,
    identity, restricted_scope,
)
from directed_features import prepare_features

import joblib
import numpy as np
import sklearn
from sklearn.compose import TransformedTargetRegressor
from sklearn.exceptions import ConvergenceWarning
from sklearn.neural_network import MLPRegressor
from sklearn.pipeline import make_pipeline
from sklearn.preprocessing import StandardScaler


SEED = 12203
HIDDEN_LAYERS = (32, 16)
MAX_ITERATIONS = 300


def new_regressor():
    network = MLPRegressor(
        hidden_layer_sizes=HIDDEN_LAYERS,
        random_state=SEED,
        max_iter=MAX_ITERATIONS,
        early_stopping=False,
    )
    return TransformedTargetRegressor(
        regressor=make_pipeline(StandardScaler(), network),
        transformer=StandardScaler(),
    )


def fit_model(actions, method):
    estimator = new_regressor()
    with warnings.catch_warnings(record=True) as captured:
        warnings.simplefilter("always", ConvergenceWarning)
        estimator.fit(
            [design(action, method) for action in actions],
            [action["gain_U"] for action in actions],
        )
    network = estimator.regressor_.named_steps["mlpregressor"]
    convergence = [str(entry.message) for entry in captured
                   if issubclass(entry.category, ConvergenceWarning)]
    for entry in captured:
        if not issubclass(entry.category, ConvergenceWarning):
            warnings.warn(entry.message, entry.category, stacklevel=2)
    return estimator, {
        "inputs": network.n_features_in_,
        "iterations": network.n_iter_,
        "loss_standardized": float(network.loss_),
        "max_iterations_reached": network.n_iter_ == MAX_ITERATIONS,
        "convergence_warnings": convergence,
    }


def timed_prediction(model, task, context, method):
    start = perf_counter()
    scorer = prepare_features(task, context["base_order"])
    rows = []
    for action in context["actions"]:
        distance, economy, features = scorer(action["order"])
        rows.append(design({"distance": distance, "economy": economy, "features": features}, method))
    estimates = model.predict(rows)
    elapsed = perf_counter() - start
    archived_rows = [design(action, method) for action in context["actions"]]
    np.testing.assert_allclose(rows, archived_rows, rtol=0, atol=1e-12)
    return estimates, elapsed


def evaluate(contexts, tasks, output):
    groups = sorted({context["geometry"] for context in contexts})
    if len(groups) < 2:
        raise ValueError("Geometry-held-out evaluation requires at least two groups")
    rows, predictions, fits = [], [], []
    timings = {method: [] for method in MODEL_FEATURES}
    for fold, held_out in enumerate(groups, start=1):
        training = [action for context in contexts if context["geometry"] != held_out
                    for action in context["actions"]]
        models = {}
        for method in MODEL_FEATURES:
            model, fit = fit_model(training, method)
            model_path = f"fold{fold:02d}_{method}.joblib"
            joblib.dump(model, output / model_path)
            fit.update(geometry=held_out, method=method, artifact=model_path,
                       training_actions=len(training))
            fits.append(fit)
            models[method] = model
        for context in contexts:
            actions = context["actions"]
            if context["geometry"] != held_out or not actions:
                continue
            fields = {key: context[key] for key in ("geometry", "case", "state", "bundle")}
            true = np.asarray([action["gain_U"] for action in actions])
            ranks = {method: np.asarray([action[method] for action in actions])
                     for method in ("distance", "economy")}
            record = dict(fields, base_order=context["base_order"],
                          orders=[action["order"] for action in actions],
                          gain_U=true.tolist(), predictions_U={})
            for method, model in models.items():
                estimates, elapsed = timed_prediction(model, tasks[context["case"]], context, method)
                timings[method].append(elapsed)
                ranks[method] = -estimates
                record["predictions_U"][method] = estimates.tolist()
            predictions.append(record)
            oracle = max(0.0, float(true.max()))
            for method, rank in ranks.items():
                indices = np.argsort(rank, kind="stable")
                for k in TOP_K:
                    found = max(0.0, float(true[indices[:k]].max()))
                    rows.append(dict(fields, method=method, k=k, oracle_U=oracle,
                                     gain_U=found, regret_U=oracle - found))
    return rows, predictions, fits, timings


def main():
    folder = Path(__file__).resolve().parent
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument("--actions", type=Path, default=folder / "result01/actions.jsonl")
    parser.add_argument("--output", type=Path, default=folder / "neural_result01")
    args = parser.parse_args()
    contexts = [json.loads(line) for line in args.actions.read_text(encoding="utf-8").splitlines()]
    cases = sorted({context["case"] for context in contexts})
    scope = Scope("maskco_v2_round01_neural", frozenset(identity(case, 0, "train") for case in cases))
    args.output.mkdir(parents=True, exist_ok=False)
    started = perf_counter()
    with restricted_scope(scope):
        tasks = {case: ProfitTask(case, fold=0, role="train") for case in cases}
        rows, predictions, fits, timings = evaluate(contexts, tasks, args.output)
    summary = group_summary(rows)
    metrics = {
        "cases": cases,
        "geometry_groups": len(summary),
        "contexts": len(predictions),
        "labeled_moves": sum(len(record["orders"]) for record in predictions),
        "random_state": SEED,
        "hidden_layer_sizes": HIDDEN_LAYERS,
        "max_iter": MAX_ITERATIONS,
        "early_stopping": False,
        "numpy_version": np.__version__,
        "sklearn_version": sklearn.__version__,
        "model_fits": fits,
        "regret_U_by_geometry": summary,
        "regret_U_equal_geometry": {
            method: {k: float(np.mean([group[method][k] for group in summary.values()]))
                     for k in TOP_K}
            for method in METHODS
        },
        "feature_and_prediction_timing": {
            method: {"contexts": len(samples), "total_s": float(sum(samples)),
                     "median_ms_per_context": 1000.0 * float(np.median(samples))}
            for method, samples in timings.items()
        },
        "elapsed_s": perf_counter() - started,
    }
    (args.output / "metrics.json").write_text(json.dumps(metrics, indent=2) + "\n", encoding="utf-8")
    with (args.output / "paired.csv").open("w", encoding="utf-8", newline="") as handle:
        writer = csv.DictWriter(handle, fieldnames=list(rows[0]))
        writer.writeheader()
        writer.writerows(rows)
    with (args.output / "predictions.jsonl").open("w", encoding="utf-8") as handle:
        for record in predictions:
            handle.write(json.dumps(record) + "\n")
    print(json.dumps(metrics, indent=2))


if __name__ == "__main__":
    main()
