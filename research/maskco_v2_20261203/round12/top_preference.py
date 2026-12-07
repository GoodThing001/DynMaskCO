"""Compare best-versus-rest utility supervision with the original gap-weighted model."""

import argparse
from collections import Counter
import csv
import json
from pathlib import Path
from statistics import fmean
import sys
from time import perf_counter


HERE = Path(__file__).resolve().parent
ROUND03 = HERE.parent / "round03"
sys.path.insert(0, str(ROUND03))
from customer_training import PreferenceModel, ROUND01, TOP_K, TOLERANCE, design, fit_neural, np, psutil
from multigeometry_replay import read_jsonl


METHODS = ("distance", "raw_gap", "top_gap")


def best_pairs(gain):
    gap = gain.max() - gain
    best = np.flatnonzero(gap <= TOLERANCE)
    worse = np.flatnonzero(gap > TOLERANCE)
    winner = np.repeat(best, len(worse))
    loser = np.tile(worse, len(best))
    return winner, loser, gap[loser]


def build_training(sources):
    vectors, win, lose, weights, details = [], [], [], [], {}
    offset = 0
    for name, contexts in sources.items():
        informative = []
        for c in contexts:
            gains = np.array([a["gain_U"] for a in c["actions"]])
            winner, loser, gaps = best_pairs(gains)
            if len(winner):
                informative.append((c, winner, loser, gaps))
        count = Counter(c["case"] for c, *_ in informative)
        source_mass = 0.0
        for c, winner, loser, gaps in informative:
            vectors.extend(design(a, "learned") for a in c["actions"])
            win.append(winner + offset)
            lose.append(loser + offset)
            context_weight = 0.5 / len(count) / count[c["case"]]
            weights.append(context_weight * gaps / gaps.sum())
            source_mass += context_weight
            offset += len(c["actions"])
        np.testing.assert_allclose(source_mass, 0.5, rtol=0, atol=1e-12)
        details[name] = {"informative_pools": len(informative), "informative_cases": len(count),
                         "source_total_mass": source_mass}
    return np.asarray(vectors), np.concatenate(win), np.concatenate(lose), np.concatenate(weights), details


def identity(row):
    return row["case"], row["state"], row["bundle"]


def summarize(rows):
    days = {}
    for day in sorted({r["source_delivery_day"] for r in rows}):
        group = [r for r in rows if r["source_delivery_day"] == day]
        days[day] = {
            "country": group[0]["country"], "regret_U": {
                method: {k: fmean(r["regret_U"] for r in group if r["method"] == method and r["k"] == k)
                         for k in TOP_K} for method in METHODS
            },
        }
    def average(groups):
        return {method: {k: fmean(g[method][k] for g in groups) for k in TOP_K} for method in METHODS}
    countries = {c: average([g["regret_U"] for g in days.values() if g["country"] == c]) for c in ("BE", "NL")}
    def compare(reference, k):
        changes = [d["regret_U"]["top_gap"][k] - d["regret_U"][reference][k] for d in days.values()]
        wins, losses = sum(d < -TOLERANCE for d in changes), sum(d > TOLERANCE for d in changes)
        return {"mean_change_regret_U": fmean(changes), "wins": wins,
                "ties": len(changes) - wins - losses, "losses": losses}
    return days, countries, average(list(countries.values())), {
        baseline: {k: compare(baseline, k) for k in TOP_K} for baseline in ("distance", "raw_gap")
    }


def write(path, value):
    path.write_text(json.dumps(value, indent=2, allow_nan=False) + "\n", encoding="utf-8")


