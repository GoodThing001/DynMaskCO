"""Replay the same neural preference recipe with and without absolute order context."""

import argparse
import csv
import json
from pathlib import Path
from time import perf_counter

from neural_preference_replay import ROUND01, TOP_K, PreferenceModel, design, fit, np
from replay import ProfitTask, Scope, identity, restricted_scope
from directed_features import prepare_features
from contextual_preference import base_context, score_orders


METHODS = ("delta", "contextual")


def prepare_contexts(contexts, tasks):
    prepared = []
    for row in contexts:
        base = base_context(tasks[row["case"]], row["base_order"])
        actions = [dict(action, features=(*action["features"], *base)) for action in row["actions"]]
        prepared.append(dict(row, actions=actions))
    return prepared


def live_scores(method, model, task, base, orders):
    if method == "contextual":
        return score_orders(model, task, base, orders)
    score = prepare_features(task, base)
    rows = []
    for order in orders:
        distance, economy, directed = score(order)
        rows.append((distance, economy, *directed))
    return model.predict(rows)


def evaluate(contexts, tasks, reference, output):
    prepared = prepare_contexts(contexts, tasks)
    baseline = json.loads((reference / "metrics.json").read_text(encoding="utf-8"))
    geometry_models = {f["geometry"]: f["artifact"] for f in baseline["fits"] if f["method"] == "learned"}
    fits, rows, predictions = [], [], []
    times = {method: [] for method in METHODS}
    for fold, geometry in enumerate(sorted(geometry_models)):
        training = [c for c in prepared if c["geometry"] != geometry]
        model, diagnostics = fit(training, "learned")
        filename = f"fold{fold}_contextual.npz"
        model.save(output / filename)
        fits.append(dict(diagnostics, geometry=geometry, artifact=filename))
        models = {
            "delta": PreferenceModel.load(reference / geometry_models[geometry]),
            "contextual": model,
        }
        for original, contextual in zip(contexts, prepared):
            actions = original["actions"]
            if original["geometry"] != geometry or not actions:
                continue
            fields = {key: original[key] for key in ("geometry", "case", "state", "bundle")}
            orders = [action["order"] for action in actions]
            truth = np.asarray([action["gain_U"] for action in actions])
            oracle = max(0.0, float(truth.max()))
            prediction = dict(fields, orders=orders, gain_U=truth.tolist(), utility={})
            # Alternate timing order within the same process and compare matching online inputs.
            timing_order = METHODS if len(predictions) % 2 == 0 else reversed(METHODS)
            for method in timing_order:
                candidate_rows = original["actions"] if method == "delta" else contextual["actions"]
                estimates = models[method].predict([design(a, "learned") for a in candidate_rows])
                start = perf_counter()
                online_estimates = live_scores(
                    method, models[method], tasks[original["case"]], original["base_order"], orders,
                )
                times[method].append(perf_counter() - start)
                # Archive distance scores use a numerically equivalent expression.
                np.testing.assert_allclose(estimates, online_estimates, rtol=0, atol=1e-10)
                prediction["utility"][method] = estimates.tolist()
                selected = np.argsort(-estimates, kind="stable")
                for k in TOP_K:
                    found = max(0.0, float(truth[selected[:k]].max()))
                    rows.append(dict(fields, method=method, k=k, oracle_U=oracle,
                                     gain_U=found, regret_U=oracle - found))
            predictions.append(prediction)
    return baseline, fits, rows, predictions, times


def summarize(rows):
    geometries = sorted({row["geometry"] for row in rows})
    group = {}
    for geometry in geometries:
        subset = [row for row in rows if row["geometry"] == geometry]
        cases = sorted({row["case"] for row in subset})
        group[geometry] = {}
        for method in METHODS:
            means = {}
            for k in TOP_K:
                per_case = [
                    np.mean([row["regret_U"] for row in subset
                             if row["case"] == case and row["method"] == method and row["k"] == k])
                    for case in cases
                ]
                means[k] = float(np.mean(per_case))
            group[geometry][method] = means
    aggregate = {
        method: {k: float(np.mean([group[g][method][k] for g in geometries])) for k in TOP_K}
        for method in METHODS
    }
    return group, aggregate


def run(name, actions, reference, output):
    contexts = [json.loads(line) for line in actions.read_text(encoding="utf-8").splitlines()]
    cases = sorted({c["case"] for c in contexts})
    scope = Scope(f"maskco_v2_round02_contextual_{name}",
                  frozenset(identity(case, 0, "train") for case in cases))
    started = perf_counter()
    output.mkdir()
    with restricted_scope(scope):
        tasks = {case: ProfitTask(case, fold=0, role="train") for case in cases}
        baseline, fits, rows, predictions, times = evaluate(contexts, tasks, reference, output)
    group, aggregate = summarize(rows)
    for geometry, values in group.items():
        expected = baseline["regret_U_by_geometry"][geometry]["learned"]
        np.testing.assert_allclose([values["delta"][k] for k in TOP_K],
                                   [expected[str(k)] for k in TOP_K], rtol=0, atol=1e-12)
    metrics = {
        "evidence_role": "repeated development panel; leave-one-geometry-out",
        "contexts": len(contexts),
        "labeled_actions": sum(len(row["actions"]) for row in contexts),
        "geometry_groups": len(group),
        "fits": fits,
        "regret_U_by_geometry": group,
        "regret_U_equal_geometry": aggregate,
        "top4_change_contextual_minus_delta_U": {
            g: values["contextual"][4] - values["delta"][4] for g, values in group.items()
        },
        "online_scoring_time": {
            method: {"contexts": len(values), "total_s": float(sum(values)),
                     "median_ms_per_context": 1000 * float(np.median(values))}
            for method, values in times.items()
        },
        "elapsed_s": perf_counter() - started,
    }
    (output / "metrics.json").write_text(json.dumps(metrics, indent=2) + "\n", encoding="utf-8")
    (output / "predictions.jsonl").write_text(
        "".join(json.dumps(row) + "\n" for row in predictions), encoding="utf-8",
    )
    with (output / "paired.csv").open("w", encoding="utf-8", newline="") as handle:
        writer = csv.DictWriter(handle, fieldnames=list(rows[0]))
        writer.writeheader()
        writer.writerows(rows)
    print(name, json.dumps(aggregate), flush=True)
    return metrics


def main():
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument("--output", type=Path, default=Path(__file__).parent / "contextual_preference01")
    args = parser.parse_args()
    args.output.mkdir(parents=True, exist_ok=False)
    reference = Path(__file__).parent / "neural_pairwise01"
    panels = {}
    for name, folder in (("local", "result01"), ("archive", "archive_result01")):
        panels[name] = run(name, ROUND01 / folder / "actions.jsonl", reference / name, args.output / name)
    passed = all(
        panel["regret_U_equal_geometry"]["contextual"][4] < panel["regret_U_equal_geometry"]["delta"][4]
        and max(panel["top4_change_contextual_minus_delta_U"].values()) <= 0.0
        for panel in panels.values()
    )
    decision = "PASS_CONTEXTUAL" if passed else "STOP_CONTEXTUAL"
    (args.output / "decision.json").write_text(
        json.dumps({"decision": decision}, indent=2) + "\n", encoding="utf-8",
    )
    print(decision, flush=True)


if __name__ == "__main__":
    main()
