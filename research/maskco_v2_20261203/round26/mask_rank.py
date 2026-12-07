"""Fit and score a fixed mask utility model with entire delivery days held out."""

import argparse
from collections import Counter, defaultdict
import json
from math import comb, fsum, isfinite
import os
from pathlib import Path
from statistics import fmean
import sys
from time import perf_counter

for name in ("OMP_NUM_THREADS", "OPENBLAS_NUM_THREADS", "MKL_NUM_THREADS"):
    os.environ[name] = "1"

HERE = Path(__file__).resolve().parent
sys.path.insert(0, str(HERE.parent / "round02"))
from neural_preference_replay import (BETA1, BETA2, EPOCHS, L2, LEARNING_RATE, SEED, TIE_TOLERANCE,
                                      WIDTH, PreferenceModel, feature_scaling, loss_and_gradients, np, optimize)


PRIMARY = "spatial24"
POOLS = (PRIMARY, "all32")
TOP_K = (1, 4)
METHODS = ("neural", "linear", "compactness", "quality_exposure", "random")
SEEDS = (72318, 72319, 72320)
EXPECTED_COUNTS = {"parents": 30, "masks": 960, "trials": 2880}
ROUND25 = HERE.parent / "round25" / "labels01"
FEATURES = tuple(sorted(("total_mass_kg", "quality_loss_U", "mean_parent_quality", "total_parent_wait_min",
                         "mean_window_width_min", "mean_service_slack_min", "affected_routes", "complete_routes",
                         "mean_pairwise_distance", "mean_nearest_neighbor_distance", "high_quality_loss_mass_kg",
                         "boundary_distance")))


def read(path):
    return json.loads(path.read_text(encoding="utf8"))


def write(path, value):
    with path.open("x", encoding="utf8") as stream:
        json.dump(value, stream, ensure_ascii=False, allow_nan=False, indent=2)
        stream.write("\n")


def load_corpus(source, receipt):
    plan, audit = read(source / "plan.json"), read(receipt)
    if (audit["status"], audit["parents"], audit["pools"], audit["trials"], audit["independent_repair_and_split_audits"],
        audit["independent_parent_audits"]) != ("COMPLETE", 30, 960, 2880, 5760, 30):
        raise ValueError("Round 25 must have a successful independent strict audit before fitting")
    labels = [json.loads(line) for line in (source / "labels.jsonl").read_text(encoding="utf8").splitlines()]
    planned = plan["parents"]
    if (len(planned), len(labels)) != (EXPECTED_COUNTS["parents"], EXPECTED_COUNTS["masks"]):
        raise ValueError("Unexpected number of frozen parents, audited masks or strict trial labels")
    by_id = defaultdict(list)
    for label in labels:
        by_id[label["parent_id"]].append(label)
    if set(by_id) != set(planned):
        raise ValueError("Audited label parent IDs differ from the frozen plan")
    parents = []
    feature_names = FEATURES
    for parent_id, entries in sorted(by_id.items()):
        parent = planned[parent_id]
        rows = sorted(entries, key=lambda row: row["pool_index"])
        masks = {mask["pool_index"]: mask for mask in parent["masks"]}
        if ([row["pool_index"] for row in rows] != list(range(32)) or set(masks) != set(range(32))
            or Counter(row["family"] for row in rows) != {"spatial": 24, "uniform": 8}
            or len(parent["repair_seeds"]) != 3 or len(set(parent["repair_seeds"])) != 3 or len({tuple(row["customers"]) for row in rows}) != 32):
            raise ValueError(f"Wrong shared repair streams or spatial/uniform scope for {parent_id}")
        for row in rows:
            mask = masks[row["pool_index"]]
            expected = {key: parent[key] for key in ("case", "day", "country", "seed", "repair_seeds")}
            expected.update({key: mask[key] for key in ("family", "customers", "original_customer_ids", "pre_action_features")})
            if (any(row[key] != value for key, value in expected.items()) or len(row["gains_U"]) != 3
                or len(row["customers"]) != 40 or len(set(row["customers"])) != 40
                or abs(row["unedited_U"] - parent["reference_U"]) > TIE_TOLERANCE
                or set(row["pre_action_features"]) != set(feature_names)
                or not all(isfinite(value) for value in (*row["gains_U"], row["mean_gain_U"], *row["pre_action_features"].values()))
                or abs(fmean(row["gains_U"]) - row["mean_gain_U"]) > TIE_TOLERANCE):
                raise ValueError(f"Mask inputs or mean of three strict labels differ for {parent_id}/{row['pool_index']}")
        X = np.array([[row["pre_action_features"][key] for key in feature_names] for row in rows], dtype=np.float64)
        parents.append({"parent_id": parent_id, "case": parent["case"], "day": parent["day"], "country": parent["country"],
                        "seed": parent["seed"], "repair_seeds": parent["repair_seeds"], "rows": rows, "X": X,
                        "spatial": np.array([row["pool_index"] for row in rows if row["family"] == "spatial"], dtype=np.intp),
                        "truth": np.asarray([row["mean_gain_U"] for row in rows]),
                        "streams": np.asarray([row["gains_U"] for row in rows])})
    days = defaultdict(list)
    for parent in parents:
        days[parent["day"]].append(parent)
    if len(days) != 10 or any(tuple(sorted(x["seed"] for x in group)) != SEEDS or len({x["case"] for x in group}) != 1
                              for group in days.values()):
        raise ValueError("Learning requires ten independent delivery-day folds with all three fixed parents")
    return days, feature_names


