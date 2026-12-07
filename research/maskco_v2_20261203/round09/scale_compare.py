"""Independently audit and summarize the matched 200/500-customer development run."""

import argparse
import csv
from pathlib import Path
from statistics import fmean

from scale_matched import ARMS, CPUS, MOTHERS, SECONDS, SEED, SIZES, case_name, read, tool_paths, write


TOLERANCE = 1e-7


def check(accepted, message):
    if not accepted:
        raise ValueError(message)


def audit_cell(panel, folder, expected):
    plan = read(folder / "plan.json")
    case, size, cpu, seconds = (expected[key] for key in ("case", "N", "cpu", "seconds"))
    check(all(plan[k] == v for k, v in expected.items()), f"Unexpected cell plan in {folder}")
    check(read(folder / "complete.json")["endpoints"] == 3, f"Incomplete cell {folder}")
    task, initial, initial_audit = panel.task(case, size)
    identity = task.identity()
    check(plan["task_identity"] == identity and tuple(map(tuple, plan["initial_routes"])) == initial,
          f"Case identity or immutable common initial changed for {case}, N={size}")
    check(plan["initial_audit"] == initial_audit and set(plan["arms_in_execution_order"]) == set(ARMS),
          f"Common audit or arm assignment changed for {case}, N={size}")
    rows = {}
    for arm in ARMS:
        row = read(folder / f"{arm}.json")
        check(
            row["case"] == case and row["N"] == size and row["matched_policy"] == arm
            and row["task_identity"] == identity and row["matched_cpu"] == [cpu]
            and row["seed"] == SEED and row["seconds"] == seconds and row["selected_s"] <= seconds
            and tuple(map(tuple, row["initial_routes"])) == initial
            and abs(row["initial_U"] - initial_audit["net_benefit_U"]) <= TOLERANCE,
            f"Arm, source, clock, CPU or common start mismatch for {folder}/{arm}",
        )
        routes = tuple(map(tuple, row["routes"]))
        check(sorted(customer for route in routes for customer in route) == list(range(1, size + 1)),
              f"Full size-aware customer coverage mismatch for {folder}/{arm}")
        final = task.evaluate(routes, audit=True)
        check(final["independently_audited"] and abs(final["net_benefit_U"] - row["U"]) <= TOLERANCE
              and row["independent_matched_audit"] == final, f"Strict final route audit failed for {folder}/{arm}")
        if arm == "alns":
            check(
                row["method"] == "ALNS_JIT_V2_SIZED" and row["task"] == identity and row["cpu_affinity"] == [cpu]
                and row["cooling"] == .995 and row["remove_count"] == 10 and not row["failure"]
                and row["selected_incumbent_in_budget"] and row["timing"]["budget_s"] == seconds
                and row["removal_trace"]["destroy_sets_with_customer_above_100"] > 0
                and row["removal_trace"]["maximum_removed_customer_id"] <= size
                and row["routes"] == row["history"][-1]["routes"]
                and len(row["removal_trace"]["first_destroy_ids"]) == row["remove_count"]
                and all(1 <= node <= size for node in row["removal_trace"]["first_destroy_ids"])
                and all(event["elapsed_s"] <= seconds for event in row["history"]),
                f"Sized ALNS method, removal scope or selected clock mismatch for {folder}",
            )
        else:
            check(
                row["policy"] == arm and row["logical_cpus"] == [cpu]
                and sum(state["evaluated_unique_actions"] for state in row["state_progress"]) == row["candidate_calls"]
                and row["candidate_calls"] + row["reference_calls"] == row["exact_calls"]
                and row["timely_exact_calls"] + row["late_exact_calls"] == row["exact_calls"]
                and all(event["elapsed_s"] <= seconds for event in row["history"])
                and row["hybrid_model_artifacts"] == (plan["hybrid_model_artifacts"] if arm == "hybrid" else []),
                f"State-search policy, model or exact-clock accounting mismatch for {folder}/{arm}",
            )
        rows[arm] = row
    task.route.cache_clear()
    check(plan["hybrid_model_artifacts"] == [
        f"round02/neural_pairwise01/local/fold{fold}_learned.npz" for fold in (0, 1)
    ], f"Expected original local customer-action models for {folder}")
    hybrid = rows["hybrid"]
    return {
        "case": case, "N": size, "cpu": cpu, "seed": SEED, "common_initial_U": initial_audit["net_benefit_U"],
        **{f"{arm}_U": row["U"] for arm, row in rows.items()},
        **{f"{arm}_selected_s": row["selected_s"] for arm, row in rows.items()},
        "hybrid_minus_alns_U": hybrid["U"] - rows["alns"]["U"],
        "hybrid_minus_distance_random_U": hybrid["U"] - rows["distance_random"]["U"],
        "hybrid_candidate_calls": hybrid["candidate_calls"],
        "distance_random_candidate_calls": rows["distance_random"]["candidate_calls"],
        "alns_jit_insertion_calls": rows["alns"]["jit_insertion_calls"],
        "hybrid_candidate_generation_s": hybrid["timing"]["candidate_generation_s"],
        "hybrid_feature_s": hybrid["timing"]["features_s"],
        "hybrid_prediction_s": hybrid["timing"]["prediction_s"],
        "hybrid_features_and_prediction_s": hybrid["timing"]["features_s"] + hybrid["timing"]["prediction_s"],
    }


