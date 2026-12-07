"""Diagnose frozen Round26 predictions on the independently audited spatial pools."""

import argparse
from collections import defaultdict
from itertools import combinations, permutations
import json
from pathlib import Path
from statistics import fmean
import sys

from scipy.stats import spearmanr

HERE = Path(__file__).resolve().parent
ROOT = HERE.parent
sys.path.insert(0, str(ROOT / "round26"))
from mask_rank import ROUND25, TIE_TOLERANCE, feature_scaling, load_corpus, np, read

FOLDS = ROOT / "round26/lodo01"
METHODS = ("neural", "linear", "quality_exposure", "compactness")
EPS = TIE_TOLERANCE


def stats(values):
    finite = [float(value) for value in values if value is not None]
    if not finite:
        return {"defined": 0}
    q = np.quantile(finite, (0, 0.25, 0.5, 0.75, 1))
    return {"defined": len(finite), "mean": fmean(finite), "min": float(q[0]), "q25": float(q[1]),
            "median": float(q[2]), "q75": float(q[3]), "max": float(q[4])}


def corr(a, b):
    a, b = np.asarray(a), np.asarray(b)
    if np.ptp(a) <= EPS or np.ptp(b) <= EPS:
        return None
    return float(spearmanr(a, b).statistic)


def pair_accuracy(truth, score):
    gaps = truth[:, None] - truth[None, :]
    winner, loser = np.nonzero(gaps > EPS)
    if not len(winner):
        return None
    weight = gaps[winner, loser]
    margin = score[winner] - score[loser]
    return float(weight @ ((margin > 0) + 0.5 * (margin == 0)) / weight.sum())


def variability(by_day, features):
    cube = np.array([[p["X"][p["spatial"]] for p in group] for _, group in sorted(by_day.items())])
    global_average = cube.mean(axis=(0, 1, 2))
    parent_average = cube.mean(axis=2)
    day_average = parent_average.mean(axis=1)
    within = ((cube - parent_average[:, :, None, :]) ** 2).mean(axis=(0, 1, 2))
    parent = ((parent_average - day_average[:, None, :]) ** 2).mean(axis=(0, 1))
    day = ((day_average - global_average) ** 2).mean(axis=0)
    return {name: {"within_parent_var": float(w), "between_parents_within_day_var": float(p),
                   "between_days_var": float(d), "total_var": float(w + p + d),
                   "within_parent_fraction": float(w / (w + p + d)) if w + p + d else None,
                   "between_days_fraction": float(d / (w + p + d)) if w + p + d else None}
            for name, w, p, d in zip(features, within, parent, day)}


def stream_metrics(matrix):
    # Preserve positive labels; collapse sub-tolerance arithmetic around zero.
    matrix = np.where(abs(matrix) <= EPS, 0.0, matrix)
    ranking = [corr(matrix[:, a], matrix[:, b]) for a, b in combinations(range(3), 2)]
    regret, overlap, regrets_two = [], [], []
    for a, b in permutations(range(3), 2):
        best_a = matrix[:, a] >= matrix[:, a].max() - EPS
        best_b = matrix[:, b] >= matrix[:, b].max() - EPS
        regret.append(float(matrix[:, b].max() - matrix[best_a, b].mean()))
        overlap.append(bool(np.any(best_a & best_b)))
    for b in range(3):
        others = [a for a in range(3) if a != b]
        avg = matrix[:, others].mean(axis=1)
        choice = avg >= avg.max() - EPS
        regrets_two.append(float(matrix[:, b].max() - matrix[choice, b].mean()))
    signal = float(np.var(matrix.mean(axis=1)))
    noise = float(np.var(matrix, axis=1, ddof=1).mean())
    return {"pair_spearman": ranking, "single_stream_cross_regret_U": regret, "single_stream_top_sets_overlap": overlap,
            "two_stream_cross_regret_U": regrets_two, "variance_of_three_stream_pool_means_U2": signal,
            "mean_within_pool_stream_variance_U2": noise, "all_three_streams_constant": bool(np.all(np.ptp(matrix, axis=0) <= EPS)),
            "both_streams_vary_cross_regret_U": [value for value, (a, b) in zip(regret, permutations(range(3), 2))
                                                if np.ptp(matrix[:, a]) > EPS and np.ptp(matrix[:, b]) > EPS]}


