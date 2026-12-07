"""Evaluate multi-geometry action preference training with held-out delivery days."""

import argparse
from collections import Counter
import csv
import json
from pathlib import Path
from statistics import fmean
from time import perf_counter

from neural_preference_replay import (
    EPOCHS, L2, LEARNING_RATE, ROUND01, SEED, TOP_K, WIDTH, PreferenceModel,
    design, feature_scaling, loss_and_gradients, np, optimize, pair_weights_for_pool,
)
from freight_transfer import (
    CORPUS, LEARNED_DESIGNS, METHODS as TRANSFER_METHODS, TOLERANCE_U,
    context_scores, frozen_folds,
)

import joblib
import psutil
from sklearn.ensemble import HistGradientBoostingClassifier


HERE = Path(__file__).resolve().parent
ARCHIVE = ROUND01 / "archive_result01/actions.jsonl"
FAMILIES = ("neural", "tree")
NEW_METHODS = tuple(f"{prefix}_{family}_{variant}"
                    for prefix in ("matched_old", "mixed")
                    for family in FAMILIES for variant in LEARNED_DESIGNS)
METHODS = (*TRANSFER_METHODS, *NEW_METHODS)


def make_pairs(sources, method, *, economic=False):
    vectors, winners, losers, weights = [], [], [], []
    source_meta = {}
    offset = 0
    source_weight = 1.0 / len(sources)
    for source, contexts in sources.items():
        informative = []
        for context in contexts:
            actions = context["actions"]
            truth = np.asarray([action["gain_U"] for action in actions])
            win, lose = np.nonzero(truth[:, None] - truth[None, :] > TOLERANCE_U)
            if len(win):
                informative.append((context, win, lose, truth[win] - truth[lose]))
        count_by_case = Counter(context["case"] for context, *_ in informative)
        pair_count = action_count = 0
        for context, win, lose, gaps in informative:
            actions = context["actions"]
            vectors.extend(design(action, method) for action in actions)
            winners.append(win + offset)
            losers.append(lose + offset)
            case_weight = source_weight / len(count_by_case)
            pool_weight = case_weight / count_by_case[context["case"]]
            weights.append(pair_weights_for_pool(gaps, pool_weight, economic))
            offset += len(actions)
            action_count += len(actions)
            pair_count += len(win)
        source_meta[source] = {
            "cases": len({context["case"] for context in contexts}),
            "contexts": len(contexts),
            "informative_cases": len(count_by_case),
            "informative_contexts": len(informative),
            "training_actions": action_count,
            "training_strict_pairs": pair_count,
            "weight": source_weight,
        }
    pair_weights = np.concatenate(weights)
    np.testing.assert_allclose(pair_weights.sum(), 1.0, rtol=0, atol=1e-12)
    return np.asarray(vectors), np.concatenate(winners), np.concatenate(losers), pair_weights, source_meta


def fit_neural(X, winners, losers, weights):
    mean, scale = feature_scaling(X)
    standardized = (X - mean) / scale

    def objective(parameters):
        loss, accuracy, gradients = loss_and_gradients(standardized, winners, losers, weights, parameters)
        return {"regularized_log_loss": loss, "pair_accuracy": accuracy}, gradients

    parameters, trace = optimize(X.shape[1], objective)
    return PreferenceModel(mean, scale, *parameters), trace


def fit_tree(X, winners, losers, weights):
    delta = X[winners] - X[losers]
    pair_features = np.concatenate((delta, -delta), axis=0)
    target = np.repeat((1, 0), len(winners))
    pair_weights = np.tile(weights, 2) * len(winners)
    model = HistGradientBoostingClassifier(max_iter=60, max_leaf_nodes=7,
                                          min_samples_leaf=16, random_state=12203)
    model.fit(pair_features, target, sample_weight=pair_weights)
    return model


