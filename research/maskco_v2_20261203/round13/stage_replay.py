"""Fit one fixed economic-preference recipe with actual search-state supervision."""

import argparse
from math import comb
from pathlib import Path
from statistics import fmean
import sys
from time import perf_counter

HERE = Path(__file__).resolve().parent
PROJ = HERE.parent
sys.path[:0] = [str(PROJ / name) for name in ("round03", "round02")]
from customer_training import PreferenceModel, design, fit_neural, make_pairs, np, psutil, read_json, read_jsonl, write_json

METHODS = ("distance", "economy", "old_raw_gap", "stage_blend")
K = (1, 4, 8)
EPS = 1e-7


def training(old, early, phase):
    sources = {"R_RC": old, "early": early, "phase": phase}
    X, win, lose, weight, meta = make_pairs(sources, "learned", economic=True)
    offset = 0
    for name, mass in (("R_RC", .5), ("early", .25), ("phase", .25)):
        count = meta[name]["training_strict_pairs"]
        weight[offset:offset + count] *= mass / meta[name]["weight"]
        meta[name]["weight"] = mass
        offset += count
    np.testing.assert_allclose(weight.sum(), 1.0, rtol=0, atol=1e-12)
    return (X, win, lose, weight), meta


def random_gain(gain, nearest, count=8):
    selected = set(map(int, nearest))
    baseline = max(0.0, float(gain[nearest].max()))
    rest = np.sort([max(baseline, float(value)) for index, value in enumerate(gain) if index not in selected])
    n = len(rest)
    count = min(count, n)
    if not count:
        return baseline
    denominator = comb(n, count)
    return sum(float(rest[j - 1]) * (comb(j - 1, count - 1) / denominator) for j in range(count, n + 1))


def evaluate(context, models, panel):
    actions = context["actions"]
    X = np.asarray([design(a, "learned") for a in actions])
    truth = np.asarray([a["gain_U"] for a in actions])
    score = {"distance": -X[:, 0], "economy": -X[:, 1],
             **{name: model.predict(X) for name, model in models.items()}}
    oracle = max(0.0, float(truth.max()))
    nearest = np.argsort(-score["distance"], kind="stable")[:8]
    nearset = set(map(int, nearest))
    fields = {key: context[key] for key in ("case", "country", "source_delivery_day", "geometry", "state", "bundle")}
    fields["panel"] = panel
    result = []
    for name, estimate in score.items():
        ranked = np.argsort(-estimate, kind="stable")
        for k in K:
            gain = max(0.0, float(truth[ranked[:k]].max()))
            result.append(dict(fields, method=name, k=str(k), regret_U=oracle - gain))
        hybrid = list(nearest) + [int(i) for i in ranked if i not in nearset][:8]
        gain = max(0.0, float(truth[hybrid].max()))
        result.append(dict(fields, method=name, k="hybrid16", regret_U=oracle - gain))
    result.append(dict(fields, method="distance_random_expectation", k="hybrid16",
                       regret_U=oracle - random_gain(truth, nearest)))
    prediction = dict(fields, X12=X.tolist(), gain_U=truth.tolist(),
                      scores={name: values.tolist() for name, values in score.items()})
    return result, prediction


def summarize(rows):
    panels = {}
    for panel in ("early", "phase"):
        selected = [r for r in rows if r["panel"] == panel]
        days = {}
        for day in sorted({r["source_delivery_day"] for r in selected}):
            subset = [r for r in selected if r["source_delivery_day"] == day]
            measures = {(r["method"], r["k"]) for r in subset}
            days[day] = dict(country=subset[0]["country"], regret_U={
                f"{name}/{k}": fmean(r["regret_U"] for r in subset if r["method"] == name and r["k"] == k)
                for name, k in sorted(measures)})
        countries = {country: {metric: fmean(d["regret_U"][metric] for d in days.values() if d["country"] == country)
                               for metric in next(iter(days.values()))["regret_U"]}
                     for country in ("BE", "NL")}
        panels[panel] = dict(by_day=days, by_country=countries, equal_country={
            metric: fmean(values[metric] for values in countries.values()) for metric in countries["BE"]})
    return panels