def main():
    parser = argparse.ArgumentParser(description=__doc__)
    mode = parser.add_mutually_exclusive_group(required=True)
    mode.add_argument("--run", type=Path)
    mode.add_argument("--smoke-cell", type=Path)
    parser.add_argument("--output", type=Path, required=True)
    args = parser.parse_args()
    tool_paths()
    from jit_sized import ExposedP10
    panel = ExposedP10()
    if args.smoke_cell:
        plan = read(args.smoke_cell / "plan.json")
        result = audit_cell(panel, args.smoke_cell, {key: plan[key] for key in ("case", "N", "cpu", "seconds")})
        write(args.output, result)
        return
    plan = read(args.run / "plan.json")
    expected = {(case, size) for size in SIZES for case in MOTHERS}
    by_cell = {(block["case"], block["N"]): block for block in plan["blocks"]}
    check(
        set(by_cell) == expected and len(plan["blocks"]) == 6 and tuple(plan["arms"]) == ARMS
        and plan["seed"] == SEED and plan["seconds"] == SECONDS and plan["confirmation_days_used"] == 0
        and read(args.run / "complete.json")["endpoints"] == 18,
        "Expected the complete registered 18-endpoint size comparison",
    )
    paired = []
    for size in SIZES:
        for case in MOTHERS:
            block = by_cell[case, size]
            name = case_name(case, size)
            check(block["cpu"] in CPUS and (args.run / f"{name}.exit").read_text(encoding="utf-8").strip() == "0",
                  f"Unregistered or unsuccessful matched cell {name}")
            paired.append(audit_cell(panel, args.run / name, dict(block, seconds=SECONDS)))
    by_size = {}
    for size in SIZES:
        subset = [row for row in paired if row["N"] == size]
        measures = {}
        for metric in ("hybrid_minus_alns_U", "hybrid_minus_distance_random_U"):
            winner = sum(row[metric] > TOLERANCE for row in subset)
            loser = sum(row[metric] < -TOLERANCE for row in subset)
            measures[metric] = {"mean": fmean(row[metric] for row in subset), "wins": winner,
                                "ties": len(subset) - winner - loser, "losses": loser}
        by_size[size] = {"mothers": len(subset), "contrasts": measures,
                         "mean_hybrid_features_and_prediction_s":
                             fmean(row["hybrid_features_and_prediction_s"] for row in subset)}
    args.output.mkdir(parents=True, exist_ok=False)
    with (args.output / "paired.csv").open("w", encoding="utf-8", newline="") as handle:
        writer = csv.DictWriter(handle, fieldnames=list(paired[0]))
        writer.writeheader()
        writer.writerows(paired)
    write(args.output / "summary.json", {
        "scope": "exposed size development; one seed and three mother instances",
        "independently_reloaded_endpoints": 18, "paired_cells": 6, "by_size": by_size, "cells": paired,
    })


if __name__ == "__main__":
    main()