def nearest_pair(X, truth, matrix, masks, scale):
    first, second = np.triu_indices(len(X), 1)
    distance = np.linalg.norm((X[first] - X[second]) / scale, axis=1)
    i = int(np.argmin(distance))
    a, b = int(first[i]), int(second[i])
    set_a, set_b = (set(masks[index]["customers"]) for index in (a, b))
    return {"indices": [masks[a]["pool_index"], masks[b]["pool_index"]],
            "standardized_l2": float(distance[i]), "all_pairs_median_l2": float(np.median(distance)),
            "mean_gains_U": [float(truth[a]), float(truth[b])], "abs_mean_gain_delta_U": float(abs(truth[a] - truth[b])),
            "all_pairs_median_abs_gain_delta_U": float(np.median(abs(truth[first] - truth[second]))),
            "all_pairs_mean_abs_gain_delta_U": float(np.mean(abs(truth[first] - truth[second]))),
            "stream_gain_differences_U": (matrix[a] - matrix[b]).tolist(), "customer_intersection": len(set_a & set_b)}


def verify_prediction(parent, source):
    eligible = parent["spatial"]
    scores = {}
    for method in METHODS:
        scores[method] = np.array([source[parent["parent_id"], int(i)]["score"][method] for i in eligible])
    for i in eligible:
        row = source[parent["parent_id"], int(i)]
        if row["day"] != parent["day"] or row["family"] != "spatial" or row["mean_gain_U"] != parent["truth"][i] or (
            row["gains_U"] != parent["streams"][i].tolist()
        ):
            raise ValueError(f"Out-of-fold scores do not align with audited labels at {parent['parent_id']}/{i}")
    return scores