def fit_models(sources, output, prefix):
    models, reports = {}, {}
    for variant, features in LEARNED_DESIGNS.items():
        X, winners, losers, weights, metadata = make_pairs(sources, features)
        models[f"{prefix}_neural_{variant}"], trace = fit_neural(X, winners, losers, weights)
        models[f"{prefix}_tree_{variant}"] = fit_tree(X, winners, losers, weights)
        for family, extension in (("neural", "npz"), ("tree", "joblib")):
            method = f"{prefix}_{family}_{variant}"
            artifact = output / f"{method}.{extension}"
            model = models[method]
            reports[method] = {"inputs": X.shape[1], "sources": metadata, "artifact": artifact.name}
            if family == "neural":
                model.save(artifact)
                reports[method]["loss_trace"] = trace
            else:
                joblib.dump(model, artifact)
                reports[method]["iterations"] = model.n_iter_
    return models, reports


def learned_scores(context, models, prefix):
    scores = {}
    for variant, features in LEARNED_DESIGNS.items():
        X = np.asarray([design(action, features) for action in context["actions"]])
        neural = f"{prefix}_neural_{variant}"
        scores[neural] = models[neural].predict(X)
        tree = f"{prefix}_tree_{variant}"
        count = len(X)
        delta = X[:, None, :] - X[None, :, :]
        win = models[tree].predict_proba(delta.reshape(-1, X.shape[1]))[:, 1].reshape(count, count)
        scores[tree] = ((win + 1.0 - win.T) / 2.0).sum(axis=1)
    return scores


def evaluate(context, scores):
    fields = {key: context[key] for key in ("case", "country", "source_delivery_day", "geometry", "state", "bundle")}
    actions = context["actions"]
    truth = np.asarray([a["gain_U"] for a in actions])
    oracle = max(0.0, float(truth.max()))
    rows = []
    ranks = {method: np.argsort(-scores[method], kind="stable") for method in METHODS}
    for method, rank in ranks.items():
        for k in TOP_K:
            gain = max(0.0, float(truth[rank[:k]].max()))
            rows.append(dict(fields, method=method, k=k, oracle_U=oracle,
                             gain_U=gain, regret_U=oracle - gain))
    return rows, dict(
        fields, orders=[a["order"] for a in actions], gain_U=truth.tolist(),
        scores={method: value.tolist() for method, value in scores.items()},
        ranked_original_indices_zero_based={method: order.tolist() for method, order in ranks.items()},
    )


def mean_regret(rows):
    return {method: {k: fmean(row["regret_U"] for row in rows
                              if row["method"] == method and row["k"] == k)
                     for k in TOP_K} for method in METHODS}


def summarize(rows):
    cases = {}
    for case in sorted({row["case"] for row in rows}):
        subset = [row for row in rows if row["case"] == case]
        fields = {key: subset[0][key] for key in ("country", "geometry", "source_delivery_day")}
        cases[case] = dict(fields, regret_U=mean_regret(subset))
    countries = {}
    for country in sorted({c["country"] for c in cases.values()}):
        days = [c for c in cases.values() if c["country"] == country]
        countries[country] = {method: {k: fmean(day["regret_U"][method][k] for day in days)
                                       for k in TOP_K} for method in METHODS}
    aggregate = {method: {k: fmean(value[method][k] for value in countries.values())
                          for k in TOP_K} for method in METHODS}
    wins = {method: {k: sum(c["regret_U"]["distance"][k] - c["regret_U"][method][k] > TOLERANCE_U
                            for c in cases.values()) for k in TOP_K} for method in METHODS}
    return cases, countries, aggregate, wins


def read_jsonl(path):
    return [json.loads(line) for line in path.read_text(encoding="utf-8").splitlines()]


