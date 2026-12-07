"""Rank actions by within-context preferences with geometry-separated training."""

import argparse
import csv
import json
from pathlib import Path
from time import perf_counter

from replay import TOP_K, design, group_summary

import joblib
import numpy as np
from sklearn.ensemble import HistGradientBoostingClassifier


def differences(context, method):
    actions = context["actions"]
    matrix = np.asarray([design(action, method) for action in actions])
    return matrix[:, None, :] - matrix[None, :, :]


def evaluate(contexts, output):
    rows = []
    predictions = []
    times = []
    for fold, geometry in enumerate(sorted({c["geometry"] for c in contexts})):
        training = [c for c in contexts if c["geometry"] != geometry]
        for method in ("learned_proxy", "learned"):
            vectors, targets, weights = [], [], []
            for context in training:
                truth = np.asarray([a["gain_U"] for a in context["actions"]])
                delta = truth[:, None] - truth[None, :]
                informative = abs(delta) > 1e-7
                count = informative.sum()
                if count:
                    vectors.extend(differences(context, method)[informative])
                    targets.extend((delta[informative] > 0).astype(int))
                    weights.extend(np.full(count, 1.0 / count))
            weights = np.asarray(weights) * len(weights) / sum(weights)
            model = HistGradientBoostingClassifier(max_iter=60, max_leaf_nodes=7,
                                                   min_samples_leaf=16, random_state=12203)
            model.fit(vectors, targets, sample_weight=weights)
            joblib.dump(model, output / f"fold{fold}_{method}.joblib")
            for context in contexts:
                if context["geometry"] != geometry:
                    continue
                started = perf_counter()
                delta = differences(context, method)
                size = len(delta)
                probabilities = model.predict_proba(delta.reshape(-1, delta.shape[-1]))[:, 1].reshape(size, size)
                # Antisymmetric preference probabilities give every comparison
                # equal weight even when the classifier is imperfectly symmetric.
                preference = (probabilities + 1.0 - probabilities.T) / 2.0
                scores = preference.sum(axis=1)
                times.append(perf_counter() - started)
                fields = {k: context[k] for k in ("case", "geometry", "state", "bundle")}
                predictions.append(dict(fields, method=method, scores=scores.tolist()))
                truth = np.asarray([a["gain_U"] for a in context["actions"]])
                oracle = max(0.0, float(truth.max()))
                selected = np.argsort(-scores, kind="stable")
                for k in TOP_K:
                    gain = max(0.0, float(truth[selected[:k]].max()))
                    rows.append(dict(fields, method=method, k=k, oracle_U=oracle,
                                     gain_U=gain, regret_U=oracle - gain))
    # group_summary also expects the fixed non-learning controls.
    for context in contexts:
        truth = np.asarray([a["gain_U"] for a in context["actions"]])
        oracle = max(0.0, float(truth.max()))
        fields = {k: context[k] for k in ("case", "geometry", "state", "bundle")}
        for method in ("distance", "economy"):
            selected = np.argsort([a[method] for a in context["actions"]], kind="stable")
            for k in TOP_K:
                gain = max(0.0, float(truth[selected[:k]].max()))
                rows.append(dict(fields, method=method, k=k, oracle_U=oracle,
                                 gain_U=gain, regret_U=oracle - gain))
    return rows, predictions, times


def main():
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument("--actions", type=Path, required=True)
    parser.add_argument("--output", type=Path, required=True)
    args = parser.parse_args()
    contexts = [json.loads(line) for line in args.actions.read_text(encoding="utf-8").splitlines()]
    args.output.mkdir(parents=True, exist_ok=False)
    started = perf_counter()
    rows, predictions, times = evaluate(contexts, args.output)
    summary = group_summary(rows)
    metrics = {"contexts": len(contexts), "regret_U_by_geometry": summary,
               "regret_U_equal_geometry": {
                   method: {k: float(np.mean([group[method][k] for group in summary.values()])) for k in TOP_K}
                   for method in ("distance", "economy", "learned_proxy", "learned")},
               "elapsed_s": perf_counter() - started,
               "pairwise_prediction_total_s": sum(times),
               "pairwise_prediction_median_ms": float(np.median(times) * 1000)}
    (args.output / "metrics.json").write_text(json.dumps(metrics, indent=2) + "\n", encoding="utf-8")
    with (args.output / "paired.csv").open("w", newline="", encoding="utf-8") as handle:
        writer = csv.DictWriter(handle, fieldnames=list(rows[0]))
        writer.writeheader()
        writer.writerows(rows)
    (args.output / "predictions.jsonl").write_text("".join(json.dumps(row) + "\n" for row in predictions), encoding="utf-8")
    print(json.dumps(metrics, indent=2))


if __name__ == "__main__":
    main()
