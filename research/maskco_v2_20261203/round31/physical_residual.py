"""Fit a one-coefficient route-deletion correction to quality ranking by held-out day."""

import argparse
from collections import defaultdict
import json
from pathlib import Path
from statistics import fmean
import sys
from time import perf_counter

HERE = Path(__file__).resolve().parent
R26 = HERE.parent / "round26"
sys.path.insert(0, str(R26))
from mask_rank import PRIMARY, POOLS, ROUND25, TIE_TOLERANCE, TOP_K, load_corpus, np, read, write


R30 = HERE.parent / "round30/features01"
EXT = "route_deletion_externality_U"
L2 = 0.001
METHODS = ("quality_plus_externality", "quality", "externality", "round26_neural")
FIELDS = ("mean_label_best_gain_U", "mean_label_regret_U", "single_stream_expected_selected_gain_U")


def read_rows(path):
    with path.open(encoding="utf8") as stream:
        return [json.loads(line) for line in stream]


def index_rows(rows):
    indexed = {(row["parent_id"], row["pool_index"]): row for row in rows}
    if len(indexed) != len(rows):
        raise ValueError("Repeated parent-and-mask pair in frozen input")
    return indexed


def midrank(values):
    ordered = np.argsort(values, kind="stable")
    sorted_values = values[ordered]
    boundaries = np.flatnonzero(np.r_[True, sorted_values[1:] != sorted_values[:-1], True])
    rank = np.empty(len(values), dtype=np.float64)
    for left, right in zip(boundaries[:-1], boundaries[1:]):
        rank[ordered[left:right]] = (left + right - 1) / (2 * (len(values) - 1))
    return rank


def corpus(source):
    receipt = read(source / "summary.json")
    if (receipt["status"], receipt["parents"], receipt["pools"], receipt["route_deletions"]) != ("PASS", 30, 960, 3000):
        raise ValueError("Full strict Round 30 deletion and mask audit is required before fitting")
    days, _ = load_corpus(ROUND25, ROUND25 / "summary.json")
    externality = index_rows(read_rows(source / "labels.jsonl"))
    if len(externality) != 960:
        raise ValueError("Expected a deletion feature row for each frozen Round 25 candidate")
    for parents in days.values():
        for parent in parents:
            quality, effect = [], []
            for row in parent["rows"]:
                augmented = externality[parent["parent_id"], row["pool_index"]]
                features = dict(row["pre_action_features"], **{EXT: augmented["sum_E_i"]})
                if (augmented["pre_action_features"] != features
                    or any(augmented[key] != original for key, original in row.items() if key != "pre_action_features")):
                    raise ValueError("Round 30 changed the parent, candidate or original economic target")
                quality.append(features["quality_loss_U"])
                effect.append(features[EXT])
            quality, effect = np.asarray(quality, dtype=np.float64), np.asarray(effect, dtype=np.float64)
            if not np.isfinite(effect).all():
                raise ValueError("Route-deletion externality must be finite on every registered mask")
            eligible = {PRIMARY: parent["spatial"], "all32": np.arange(len(quality))}
            parent["ranks"] = {scope: (idx, midrank(quality[idx]), midrank(effect[idx])) for scope, idx in eligible.items()}
    return days


def fit(days):
    started = perf_counter()
    informative = {}
    for day, parents in sorted(days.items()):
        pools = []
        for parent in parents:
            indices, quality, externality = parent["ranks"][PRIMARY]
            targets = parent["truth"][indices]
            gaps = targets[:, None] - targets[None, :]
            wins, losses = np.nonzero(gaps > TIE_TOLERANCE)
            if len(wins):
                economic = gaps[wins, losses]
                pools.append((quality[wins] - quality[losses], externality[wins] - externality[losses], economic / economic.sum()))
        if pools:
            informative[day] = pools
    if not informative:
        raise ValueError("The training days contain no strictly ordered economic pairs")
    quality = np.concatenate([q for pools in informative.values() for q, _, _ in pools])
    ext = np.concatenate([e for pools in informative.values() for _, e, _ in pools])
    weight = np.concatenate([w / (len(informative) * len(pools)) for pools in informative.values() for _, _, w in pools])

    def loss(value):
        margin = quality + value * ext
        return float(weight @ np.logaddexp(0.0, -margin) + 0.5 * L2 * value**2)

    def gradient(value):
        margin = quality + value * ext
        return float(-(weight * ext) @ np.exp(-np.logaddexp(0.0, margin)) + L2 * value)

    lower, upper = gradient(0.0), gradient(1.0)
    if lower >= 0.0:
        coefficient, location = 0.0, "lower"
    elif upper <= 0.0:
        coefficient, location = 1.0, "upper"
    else:
        left, right = 0.0, 1.0
        # The derivative is strictly increasing because of the residual L2 term.
        for _ in range(44):
            middle = (left + right) / 2
            if gradient(middle) < 0.0:
                left = middle
            else:
                right = middle
        coefficient, location = (left + right) / 2, "interior"
    return {"lambda": coefficient, "bound_location": location, "training_days": sorted(days),
            "informative_parents_per_day": {day: len(pools) for day, pools in informative.items()}, "strict_pairs": len(weight),
            "training_loss": loss(coefficient), "quality_prior_training_loss": loss(0.0),
            "gradient_lower": lower, "gradient_upper": upper, "training_s": perf_counter() - started}