def main():
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument("--output", type=Path, default=HERE / "top_preference01")
    args = parser.parse_args()
    psutil.Process().cpu_affinity([1])
    args.output.mkdir(parents=True, exist_ok=False)
    started = perf_counter()
    local = read_jsonl(ROUND01 / "result01/actions.jsonl")
    freight = read_jsonl(ROUND03 / "customer_training01/actions.jsonl")
    reference = ROUND03 / "customer_rankers01"
    original = json.loads((reference / "metrics.json").read_text(encoding="utf-8"))
    archived = {identity(c): c for c in read_jsonl(reference / "predictions.jsonl")}
    if len(local) != 68 or len(freight) != 40 or len(original["folds"]) != 10:
        raise ValueError("Expected the original registered local action corpus and ten development folds")
    rows, predictions, folds = [], [], []
    reloaded = 0
    for fold in original["folds"]:
        day = fold["held_out_day"]
        held = [c for c in freight if c["source_delivery_day"] == day]
        training = [c for c in freight if c["source_delivery_day"] in fold["training_freight_days"]]
        if {c["geometry"] for c in held} != {fold["held_out_geometry"]} or (
            fold["held_out_geometry"] in {c["geometry"] for c in local + training}
        ):
            raise ValueError(f"Held day geometry appears in training for {day}")
        X, win, lose, weights, details = build_training({"R_RC": local, "VRPPDL": training})
        np.testing.assert_allclose(weights.sum(), 1.0, atol=1e-12, rtol=0)
        baseline_model = PreferenceModel.load(reference / day / fold["fits"]["raw_gap"]["artifact"])
        model, trace = fit_neural(X, win, lose, weights)
        np.testing.assert_array_equal(model.mean, baseline_model.mean)
        np.testing.assert_array_equal(model.scale, baseline_model.scale)
        folder = args.output / day
        folder.mkdir()
        path = folder / "top_gap.npz"
        model.save(path)
        loaded = PreferenceModel.load(path)
        for context in held:
            a = context["actions"]
            input_rows = np.asarray([design(action, "learned") for action in a])
            truth = np.asarray([action["gain_U"] for action in a])
            expected = archived[identity(context)]
            if expected["orders"] != [action["order"] for action in a] or expected["gain_U"] != truth.tolist():
                raise ValueError("The original held-out action order or gain changed")
            values = {"distance": -input_rows[:, 0], "raw_gap": baseline_model.predict(input_rows),
                      "top_gap": loaded.predict(input_rows)}
            np.testing.assert_allclose(values["raw_gap"], expected["scores"]["raw_gap"], rtol=0, atol=1e-12)
            np.testing.assert_allclose(values["top_gap"], model.predict(input_rows), rtol=0, atol=1e-12)
            reloaded += len(truth)
            keys = {key: context[key] for key in ("case", "country", "state", "bundle", "source_delivery_day", "geometry")}
            predictions.append(dict(keys, labels_U=truth.tolist(), orders=expected["orders"],
                                    scores={key: arr.tolist() for key, arr in values.items()}))
            best = max(0.0, float(truth.max()))
            for name, score in values.items():
                ranked = np.argsort(-score, kind="stable")
                for k in TOP_K:
                    found = max(0.0, float(truth[ranked[:k]].max()))
                    rows.append(dict(keys, method=name, k=k, regret_U=best - found))
        report = {"held_out_day": day, "held_out_geometry": fold["held_out_geometry"],
                  "training_days": fold["training_freight_days"], "training_actions": len(X),
                  "best_preference_pairs": len(win), "by_source": details, "loss_trace": trace}
        folds.append(report)
        write(folder / "fit.json", report)
        print(day, len(win), "best-to-other pairs", flush=True)
    daily, countries, summary, contrasts = summarize(rows)
    for method in ("distance", "raw_gap"):
        np.testing.assert_allclose([summary[method][k] for k in TOP_K],
                                   [original["regret_U_equal_country"][method][str(k)] for k in TOP_K],
                                   rtol=0, atol=1e-12)
    report = {
        "scope": "matched supervision on repeated customer-action development days",
        "folds": folds, "parameters": 224, "heldout_labels": reloaded,
        "regret_U_by_day": daily, "regret_U_by_country": countries,
        "regret_U_equal_country": summary, "matched_contrasts": contrasts,
        "elapsed_s": perf_counter() - started,
    }
    write(args.output / "metrics.json", report)
    (args.output / "predictions.jsonl").write_text(
        "".join(json.dumps(row, allow_nan=False) + "\n" for row in predictions), encoding="utf-8",
    )
    with (args.output / "paired.csv").open("w", encoding="utf-8", newline="") as handle:
        writer = csv.DictWriter(handle, fieldnames=list(rows[0]))
        writer.writeheader()
        writer.writerows(rows)
    print(json.dumps({"regret": summary, "contrasts": contrasts}, indent=2))


if __name__ == "__main__":
    main()
