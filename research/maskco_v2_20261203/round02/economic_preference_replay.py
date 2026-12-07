"""Compare uniform and economic-gap weights for the same neural preference loss."""

import argparse
import csv
import json
from pathlib import Path
from statistics import fmean
from time import perf_counter

from multigeometry_replay import (
    ARCHIVE, CORPUS, HERE, TOP_K, PreferenceModel, design, fit_neural, make_pairs,
    np, psutil, read_jsonl,
)
from neural_preference_replay import ROUND01, training_pairs


METHODS = ("distance", "economy", "uniform", "economic")


def fit_model(X, winner, loser, weights, reference, destination):
    comparator = PreferenceModel.load(reference)
    model, trace = fit_neural(X, winner, loser, weights)
    np.testing.assert_array_equal(model.mean, comparator.mean)
    np.testing.assert_array_equal(model.scale, comparator.scale)
    model.save(destination)
    np.testing.assert_allclose(weights.sum(), 1.0, rtol=0, atol=1e-12)
    return {"uniform": comparator, "economic": model}, {
        "artifact": destination.name,
        "uniform_model": reference.relative_to(HERE).as_posix(),
        "training_actions": len(X), "training_pairs": len(weights), "loss_trace": trace,
    }


def add_result(context, models, rows, predictions):
    actions = context["actions"]
    X = [design(action, "learned") for action in actions]
    truth = np.asarray([action["gain_U"] for action in actions])
    scores = {method: -np.asarray([action[method] for action in actions])
              for method in ("distance", "economy")}
    scores.update({method: model.predict(X) for method, model in models.items()})
    fields = {key: context[key] for key in ("case", "geometry", "state", "bundle")}
    if "source_delivery_day" in context:
        fields.update(country=context["country"], source_delivery_day=context["source_delivery_day"])
    predictions.append(dict(fields, orders=[action["order"] for action in actions],
                            gain_U=truth.tolist(), scores={method: s.tolist() for method, s in scores.items()}))
    oracle = max(0.0, float(truth.max()))
    for method, score in scores.items():
        rank = np.argsort(-score, kind="stable")
        for k in TOP_K:
            best = max(0.0, float(truth[rank[:k]].max()))
            rows.append(dict(fields, method=method, k=k, oracle_U=oracle, gain_U=best, regret_U=oracle - best))


def average(rows):
    return {
        method: {k: fmean(row["regret_U"] for row in rows if row["method"] == method and row["k"] == k)
                 for k in TOP_K}
        for method in METHODS
    }


def group_average(group):
    return {method: {k: fmean(unit[method][k] for unit in group) for k in TOP_K} for method in METHODS}


def summarize(rows, grouping):
    cases = {}
    for case in sorted({r["case"] for r in rows}):
        subset = [r for r in rows if r["case"] == case]
        cases[case] = {"group": subset[0][grouping], "regret_U": average(subset)}
    groups = {
        group: group_average([case["regret_U"] for case in cases.values() if case["group"] == group])
        for group in sorted({case["group"] for case in cases.values()})
    }
    return cases, groups, group_average(list(groups.values()))


def verify_uniform(actual, reference):
    np.testing.assert_allclose([actual[k] for k in TOP_K], [reference[str(k)] for k in TOP_K],
                               rtol=0, atol=1e-12)


def save_results(output, fits, rows, predictions, grouping, groups, aggregate, cases, started):
    metrics = {
        "evidence_role": "repeated development replay",
        "contexts": len(predictions), "labeled_actions": sum(len(p["orders"]) for p in predictions),
        "grouping": grouping, "fits": fits,
        "regret_U_by_case": cases, "regret_U_by_group": groups, "regret_U_equal_group": aggregate,
        "top4_change_economic_minus_uniform_U": {
            group: regret["economic"][4] - regret["uniform"][4] for group, regret in groups.items()
        },
        "elapsed_s": perf_counter() - started,
    }
    (output / "metrics.json").write_text(json.dumps(metrics, indent=2, allow_nan=False) + "\n",
                                        encoding="utf-8")
    (output / "predictions.jsonl").write_text(
        "".join(json.dumps(record, allow_nan=False) + "\n" for record in predictions), encoding="utf-8",
    )
    with (output / "paired.csv").open("w", encoding="utf-8", newline="") as handle:
        writer = csv.DictWriter(handle, fieldnames=list(rows[0]))
        writer.writeheader()
        writer.writerows(rows)
    print(output.name, json.dumps(aggregate), flush=True)