def evaluate_parent(parent, coefficient):
    records, predictions = [], []
    for scope, (indices, quality, externality) in parent["ranks"].items():
        scores = {"quality_plus_externality": quality + coefficient * externality, "quality": quality,
                  "externality": externality, "round26_neural": parent["historical"][indices]}
        oracle = float(parent["truth"][indices].max())
        for method in METHODS:
            order = indices[np.argsort(-scores[method], kind="stable")]
            for k in TOP_K:
                selected = order[:k]
                gain = float(parent["truth"][selected].max())
                stream = np.maximum(0.0, parent["streams"][selected].max(axis=0)).tolist()
                records.append({"pool": scope, "method": method, "k": k, "selected_pool_indices": selected.tolist(),
                                "mean_label_best_gain_U": gain, "mean_label_regret_U": oracle - gain,
                                "observed_stream_best_gain_U": stream, "single_stream_expected_selected_gain_U": fmean(stream),
                                "candidate_repairs_per_stream": k})
        for position, index in enumerate(indices):
            predictions.append({"pool": scope, "pool_index": int(index),
                                "scores": {method: float(values[position]) for method, values in scores.items()}})
    return records, predictions


def describe(rows):
    grouped = defaultdict(list)
    for parent in rows:
        for item in parent["results"]:
            grouped[item["pool"], item["k"], item["method"], parent["day"]].append(item)
    result = {}
    for scope in POOLS:
        result[scope] = {}
        for k in TOP_K:
            methods = {}
            for method in METHODS:
                days = {day: {field: fmean(row[field] for row in group) for field in FIELDS}
                        for (pool, top, name, day), group in grouped.items() if (pool, top, name) == (scope, k, method)}
                methods[method] = {"days": days, **{field: fmean(day[field] for day in days.values()) for field in FIELDS}}
            model = methods[METHODS[0]]
            comparisons = {}
            for name in METHODS[1:]:
                rule = methods[name]
                daily = {day: model["days"][day][FIELDS[0]] - rule["days"][day][FIELDS[0]] for day in model["days"]}
                comparisons[name] = {**{field: model[field] - rule[field] for field in FIELDS}, "delta_by_day_U": daily,
                    "day_wins_ties_losses": [sum(v > TIE_TOLERANCE for v in daily.values()),
                        sum(abs(v) <= TIE_TOLERANCE for v in daily.values()), sum(v < -TIE_TOLERANCE for v in daily.values())]}
            result[scope][k] = {"methods": methods, "residual_minus_controls": comparisons}
    return result


def run(source, output):
    days = corpus(source)
    output.mkdir(exist_ok=False)
    started = perf_counter()
    # Fit solely on innovations in the audited original economic labels.
    folds = {day: fit({key: parents for key, parents in days.items() if key != day}) for day in sorted(days)}
    previous = index_rows(read_rows(R26 / "lodo01/predictions.jsonl"))
    parent_metrics = []
    with (output / "predictions.jsonl").open("x", encoding="utf8") as stream:
        for day, fit_info in folds.items():
            fold_start = perf_counter()
            for parent in days[day]:
                previous_scores = []
                for row in parent["rows"]:
                    old = previous[parent["parent_id"], row["pool_index"]]
                    if any(old[key] != row[key] for key in ("case", "day", "seed", "mean_gain_U", "gains_U")):
                        raise ValueError("Round 26 historical predictions did not belong to these held-out labels")
                    previous_scores.append(old["score"]["neural"])
                parent["historical"] = np.asarray(previous_scores)
                scores, predictions = evaluate_parent(parent, fit_info["lambda"])
                identity = {key: parent[key] for key in ("parent_id", "case", "day", "seed", "repair_seeds")}
                parent_metrics.append({**identity, "results": scores})
                for item in predictions:
                    stream.write(json.dumps({**identity, **item}, allow_nan=False) + "\n")
            fit_info["held_out_evaluation_s"] = perf_counter() - fold_start
    summary = describe(parent_metrics)
    qualifies = all(summary[PRIMARY][k]["residual_minus_controls"]["quality"][FIELDS[0]] > TIE_TOLERANCE for k in TOP_K)
    write(output / "per_parent.json", parent_metrics)
    write(output / "results.json", {"status": "PASS", "lambda_range": [0, 1], "L2": L2, "folds": folds,
                                     "parents": len(parent_metrics), "summary": summary, "source": str(source),
                                     "exceeds_quality_at_top1_and_top4": qualifies, "wall_s": perf_counter() - started})
    print(f"10 folds, 30 parents, spatial Top-1/4 above quality rule: {qualifies}", flush=True)


def main():
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument("--source", type=Path, default=R30)
    parser.add_argument("--output", type=Path, required=True)
    args = parser.parse_args()
    run(args.source, args.output)


if __name__ == "__main__":
    main()