def main():
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument("--corpus", type=Path, required=True)
    parser.add_argument("--output", type=Path, required=True)
    args = parser.parse_args()
    psutil.Process().cpu_affinity([5])
    if read_json(args.corpus / "metrics.json")["status"] != "COMPLETE":
        raise ValueError("Complete phase-label corpus required")
    old = read_jsonl(PROJ / "round01/result01/actions.jsonl")
    early = read_jsonl(PROJ / "round03/customer_training01/actions.jsonl")
    phase = read_jsonl(args.corpus / "actions.jsonl")
    days = sorted({r["source_delivery_day"] for r in early})
    if len(days) != 10 or {r["source_delivery_day"] for r in phase} != set(days):
        raise ValueError("Expected the same ten development days")
    args.output.mkdir(parents=True, exist_ok=False)
    write_json(args.output / "plan.json", dict(days=days, source_weights=dict(R_RC=.5, early=.25, phase=.25),
                                                cpu=[5], seed=12204, epochs=300, learning_rate=.01, L2=.001))
    metadata = read_json(PROJ / "round03/customer_rankers01/metrics.json")
    records, predictions, folds = [], [], []
    started = perf_counter()
    for day in days:
        held = [r for r in early if r["source_delivery_day"] == day]
        geometry, = {r["geometry"] for r in held}
        train_early = [r for r in early if r["source_delivery_day"] != day]
        train_phase = [r for r in phase if r["source_delivery_day"] != day]
        if any(r["geometry"] == geometry for r in old + train_early + train_phase):
            raise ValueError("Held-day geometry appeared in training")
        arrays, meta = training(old, train_early, train_phase)
        before = perf_counter()
        learned, trace = fit_neural(*arrays)
        directory = args.output / day
        directory.mkdir()
        learned.save(directory / "stage_blend.npz")
        restored = PreferenceModel.load(directory / "stage_blend.npz")
        ref = next(r for r in metadata["folds"] if r["held_out_day"] == day)
        if day in ref["training_freight_days"] or ref["held_out_geometry"] != geometry:
            raise ValueError("Original raw-gap fold did not exclude the scored day")
        baseline = PreferenceModel.load(PROJ / "round03/customer_rankers01" / day / ref["fits"]["raw_gap"]["artifact"])
        models = dict(old_raw_gap=baseline, stage_blend=restored)
        for panel, corpus in (("early", early), ("phase", phase)):
            for context in corpus:
                if context["source_delivery_day"] != day:
                    continue
                X = np.asarray([design(a, "learned") for a in context["actions"]])
                np.testing.assert_allclose(restored.predict(X), learned.predict(X), atol=1e-12, rtol=0)
                rows, record = evaluate(context, models, panel)
                records.extend(rows)
                predictions.append(record)
        folds.append(dict(held_out_day=day, held_out_geometry=geometry, sources=meta,
                          training_freight_days=sorted({r["source_delivery_day"] for r in train_early + train_phase}),
                          training_freight_geometries=sorted({r["geometry"] for r in train_early + train_phase}),
                          trace=trace, elapsed_s=perf_counter() - before, strict_training_pairs=len(arrays[1]),
                          artifact=f"{day}/stage_blend.npz"))
        write_json(directory / "fit.json", folds[-1])
        print("Completed phase-supervision fold", day, "pairs", len(arrays[1]), flush=True)
    report = dict(status="COMPLETE", scope="repeated ten-day development; original and actual search-state pools",
                  folds=folds, panels=summarize(records), elapsed_s=perf_counter() - started)
    write_json(args.output / "metrics.json", report)
    write_json(args.output / "paired.json", records)
    with (args.output / "predictions.jsonl").open("w", encoding="utf-8") as stream:
        import json
        for row in predictions:
            stream.write(json.dumps(row, allow_nan=False) + "\n")
    print({panel: values["equal_country"] for panel, values in report["panels"].items()})


if __name__ == "__main__":
    main()