def run_old_panel(contexts, reference, output):
    started = perf_counter()
    output.mkdir()
    baseline = json.loads((reference / "metrics.json").read_text(encoding="utf-8"))
    geometry_models = {f["geometry"]: f["artifact"] for f in baseline["fits"] if f["method"] == "learned"}
    fits, rows, predictions = [], [], []
    for fold, (geometry, artifact) in enumerate(sorted(geometry_models.items())):
        train = [context for context in contexts if context["geometry"] != geometry]
        X, winner, loser, weights, used = training_pairs(train, "learned", economic=True)
        model, summary = fit_model(X, winner, loser, weights,
                                   reference / artifact, output / f"fold{fold}_economic.npz")
        fits.append(dict(summary, held_out_geometry=geometry, informative_contexts=used))
        for context in contexts:
            if context["geometry"] == geometry:
                add_result(context, model, rows, predictions)
    cases, groups, aggregate = summarize(rows, "geometry")
    for geometry, values in groups.items():
        verify_uniform(values["uniform"], baseline["regret_U_by_geometry"][geometry]["learned"])
    save_results(output, fits, rows, predictions, "geometry", groups, aggregate, cases, started)


def run_freight(old, freight, reference, output, *, mixed):
    started = perf_counter()
    output.mkdir()
    baseline = json.loads((reference / "metrics.json").read_text(encoding="utf-8"))
    fits, rows, predictions = [], [], []
    if not mixed:
        X, winner, loser, weights, metadata = make_pairs({"R_RC": old}, "learned", economic=True)
        model, summary = fit_model(X, winner, loser, weights, reference / "matched_old_neural_full.npz",
                                   output / "economic.npz")
        fits.append(dict(summary, training_sources=metadata))
        for context in freight:
            add_result(context, model, rows, predictions)
    else:
        for fold in baseline["folds"]:
            day = fold["held_out_day"]
            days = set(fold["training_freight_days"])
            training = [context for context in freight if context["source_delivery_day"] in days]
            if any(c["geometry"] == fold["held_out_geometry"] for c in training):
                raise ValueError(f"Held-out geometry found in training for {day}")
            X, winner, loser, weights, metadata = make_pairs(
                {"R_RC": old, "VRPPDL": training}, "learned", economic=True,
            )
            model, summary = fit_model(X, winner, loser, weights, reference / day / "mixed_neural_full.npz",
                                       output / f"{day}_economic.npz")
            fits.append(dict(summary, held_out_day=day, held_out_geometry=fold["held_out_geometry"],
                             training_freight_days=sorted(days), training_sources=metadata))
            for context in freight:
                if context["source_delivery_day"] == day:
                    add_result(context, model, rows, predictions)
            print(f"Completed economic loss fit for {day}", flush=True)
    cases, groups, aggregate = summarize(rows, "country")
    method = "mixed_neural_full" if mixed else "matched_old_neural_full"
    for case, values in cases.items():
        verify_uniform(values["regret_U"]["uniform"], baseline["regret_U_by_case"][case]["regret_U"][method])
    save_results(output, fits, rows, predictions, "country", groups, aggregate, cases, started)


def main():
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument("--output", type=Path, default=HERE / "economic_preference01")
    args = parser.parse_args()
    psutil.Process().cpu_affinity([5])
    args.output.mkdir(parents=True, exist_ok=False)
    old = read_jsonl(ARCHIVE)
    freight = read_jsonl(CORPUS)
    reference = HERE / "neural_pairwise01"
    run_old_panel(read_jsonl(ROUND01 / "result01/actions.jsonl"), reference / "local", args.output / "local")
    run_old_panel(old, reference / "archive", args.output / "archive")
    run_freight(old, freight, HERE / "multigeometry01", args.output / "freight_old", mixed=False)
    run_freight(old, freight, HERE / "multigeometry01", args.output / "freight_mixed", mixed=True)


if __name__ == "__main__":
    main()