def training_data(days):
    rows, pair_groups = [], []
    offset = 0
    for day, parents in sorted(days.items()):
        for parent in parents:
            space = parent["spatial"]
            values = parent["truth"][space]
            gaps = values[:, None] - values[None, :]
            winner, loser = np.nonzero(gaps > TIE_TOLERANCE)
            rows.append(parent["X"][space])
            if len(winner):
                reward = gaps[winner, loser]
                pair_groups.append((day, winner + offset, loser + offset, reward / reward.sum()))
            offset += len(space)
    group_counts = Counter(day for day, *_ in pair_groups)
    if not group_counts:
        raise ValueError("No strict pair preferences in the training spatial masks")
    weights = np.concatenate([weight / (len(group_counts) * group_counts[day]) for day, _, _, weight in pair_groups])
    return (np.concatenate(rows), np.concatenate([a for _, a, _, _ in pair_groups]),
            np.concatenate([b for _, _, b, _ in pair_groups]), weights, dict(group_counts))


def fit_linear(X, winner, loser, weights):
    parameters = np.zeros(X.shape[1])
    first_moment = np.zeros_like(parameters)
    second_moment = np.zeros_like(parameters)
    contrast = X[winner] - X[loser]
    trace = []
    for epoch in range(EPOCHS + 1):
        margin = contrast @ parameters
        if epoch % 25 == 0:
            objective = weights @ np.logaddexp(0.0, -margin) + 0.5 * L2 * (parameters @ parameters)
            accuracy = weights @ ((margin > 0.0) + 0.5 * (margin == 0.0))
            trace.append({"epoch": epoch, "regularized_log_loss": float(objective), "pair_accuracy": float(accuracy)})
        if epoch == EPOCHS:
            break
        gradient = -contrast.T @ (weights * np.exp(-np.logaddexp(0.0, margin))) + L2 * parameters
        first_moment = BETA1 * first_moment + (1 - BETA1) * gradient
        second_moment = BETA2 * second_moment + (1 - BETA2) * gradient**2
        step = epoch + 1
        corrected_first = first_moment / (1 - BETA1**step)
        corrected_second = second_moment / (1 - BETA2**step)
        parameters -= LEARNING_RATE * corrected_first / (np.sqrt(corrected_second) + 1e-8)
    return parameters, trace


