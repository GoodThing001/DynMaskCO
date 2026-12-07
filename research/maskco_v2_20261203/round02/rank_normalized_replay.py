"""Train and compare raw versus within-pool rank-normalized neural preferences."""

import argparse
import csv
import json
from pathlib import Path
from statistics import fmean
from time import perf_counter

from multigeometry_replay import (
    ARCHIVE, CORPUS, HERE, LEARNED_DESIGNS, TOLERANCE_U, TOP_K, PreferenceModel,
    design, fit_neural, make_pairs, np, psutil, read_jsonl,
)

from scipy.stats import rankdata


NEURAL_METHODS = tuple(
    f"{scope}_{design_name}_{variant}"
    for scope in ("old", "mixed")
    for design_name in ("raw", "rank")
    for variant in LEARNED_DESIGNS
)
METHODS = ("distance", "economy", *NEURAL_METHODS)


def rank_design(matrix):
    """Replace each feature with its pool-level average rank in [-1, 1]."""
    rows = np.asarray(matrix, dtype=np.float64)
    if rows.ndim != 2 or len(rows) < 1 or not np.isfinite(rows).all():
        raise ValueError("Rank design requires a finite nonempty candidate feature matrix")
    if len(rows) == 1:
        return np.zeros_like(rows)
    ranks = rankdata(rows, method="average", axis=0)
    return 2 * (ranks - 1) / (len(rows) - 1) - 1


def normalized_contexts(contexts):
    result = []
    for context in contexts:
        actions = context["actions"]
        normalized = rank_design([design(action, "learned") for action in actions])
        ranked = [
            dict(action, distance=float(row[0]), economy=float(row[1]), features=row[2:].tolist())
            for action, row in zip(actions, normalized)
        ]
        result.append(dict(context, actions=ranked))
    return result


def fit_models(sources, output, prefix):
    models, fits = {}, {}
    for variant, feature_set in LEARNED_DESIGNS.items():
        X, win, lose, w, source_meta = make_pairs(sources, feature_set)
        key = f"{prefix}_rank_{variant}"
        model, trace = fit_neural(X, win, lose, w)
        path = output / f"{key}.npz"
        model.save(path)
        models[key] = model
        fits[key] = {"artifact": path.name, "sources": source_meta, "loss_trace": trace}
    return models, fits


def raw_models(reference, prefix, old_result_prefix):
    return {
        f"{prefix}_raw_{variant}": PreferenceModel.load(
            reference / f"{old_result_prefix}_neural_{variant}.npz"
        )
        for variant in LEARNED_DESIGNS
    }


def evaluate(original, ranked, old, mixed):
    fields = {key: original[key] for key in ("case", "country", "source_delivery_day", "geometry",
                                             "state", "bundle")}
    actions = original["actions"]
    truth = np.asarray([a["gain_U"] for a in actions])
    scores = {method: -np.asarray([a[method] for a in actions]) for method in ("distance", "economy")}
    pools = {"raw": actions, "rank": ranked["actions"]}
    rows, prediction_times = [], {}
    for name, model in {**old, **mixed}.items():
        _, representation, variant = name.split("_")
        X = np.asarray([design(a, LEARNED_DESIGNS[variant]) for a in pools[representation]])
        start = perf_counter()
        scores[name] = model.predict(X)
        prediction_times[name] = perf_counter() - start
    ranks = {name: np.argsort(-score, kind="stable") for name, score in scores.items()}
    best = max(0.0, float(truth.max()))
    for name, rank in ranks.items():
        for k in TOP_K:
            observed = max(0.0, float(truth[rank[:k]].max()))
            rows.append(dict(fields, method=name, k=k, oracle_U=best,
                             gain_U=observed, regret_U=best - observed))
    prediction = dict(fields, orders=[a["order"] for a in actions], gain_U=truth.tolist(),
                      scores={k: v.tolist() for k, v in scores.items()},
                      ranked_original_indices_zero_based={k: v.tolist() for k, v in ranks.items()})
    return rows, prediction, prediction_times


def average_rows(rows):
    return {method: {k: fmean(row["regret_U"] for row in rows
                              if row["method"] == method and row["k"] == k)
                     for k in TOP_K} for method in METHODS}


def summarize(rows):
    by_day = {}
    for day in sorted({r["source_delivery_day"] for r in rows}):
        chosen = [row for row in rows if row["source_delivery_day"] == day]
        by_day[day] = dict(country=chosen[0]["country"], case=chosen[0]["case"],
                           geometry=chosen[0]["geometry"], regret_U=average_rows(chosen))
    by_country = {}
    for country in sorted({day["country"] for day in by_day.values()}):
        chosen = [day["regret_U"] for day in by_day.values() if day["country"] == country]
        by_country[country] = {m: {k: fmean(day[m][k] for day in chosen) for k in TOP_K}
                               for m in METHODS}
    aggregate = {m: {k: fmean(c[m][k] for c in by_country.values()) for k in TOP_K} for m in METHODS}
    return by_day, by_country, aggregate