def diagnose():
    by_day, features = load_corpus(ROUND25, ROUND25 / "summary.json")
    predicted = [json.loads(line) for line in (FOLDS / "predictions.jsonl").read_text(encoding="utf-8").splitlines()]
    source = {(r["parent_id"], r["pool_index"]): r for r in predicted}
    if len(source) != len(predicted) or len(source) != 960:
        raise ValueError("Expected the single frozen holdout prediction per audited pool")
    ordered = sorted(by_day)
    parents, fold_records, days = [], {}, {}
    for day in ordered:
        fold = read(FOLDS / day / "fit.json")
        others = [p for other in ordered if other != day for p in by_day[other]]
        if fold["training_days"] != [other for other in ordered if other != day] or fold["held_out_day"] != day:
            raise ValueError("Frozen training fold and held-out day differ")
        train_X = np.concatenate([p["X"][p["spatial"]] for p in others])
        mean, scale = feature_scaling(train_X)
        # The reconstructed scale is the one used by the frozen utility, independent of held-out rows.
        with np.load(FOLDS / day / "neural.npz", allow_pickle=False) as saved:
            if not (np.array_equal(mean, saved["mean"]) and np.array_equal(scale, saved["scale"])):
                raise ValueError("Training scale differs from the preserved checkpoint")
        fit = {}
        for method in ("neural", "linear"):
            trace = fold[f"{method}_loss_trace"]
            fit[method] = {"initial": trace[0], "final": trace[-1]}
        fold_records[day] = fit
        today = []
        for p in by_day[day]:
            eligible = p["spatial"]
            X, truth, matrix = p["X"][eligible], p["truth"][eligible], p["streams"][eligible]
            truth = np.where(abs(truth) <= EPS, 0.0, truth)
            masks = [p["rows"][index] for index in eligible]
            scores = verify_prediction(p, source)
            selection = {}
            for method, score in scores.items():
                rank = np.argsort(-score, kind="stable")[:4]
                nearest = X[:, features.index("mean_pairwise_distance")]
                selection[method] = {"top4": eligible[rank].tolist(), "top1_gain_U": float(truth[rank[0]]),
                                     "top4_gain_U": float(truth[rank].max()),
                                     "top1_pairwise_distance": float(nearest[rank[0]]),
                                     "top4_mean_pairwise_distance": float(nearest[rank].mean()),
                                     "spearman_with_mean_gain": corr(score, truth),
                                     "gap_weighted_pair_accuracy": pair_accuracy(truth, score)}
            qc = selection["quality_exposure"]
            nn = selection["neural"]
            shift = (X.mean(axis=0) - mean) / scale
            record = {
                "parent_id": p["parent_id"], "day": day, "seed": p["seed"], "oracle_gain_U": float(truth.max()),
                "selection": selection, "nn_quality_top4_overlap": len(set(qc["top4"]) & set(nn["top4"])),
                "nn_quality_score_spearman": corr(scores["neural"], scores["quality_exposure"]),
                "mean_abs_parent_center_z": float(np.abs(shift).mean()), "parent_center_z_by_feature": dict(zip(features, shift.tolist())),
                "outside_training_range_fraction": float(((X < train_X.min(axis=0)) | (X > train_X.max(axis=0))).mean()),
                "stream": stream_metrics(matrix), "nearest_pair": nearest_pair(X, truth, matrix, masks, scale),
            }
            parents.append(record)
            today.append(record)
        by_method = {}
        for method in METHODS:
            rows = [p["selection"][method] for p in today]
            by_method[method] = {key: fmean(row[key] for row in rows if row[key] is not None)
                                 for key in rows[0] if key != "top4" and any(row[key] is not None for row in rows)}
        days[day] = {
            "methods": by_method, "oracle_gain_U": fmean(p["oracle_gain_U"] for p in today),
            "quality_minus_nn_top4_U": by_method["quality_exposure"]["top4_gain_U"] - by_method["neural"]["top4_gain_U"],
            "nn_quality_top4_overlap": fmean(p["nn_quality_top4_overlap"] for p in today),
            "mean_abs_parent_center_z": fmean(p["mean_abs_parent_center_z"] for p in today),
            "held_day_feature_center_z": dict(zip(features, np.mean([
                list(p["parent_center_z_by_feature"].values()) for p in today], axis=0).tolist())),
        }
    aggregate = {}
    for method in METHODS:
        aggregate[method] = {key: stats([p["selection"][method][key] for p in parents])
                             for key in parents[0]["selection"][method] if key != "top4"}
    traces = {method: {stage: {key: stats(r[method][stage][key] for r in fold_records.values())
                               for key in ("regularized_log_loss", "pair_accuracy")}
                       for stage in ("initial", "final")} for method in ("neural", "linear")}
    streams = [p["stream"] for p in parents]
    nearest = [p["nearest_pair"] for p in parents]
    return {
        "scope": {"parents": len(parents), "days": len(days), "spatial_pools": 720, "gain_streams": 3},
        "fit_trace_summary": traces, "fit_traces_by_fold": fold_records, "heldout": aggregate, "by_day": days,
        "feature_variance_decomposition": variability(by_day, features),
        "shift": {"parent_mean_abs_z": stats(p["mean_abs_parent_center_z"] for p in parents),
                  "outside_training_range_fraction": stats(p["outside_training_range_fraction"] for p in parents),
                  "day_rank_correlation_of_shift_to_quality_minus_nn_top4": corr(
                      [r["mean_abs_parent_center_z"] for r in days.values()], [r["quality_minus_nn_top4_U"] for r in days.values()])},
        "nn_quality_top4_overlap": stats(p["nn_quality_top4_overlap"] for p in parents),
        "nn_quality_score_spearman": stats(p["nn_quality_score_spearman"] for p in parents),
        "stream_stability": {
            "constant_all_stream_parents": sum(r["all_three_streams_constant"] for r in streams),
            "pairwise_spearman": stats(x for r in streams for x in r["pair_spearman"]),
            "single_stream_cross_regret_U": stats(x for r in streams for x in r["single_stream_cross_regret_U"]),
            "cross_regret_when_both_streams_vary_U": stats(x for r in streams for x in r["both_streams_vary_cross_regret_U"]),
            "two_stream_cross_regret_U": stats(x for r in streams for x in r["two_stream_cross_regret_U"]),
            "top_sets_overlap_count": sum(x for r in streams for x in r["single_stream_top_sets_overlap"]),
            "top_sets_comparisons": 6 * len(streams),
            "average_signal_variance_U2": fmean(r["variance_of_three_stream_pool_means_U2"] for r in streams),
            "average_noise_variance_U2": fmean(r["mean_within_pool_stream_variance_U2"] for r in streams),
        },
        "nearest_pair_summary": {key: stats(r[key] for r in nearest) for key in (
            "standardized_l2", "all_pairs_median_l2", "abs_mean_gain_delta_U", "all_pairs_median_abs_gain_delta_U",
            "all_pairs_mean_abs_gain_delta_U", "customer_intersection")},
        "parents": parents,
    }


if __name__ == "__main__":
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument("--output", type=Path, required=True)
    args = parser.parse_args()
    result = diagnose()
    args.output.write_text(json.dumps(result, indent=2, allow_nan=False) + "\n", encoding="utf-8")
    print(json.dumps({"fit": result["fit_trace_summary"], "streams": result["stream_stability"],
                      "shift": result["shift"], "nearest": result["nearest_pair_summary"]}, indent=2))