def fit(training, validation, output):
    X, winner, loser, weights, informative = training_data(training)
    mean, scale = feature_scaling(X)
    x = (X - mean) / scale

    def objective(parameters):
        loss, accuracy, gradient = loss_and_gradients(x, winner, loser, weights, parameters)
        return {"regularized_log_loss": loss, "pair_accuracy": accuracy}, gradient

    started = perf_counter()
    nn, nn_trace = optimize(X.shape[1], objective)
    neural_training_s = perf_counter() - started
    model = PreferenceModel(mean, scale, *nn)
    started = perf_counter()
    linear, linear_trace = fit_linear(x, winner, loser, weights)
    linear_training_s = perf_counter() - started
    model.save(output / "neural.npz")
    np.savez(output / "linear.npz", mean=mean, scale=scale, weights=linear)
    reload_model = PreferenceModel.load(output / "neural.npz")
    with np.load(output / "linear.npz", allow_pickle=False) as saved:
        reload_linear = tuple(saved[key] for key in ("mean", "scale", "weights"))
    check = np.concatenate([X, *[parent["X"] for parent in validation]])
    neural_error = np.max(np.abs(model.predict(check) - reload_model.predict(check)))
    linear_error = np.max(np.abs((check - mean) / scale @ linear - (check - reload_linear[0]) / reload_linear[1] @ reload_linear[2]))
    if max(neural_error, linear_error) > 1e-12:
        raise ValueError("Saved fold weights changed numerical score")
    return reload_model, reload_linear, {
        "training_days": sorted(training), "training_parents": sum(len(rows) for rows in training.values()),
        "training_masks": len(X), "strict_pairs": len(winner), "informative_parent_counts_by_day": informative,
        "neural_parameters": sum(v.size for v in nn), "linear_parameters": len(linear),
        "neural_train_s": neural_training_s, "linear_train_s": linear_training_s,
        "neural_loss_trace": nn_trace, "linear_loss_trace": linear_trace,
        "reload_checked_masks": len(check), "neural_reload_abs_diff": float(neural_error),
        "linear_reload_abs_diff": float(linear_error),
    }


def expected_max(values, k):
    """Exact mean maximum over uniform k-subsets, including tied observations."""
    ordered = sorted(map(float, values))
    size = len(ordered)
    return fsum(comb(i, k - 1) * ordered[i] for i in range(k - 1, size)) / comb(size, k)


def metrics(parent, scores):
    gains, streams = parent["truth"], parent["streams"]
    out = []
    for scope in POOLS:
        eligible = parent["spatial"] if scope == PRIMARY else np.arange(len(gains))
        oracle = float(gains[eligible].max())
        for method in METHODS:
            rank = eligible[np.argsort(-scores[method][eligible], kind="stable")] if method != "random" else None
            for k in TOP_K:
                if rank is None:
                    selected = None
                    gain = expected_max(gains[eligible], k)
                    observed = [expected_max(np.maximum(0.0, streams[eligible, stream]), k) for stream in range(3)]
                else:
                    selected = rank[:k]
                    gain = float(gains[selected].max())
                    observed = np.maximum(0.0, streams[selected].max(axis=0)).tolist()
                out.append({"pool": scope, "method": method, "k": k,
                            "selected_pool_indices": selected.tolist() if selected is not None else None,
                            "mean_label_best_gain_U": gain, "mean_label_regret_U": oracle - gain,
                            "observed_stream_best_gain_U": observed, "single_stream_expected_selected_gain_U": fmean(observed),
                            "candidate_repairs_per_stream": k})
    return out