def verify_raw(by_day, reference):
    aliases = {"distance": "distance", "economy": "economy"}
    aliases.update({new: new.replace("old_raw_", "matched_old_neural_").replace("mixed_raw_", "mixed_neural_")
                    for new in NEURAL_METHODS if "_raw_" in new})
    for result in by_day.values():
        previous = reference["regret_U_by_case"][result["case"]]["regret_U"]
        for name, baseline in aliases.items():
            np.testing.assert_allclose([result["regret_U"][name][k] for k in TOP_K],
                                       [previous[baseline][str(k)] for k in TOP_K], rtol=0, atol=1e-12)


def main():
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument("--output", type=Path, default=HERE / "rank_normalized01")
    args = parser.parse_args()
    psutil.Process().cpu_affinity([5])
    started = perf_counter()
    reference = HERE / "multigeometry01"
    baseline = json.loads((reference / "metrics.json").read_text(encoding="utf-8"))
    freight = read_jsonl(CORPUS)
    old_rank = normalized_contexts(read_jsonl(ARCHIVE))
    freight_rank = normalized_contexts(freight)
    args.output.mkdir(parents=True, exist_ok=False)
    old, old_fits = fit_models({"R_RC": old_rank}, args.output, "old")
    old.update(raw_models(reference, "old", "matched_old"))
    all_rows, all_predictions, folds = [], [], []
    timings = {key: [] for key in NEURAL_METHODS}
    for fold in baseline["folds"]:
        day = fold["held_out_day"]
        training_days = set(fold["training_freight_days"])
        train_freight = [context for context in freight_rank
                         if context["source_delivery_day"] in training_days]
        if any(context["geometry"] == fold["held_out_geometry"] for context in train_freight):
            raise ValueError(f"Held-out geometry found in training for {day}")
        directory = args.output / day
        directory.mkdir()
        mixed, fits = fit_models({"R_RC": old_rank, "VRPPDL": train_freight}, directory, "mixed")
        mixed.update(raw_models(reference / day, "mixed", "mixed"))
        folds.append({
            "held_out_day": day, "held_out_cases": fold["held_out_cases"],
            "held_out_geometry": fold["held_out_geometry"],
            "training_freight_days": sorted(training_days), "fits": fits,
        })
        for original, ranked in zip(freight, freight_rank):
            if original["source_delivery_day"] != day:
                continue
            rows, prediction, times = evaluate(original, ranked, old, mixed)
            all_rows.extend(rows)
            all_predictions.append(prediction)
            for method, elapsed in times.items():
                timings[method].append(elapsed)
        print(f"Completed holdout {day}", flush=True)
    by_day, by_country, aggregate = summarize(all_rows)
    verify_raw(by_day, baseline)

    relative = {scope: {
        country: result[f"{scope}_rank_full"][4] - result[f"{scope}_raw_full"][4]
        for country, result in (*by_country.items(), ("equal_country", aggregate))
    } for scope in ("old", "mixed")}
    continue_to_online = all(
        changes["equal_country"] < 0 and max(changes.values()) <= TOLERANCE_U
        for changes in relative.values()
    )
    metrics = {
        "evidence_role": "repeated VRPPDL development panel; old-only transfer and leave-one-day-out",
        "days": len(by_day), "contexts": len(all_predictions),
        "labeled_actions": sum(len(p["orders"]) for p in all_predictions),
        "old_fits": old_fits, "folds": folds, "regret_U_by_day": by_day,
        "regret_U_by_country": by_country, "regret_U_equal_country": aggregate,
        "top4_relative_full_rank_minus_raw_U": relative,
        "prioritize_online_under_registered_protocol": continue_to_online,
        "prepared_matrix_prediction_timing": {
            k: {"contexts": len(v), "median_ms_per_context": float(np.median(v) * 1000)}
            for k, v in timings.items()
        },
        "logical_cpus": psutil.Process().cpu_affinity(), "elapsed_s": perf_counter() - started,
    }
    (args.output / "metrics.json").write_text(json.dumps(metrics, indent=2, allow_nan=False) + "\n",
                                               encoding="utf-8")
    (args.output / "predictions.jsonl").write_text(
        "".join(json.dumps(p, allow_nan=False) + "\n" for p in all_predictions), encoding="utf-8",
    )
    with (args.output / "paired.csv").open("w", encoding="utf-8", newline="") as handle:
        writer = csv.DictWriter(handle, fieldnames=list(all_rows[0]))
        writer.writeheader()
        writer.writerows(all_rows)
    print(json.dumps(aggregate, indent=2))


if __name__ == "__main__":
    main()