def main():
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument("--output", type=Path, default=HERE / "multigeometry01")
    args = parser.parse_args()
    psutil.Process().cpu_affinity([5])
    started = perf_counter()
    old = read_jsonl(ARCHIVE)
    freight = read_jsonl(CORPUS)
    days = sorted({c["source_delivery_day"] for c in freight})
    if len(old) != 538 or len(freight) != 40 or len(days) != 10:
        raise ValueError("Expected the registered 538 archives and 40 delivery-day pools")
    old_geometries = {c["geometry"] for c in old}
    freight_geometries = {c["geometry"] for c in freight}
    if len(freight_geometries) != len(days) or old_geometries & freight_geometries:
        raise ValueError("Training and held-out groups must be geometrically isolated")
    if any(c["case_identity"]["role"] != "development" or len(c["actions"]) != 16 for c in freight):
        raise ValueError("Registered freight evaluation requires complete development pools")
    args.output.mkdir(parents=True, exist_ok=False)
    fixed_models, fixed_artifacts = frozen_folds()
    matched_models, matched_fits = fit_models({"R_RC": old}, args.output, "matched_old")
    rows, predictions, folds = [], [], []
    for day in days:
        held_out = [c for c in freight if c["source_delivery_day"] == day]
        train_freight = [c for c in freight if c["source_delivery_day"] != day]
        held_out_geometry = {c["geometry"] for c in held_out}
        train_geometry = {c["geometry"] for c in train_freight}
        if len(held_out) != 4 or len(held_out_geometry) != 1 or held_out_geometry & train_geometry:
            raise ValueError(f"Invalid day/geometry split for {day}")
        output = args.output / day
        output.mkdir()
        mixed, fits = fit_models({"R_RC": old, "VRPPDL": train_freight}, output, "mixed")
        folds.append({"held_out_day": day, "held_out_cases": sorted({c["case"] for c in held_out}),
                      "held_out_geometry": next(iter(held_out_geometry)),
                      "training_freight_days": sorted({c["source_delivery_day"] for c in train_freight}),
                      "training_freight_geometries": sorted(train_geometry), "fits": fits})
        for context in held_out:
            scores = context_scores(context, fixed_models)
            scores.update(learned_scores(context, matched_models, "matched_old"))
            scores.update(learned_scores(context, mixed, "mixed"))
            paired, record = evaluate(context, scores)
            rows.extend(paired)
            predictions.append(record)
        print(f"Completed holdout {day}", flush=True)
    cases, countries, aggregate, wins = summarize(rows)
    transfer = json.loads((HERE / "freight_transfer01/metrics.json").read_text(encoding="utf-8"))
    for method in TRANSFER_METHODS:
        expected = transfer["regret_U_equal_country"][method]
        np.testing.assert_allclose([aggregate[method][k] for k in TOP_K],
                                   [expected[str(k)] for k in TOP_K], rtol=0, atol=1e-12)
    metrics = {
        "evidence_role": "repeated development panel; leave one freight day and geometry out",
        "days": len(days), "contexts": len(predictions),
        "labeled_actions": sum(len(p["orders"]) for p in predictions),
        "fixed_artifacts": fixed_artifacts, "matched_old_fits": matched_fits, "folds": folds,
        "fixed_neural_optimizer": {
            "seed": SEED, "width": WIDTH, "epochs": EPOCHS, "learning_rate": LEARNING_RATE, "l2": L2,
        },
        "fixed_tree_optimizer": {
            "seed": 12203, "iterations": 60, "max_leaves": 7, "min_leaf_samples": 16,
        },
        "regret_U_by_case": cases, "regret_U_by_country": countries,
        "regret_U_equal_country": aggregate, "cases_improved_over_distance": wins,
        "logical_cpus": psutil.Process().cpu_affinity(), "elapsed_s": perf_counter() - started,
    }
    (args.output / "metrics.json").write_text(json.dumps(metrics, indent=2, allow_nan=False) + "\n",
                                               encoding="utf-8")
    (args.output / "predictions.jsonl").write_text(
        "".join(json.dumps(row, allow_nan=False) + "\n" for row in predictions), encoding="utf-8",
    )
    with (args.output / "paired.csv").open("w", encoding="utf-8", newline="") as handle:
        writer = csv.DictWriter(handle, fieldnames=list(rows[0]))
        writer.writeheader()
        writer.writerows(rows)
    print(json.dumps(aggregate, indent=2))


if __name__ == "__main__":
    main()