def describe(rows):
    by_day = defaultdict(list)
    for parent in rows:
        by_day[parent["day"]].append(parent)
    fields = ("mean_label_best_gain_U", "mean_label_regret_U", "single_stream_expected_selected_gain_U")
    results = {}
    for scope in POOLS:
        results[scope] = {}
        for k in TOP_K:
            per_method = {}
            for method in METHODS:
                day_means = {}
                for day, parents in sorted(by_day.items()):
                    matched = [next(row for row in parent["results"] if (row["pool"], row["method"], row["k"]) == (scope, method, k))
                               for parent in parents]
                    day_means[day] = {field: fmean(row[field] for row in matched) for field in fields}
                per_method[method] = {"days": day_means,
                                      **{field: fmean(day[field] for day in day_means.values()) for field in fields}}
            differences = {}
            for control in METHODS[1:]:
                differences[control] = {field: per_method["neural"][field] - per_method[control][field] for field in fields}
                deltas = {day: scores["mean_label_best_gain_U"] - per_method[control]["days"][day]["mean_label_best_gain_U"]
                          for day, scores in per_method["neural"]["days"].items()}
                differences[control]["daily_mean_label_gain_delta_U"] = deltas
                differences[control]["day_wins_ties_losses"] = [sum(x > TIE_TOLERANCE for x in deltas.values()),
                    sum(abs(x) <= TIE_TOLERANCE for x in deltas.values()), sum(x < -TIE_TOLERANCE for x in deltas.values())]
            results[scope][k] = {"metrics": per_method, "neural_minus_controls": differences}
    primary = results[PRIMARY]
    exceeds_rules = all(primary[k]["neural_minus_controls"][rule]["mean_label_best_gain_U"] > TIE_TOLERANCE
                        for k in TOP_K for rule in ("compactness", "quality_exposure"))
    return results, exceeds_rules


def run(source, audit, output):
    days, features = load_corpus(source, audit)
    output.mkdir(exist_ok=False)
    started = perf_counter()
    all_rows, fits = [], []
    write(output / "plan.json", {"source": str(source), "independent_label_audit": str(audit), "scope": EXPECTED_COUNTS,
                                  "held_out_days": sorted(days), "features": features, "training_pool": PRIMARY,
                                  "width": WIDTH, "seed": SEED, "steps": EPOCHS, "learning_rate": LEARNING_RATE, "L2": L2})
    with (output / "predictions.jsonl").open("x", encoding="utf8") as predictions:
        for day, parents in sorted(days.items()):
            folder = output / day
            folder.mkdir()
            neural, linear, fit_info = fit({d: rows for d, rows in days.items() if d != day}, parents, folder)
            mean, scale, weights = linear
            costs = defaultdict(float)
            fold_metrics = []
            for parent in parents:
                X = parent["X"]
                start = perf_counter()
                nn_scores = neural.predict(X)
                costs["neural_prediction_s"] += perf_counter() - start
                start = perf_counter()
                linear_scores = (X - mean) / scale @ weights
                costs["linear_prediction_s"] += perf_counter() - start
                scores = {"neural": nn_scores, "linear": linear_scores,
                          "compactness": -X[:, features.index("mean_pairwise_distance")],
                          "quality_exposure": X[:, features.index("quality_loss_U")]}
                identifying = {key: parent[key] for key in ("parent_id", "case", "day", "country", "seed", "repair_seeds")}
                fold_metrics.append({**identifying, "results": metrics(parent, scores)})
                for row in parent["rows"]:
                    index = row["pool_index"]
                    predictions.write(json.dumps({**identifying, "pool_index": index, "family": row["family"],
                                                  "score": {method: float(values[index]) for method, values in scores.items()},
                                                  "mean_gain_U": row["mean_gain_U"], "gains_U": row["gains_U"]}, allow_nan=False) + "\n")
            fit_info.update(held_out_day=day, held_out_parent_ids=[parent["parent_id"] for parent in parents], **costs)
            write(folder / "fit.json", fit_info)
            all_rows.extend(fold_metrics)
            fits.append(fit_info)
            predictions.flush()
            print("Completed held-out day", day, flush=True)
    summary, exceeds_rules = describe(all_rows)
    write(output / "per_parent.json", all_rows)
    write(output / "results.json", {"status": "PASS", "exceeds_both_prespecified_rules_at_top1_and_top4": exceeds_rules,
                                      "parents": len(all_rows), "folds": len(fits), "predictions": 32 * len(all_rows),
                                      "summary": summary, "wall_s": perf_counter() - started})


def main():
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument("--source", type=Path, default=ROUND25)
    parser.add_argument("--audit", type=Path, required=True)
    parser.add_argument("--output", type=Path, required=True)
    args = parser.parse_args()
    run(args.source, args.audit, args.output)


if __name__ == "__main__":
    main()
