"""Decompose audited repair outcomes and compare objective-dependent choices."""

import argparse
from collections import defaultdict
import json
from pathlib import Path
from statistics import fmean
from time import perf_counter

EPS = 1e-6


def read(path):
    return json.loads(path.read_text(encoding="utf-8-sig"))


def records(path):
    return [json.loads(line) for line in path.read_text(encoding="utf-8-sig").splitlines() if line.strip()]


def select(rows, credit):
    maximum = max(row[credit] for row in rows)
    tied = [row for row in rows if abs(row[credit] - maximum) < 1e-9]
    return dict(expected_economic_gain_U=fmean(row["economic_gain_U"] for row in tied),
                selected_pool_indices=[row["pool_index"] for row in tied], tied=len(tied))


def summarize(contexts):
    days = sorted({row["day"] for row in contexts})
    scalar_keys = ("economic_oracle_U", "distance_selected_U", "native_selected_U", "random_U",
                   "distance_selection_regret_U", "native_selection_regret_U", "mean_global_split_gain_U",
                   "mean_quality_gain_U", "mean_distance_gain_U", "mean_cold_gain_U",
                   "mean_net_split_extra_U", "split_credit_range_U")
    by_day = {day: {key: fmean(row[key] for row in contexts if row["day"] == day)
                    for key in scalar_keys} for day in days}
    return dict(contexts=len(contexts), days=len(days),
                day_equal={key: fmean(row[key] for row in by_day.values()) for key in scalar_keys},
                by_day=by_day,
                contexts_with_distance_regret=sum(row["distance_selection_regret_U"] > EPS for row in contexts),
                contexts_with_native_regret=sum(row["native_selection_regret_U"] > EPS for row in contexts),
                contexts_with_variable_split_credit=sum(row["split_credit_range_U"] > EPS for row in contexts),
                cases=contexts)


def main():
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument("--input", type=Path, required=True)
    parser.add_argument("--output", type=Path, required=True)
    args = parser.parse_args()
    start = perf_counter()
    plan = read(args.input / "plan.json")
    inputs = read(args.input / "inputs.json")
    receipt = read(args.input / "summary.json")
    labels = records(args.input / "labels.jsonl")
    trials = records(args.input / "trials.jsonl")
    if len(plan["parents"]) != 30 or len(labels) != 960 or len(trials) != 2880:
        raise ValueError("Expected the fixed complete thirty-parent acquisition")
    if (receipt.get("status"), receipt.get("independent_repair_and_split_audits"),
            receipt.get("independent_parent_audits")) != ("COMPLETE", 5760, 30):
        raise ValueError("Completed strict source audit required")
    lookup = {(row["parent_id"], row["pool_index"]): row for row in labels}
    grouped = defaultdict(list)
    max_error = 0.0
    for trial in trials:
        parent = plan["parents"][trial["parent_id"]]
        before, final = parent["parent_score"], trial["final_score"]
        repair = trial["repair_score"]
        cost_per_km = inputs[parent["case"]]["params"][4]
        distance_gain = cost_per_km * (before["distance_km"] - final["distance_km"])
        quality_gain = before["quality_loss_value_U"] - final["quality_loss_value_U"]
        cold_gain = before["refrigeration_cost_U"] - final["refrigeration_cost_U"]
        native_gain = repair["net_benefit_U"] - before["net_benefit_U"]
        recut_gain = final["net_benefit_U"] - repair["net_benefit_U"]
        reference_gain = parent["reference_U"] - before["net_benefit_U"]
        value = final["net_benefit_U"] - parent["reference_U"]
        errors = (abs(distance_gain + quality_gain + cold_gain - trial["gain_U"]),
                  abs(native_gain + recut_gain - reference_gain - value),
                  abs(value - trial["gain_over_unedited_U"]))
        max_error = max(max_error, *errors)
        if max_error > EPS:
            raise ValueError("Economic component or Split credit decomposition differs")
        grouped[trial["parent_id"], trial["pool_index"]].append(dict(
            stream=trial["stream_index"], economic_gain_U=value, distance_gain_U=distance_gain,
            quality_gain_U=quality_gain, cold_gain_U=cold_gain,
            native_gain_U=native_gain, global_split_gain_U=recut_gain,
            parent_reference_gain_U=reference_gain))
    pools = []
    for key, rows in grouped.items():
        label = lookup[key]
        if sorted(row["stream"] for row in rows) != [0, 1, 2]:
            raise ValueError("Each pool requires the three registered repair streams")
        pooled = {name: fmean(row[name] for row in rows) for name in rows[0] if name != "stream"}
        if abs(pooled["economic_gain_U"] - label["mean_gain_U"]) > EPS:
            raise ValueError("Pooled economic credit differs from the audited training label")
        pools.append(dict(parent_id=key[0], pool_index=key[1], day=label["day"],
                          family=label["family"], **pooled))
    results = {}
    for support in ("spatial", "all"):
        contexts = []
        for parent_id in plan["parents"]:
            rows = [row for row in pools if row["parent_id"] == parent_id and
                    (support == "all" or row["family"] == "spatial")]
            if len(rows) != (32 if support == "all" else 24):
                raise ValueError("Candidate support differs from the fixed spatial panel")
            economic = select(rows, "economic_gain_U")
            distance = select(rows, "distance_gain_U")
            native = select(rows, "native_gain_U")
            contexts.append(dict(parent_id=parent_id, day=rows[0]["day"],
                economic_oracle_U=economic["expected_economic_gain_U"],
                distance_selected_U=distance["expected_economic_gain_U"],
                native_selected_U=native["expected_economic_gain_U"],
                random_U=fmean(row["economic_gain_U"] for row in rows),
                distance_selection_regret_U=economic["expected_economic_gain_U"] - distance["expected_economic_gain_U"],
                native_selection_regret_U=economic["expected_economic_gain_U"] - native["expected_economic_gain_U"],
                mean_global_split_gain_U=fmean(row["global_split_gain_U"] for row in rows),
                mean_quality_gain_U=fmean(row["quality_gain_U"] for row in rows),
                mean_distance_gain_U=fmean(row["distance_gain_U"] for row in rows),
                mean_cold_gain_U=fmean(row["cold_gain_U"] for row in rows),
                mean_net_split_extra_U=fmean(row["global_split_gain_U"] - row["parent_reference_gain_U"] for row in rows),
                split_credit_range_U=max(row["global_split_gain_U"] for row in rows) - min(row["global_split_gain_U"] for row in rows),
                economic=economic, distance=distance, native=native))
        results[support] = summarize(contexts)
    args.output.mkdir(parents=True, exist_ok=False)
    report = dict(status="COMPLETE", parents=30, pools=len(pools), trials=len(trials),
                  max_decomposition_error_U=max_error, analysis_s=perf_counter()-start,
                  interpretation="Post-repair objective-credit analysis; all three oracle priorities require outcome labels",
                  supports=results)
    (args.output / "summary.json").write_text(json.dumps(report, ensure_ascii=False, indent=2) + "\n", encoding="utf-8")
    (args.output / "pool_credits.json").write_text(json.dumps(pools, ensure_ascii=False) + "\n", encoding="utf-8")
    print(json.dumps({key: row["day_equal"] for key, row in results.items()}, indent=2))


if __name__ == "__main__":
    main()
