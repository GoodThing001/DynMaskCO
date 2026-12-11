"""Compare frozen R/RC rankers on the ten new VRPPDL development days."""

import argparse
import csv
import json
from pathlib import Path
from statistics import fmean
import sys
from time import perf_counter

HERE = Path(__file__).resolve().parent
ROUND01 = HERE.parent / "round01"
sys.path.insert(0, str(ROUND01))
from replay import TOP_K, design
from pairwise_replay import differences

import joblib
import numpy as np
import psutil

from neural_preference import PreferenceModel

TREE = ROUND01 / "pairwise_archive01"
NEURAL = HERE / "neural_pairwise01/archive"
CORPUS = HERE / "freight_actions01/actions.jsonl"
METHODS = ("distance", "economy", "tree_proxy", "tree_full", "neural_proxy", "neural_full")
LEARNED_DESIGNS = {"proxy": "learned_proxy", "full": "learned"}
TOLERANCE_U = 1e-7


def frozen_folds():
    models = {}
    artifacts = {}
    for name, keys in LEARNED_DESIGNS.items():
        for family, directory, extension, loader in (
            ("tree", TREE, "joblib", joblib.load), ("neural", NEURAL, "npz", PreferenceModel.load),
        ):
            method = f"{family}_{name}"
            paths = [directory / f"fold{fold}_{keys}.{extension}" for fold in (0, 1)]
            models[method] = tuple(loader(path) for path in paths)
            artifacts[method] = [path.relative_to(HERE.parent).as_posix() for path in paths]
    return models, artifacts


def context_scores(context, models):
    actions = context["actions"]
    scores = {method: -np.asarray([action[method] for action in actions])
              for method in ("distance", "economy")}
    for name, keys in LEARNED_DESIGNS.items():
        delta = differences(context, keys)
        slots = len(delta)
        flattened = delta.reshape(-1, delta.shape[-1])
        probabilities = np.mean([
            model.predict_proba(flattened)[:, 1].reshape(slots, slots) for model in models[f"tree_{name}"]
        ], axis=0)
        preference = (probabilities + 1.0 - probabilities.T) / 2.0
        scores[f"tree_{name}"] = preference.sum(axis=1)
        features = np.asarray([design(action, keys) for action in actions])
        scores[f"neural_{name}"] = np.mean([model.predict(features) for model in models[f"neural_{name}"]], axis=0)
    return scores


def evaluate(contexts, models):
    rows = []
    predictions = []
    for context in contexts:
        fields = {key: context[key] for key in ("case", "geometry", "country", "state", "bundle")}
        actions = context["actions"]
        truth = np.asarray([action["gain_U"] for action in actions])
        oracle = max(0.0, float(truth.max()))
        scores = context_scores(context, models)
        ranked = {method: np.argsort(-values, kind="stable") for method, values in scores.items()}
        predictions.append(dict(
            fields, orders=[action["order"] for action in actions], gain_U=truth.tolist(),
            scores={method: values.tolist() for method, values in scores.items()},
            ranked_original_indices_zero_based={method: indices.tolist() for method, indices in ranked.items()},
        ))
        for method in METHODS:
            for k in TOP_K:
                gain = max(0.0, float(truth[ranked[method][:k]].max()))
                rows.append(dict(fields, method=method, k=k, oracle_U=oracle, gain_U=gain,
                                 regret_U=oracle - gain))
    return rows, predictions


def summary(rows):
    by_case = {}
    for case in sorted({row["case"] for row in rows}):
        subset = [row for row in rows if row["case"] == case]
        by_case[case] = {"country": subset[0]["country"], "geometry": subset[0]["geometry"], "regret_U": {
            method: {k: fmean(row["regret_U"] for row in subset if row["method"] == method and row["k"] == k)
                     for k in TOP_K} for method in METHODS
        }}
    by_country = {}
    for country in sorted({day["country"] for day in by_case.values()}):
        days = [day for day in by_case.values() if day["country"] == country]
        by_country[country] = {method: {k: fmean(day["regret_U"][method][k] for day in days)
                                      for k in TOP_K} for method in METHODS}
    equal_country = {method: {k: fmean(country[method][k] for country in by_country.values()) for k in TOP_K}
                     for method in METHODS}
    case_wins = {method: {k: sum(day["regret_U"]["distance"][k] - day["regret_U"][method][k] > TOLERANCE_U
                                for day in by_case.values()) for k in TOP_K} for method in METHODS}
    return by_case, by_country, equal_country, case_wins


def main():
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument("--output", type=Path, required=True)
    args = parser.parse_args()
    psutil.Process().cpu_affinity([7])
    contexts = [json.loads(line) for line in CORPUS.read_text(encoding="utf-8").splitlines()]
    if len(contexts) != 40 or len({context["geometry"] for context in contexts}) != 10 or (
        any(len(context["actions"]) != 16 or context["case_identity"]["role"] != "development" for context in contexts)
    ):
        raise ValueError("Expected complete 40-pool VRPPDL development corpus")
    args.output.mkdir(parents=True, exist_ok=False)
    started = perf_counter()
    models, artifacts = frozen_folds()
    rows, predictions = evaluate(contexts, models)
    by_case, by_country, equal_country, case_wins = summary(rows)
    metrics = {
        "status": "COMPLETE",
        "evidence_role": "zero-shot fixed-pool transfer to new VRPPDL development days",
        "source": CORPUS.relative_to(HERE.parent).as_posix(),
        "ensemble": {
            "tree": "Arithmetic mean of both archive-fold win-probability matrices, then antisymmetric Borda scores.",
            "neural": "Arithmetic mean of both archive-fold raw action utilities.",
            "calibration": "None; original fold predictors and their fixed ensembles were used directly.",
        },
        "artifacts": artifacts,
        "contexts": len(contexts),
        "candidates_per_context": 16,
        "labeled_actions": sum(len(context["actions"]) for context in contexts),
        "exact_shortlist_lengths": TOP_K,
        "fallback": "Exact Split on the unedited order, defining zero gain.",
        "evaluation_unit": "Delivery day; average contexts within day, days within country, then countries equally.",
        "regret_U_by_case": by_case,
        "regret_U_by_country": by_country,
        "regret_U_equal_country": equal_country,
        "cases_improved_over_distance": case_wins,
        "logical_cpus": psutil.Process().cpu_affinity(),
        "elapsed_s": perf_counter() - started,
    }
    (args.output / "metrics.json").write_text(json.dumps(metrics, indent=2, allow_nan=False) + "\n", encoding="utf-8")
    with (args.output / "paired.csv").open("w", newline="", encoding="utf-8") as handle:
        writer = csv.DictWriter(handle, fieldnames=list(rows[0]))
        writer.writeheader()
        writer.writerows(rows)
    with (args.output / "predictions.jsonl").open("w", encoding="utf-8") as handle:
        for row in predictions:
            handle.write(json.dumps(row, allow_nan=False) + "\n")
    print(json.dumps(equal_country, indent=2))


if __name__ == "__main__":
    main()
