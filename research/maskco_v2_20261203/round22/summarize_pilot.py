"""Summarize audited terminal values, prefix values and charged refinement work."""

import argparse
import json
from pathlib import Path
from statistics import fmean

from audit_pilot import ARMS, read


def main():
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument("--input", type=Path, required=True)
    parser.add_argument("--local-audit", type=Path, required=True)
    parser.add_argument("--output", type=Path, required=True)
    args = parser.parse_args()
    if args.output.exists():
        parser.error("choose a new summary output")
    local = read(args.local_audit)
    remote = read(args.input / "independent_audit.json")
    if local["status"] != "PASS" or remote["status"] != "PASS" or local["original_source_terminal_audits"] != 16:
        raise ValueError("Both strict sixteen-endpoint audits are required")
    plan = read(args.input / "plan.json")
    cases, setups = [], []
    for block in plan["blocks"]:
        folder = args.input / "pilot16" / block["case"]
        setup = read(folder / "plan.json")
        setups.append(setup["setup_outside_clock_s"])
        values = {}
        for arm in ARMS:
            row = read(folder / f"{arm}.json")
            refinement = row["refinement"]
            timing = refinement["timing"] if refinement else {}
            values[arm] = dict(U=row["U"], native_prefix_U=row["handoff"]["U"],
                              refinement_gain_U=row["U"] - row["handoff"]["U"],
                              selected_s=row["selected_s"], native_return_s=row["native_returned_global_s"],
                              native_forwards=row["native"]["forwards"], native_forward_s=row["native"]["forward_s"],
                              native_split_orders=row["native"]["split_orders"],
                              refinement_entry_s=refinement["started_global_s"] if refinement else None,
                              refinement_exact_candidate_calls=refinement["calls"]["candidate_calls"] if refinement else 0,
                              refinement_reference_calls=refinement["calls"]["reference_calls"] if refinement else 0,
                              refinement_scoring_s=timing.get("features_s", 0) + timing.get("prediction_s", 0),
                              refinement_exact_and_audit_s=timing.get("exact_and_audit_s", 0))
        cases.append(dict(case=block["case"], cpu=block["cpu"], seed=block["seed"], values=values,
                          neural_refined_minus_native60_U=values[ARMS[1]]["U"] - values[ARMS[0]]["U"],
                          distance_refined_minus_native60_U=values[ARMS[3]]["U"] - values[ARMS[2]]["U"],
                          neural_prefix45_minus_native60_U=values[ARMS[1]]["native_prefix_U"] - values[ARMS[0]]["U"],
                          distance_prefix45_minus_native60_U=values[ARMS[3]]["native_prefix_U"] - values[ARMS[2]]["U"]))
    means = {arm: {metric: fmean(row["values"][arm][metric] for row in cases)
                   for metric in ("U", "native_prefix_U", "refinement_gain_U", "native_return_s", "native_forwards",
                                  "native_forward_s", "native_split_orders", "refinement_exact_candidate_calls",
                                  "refinement_reference_calls", "refinement_scoring_s", "refinement_exact_and_audit_s")}
             for arm in ARMS}
    contrasts = {}
    for metric in ("neural_refined_minus_native60_U", "distance_refined_minus_native60_U",
                   "neural_prefix45_minus_native60_U", "distance_prefix45_minus_native60_U"):
        contrasts[metric] = dict(mean_U=fmean(row[metric] for row in cases),
                                wins=sum(row[metric] > 1e-7 for row in cases),
                                ties=sum(abs(row[metric]) <= 1e-7 for row in cases),
                                losses=sum(row[metric] < -1e-7 for row in cases))
    result = dict(status="PASS", original_source_terminal_audits=16, original_source_handoff_audits=16,
                  actual_pilot_wall_s=read(args.input / "pilot16__complete.json")["elapsed_s"],
                  total_outside_clock_setup_s=sum(setups), mean_outside_clock_setup_s=fmean(setups),
                  arm_means=means, contrasts=contrasts, cases=cases,
                  scope="four preselected known development days, seed72319; no confirmation-day use")
    args.output.write_text(json.dumps(result, indent=2, allow_nan=False) + "\n", encoding="utf-8")
    print(json.dumps({key: result[key] for key in ("actual_pilot_wall_s", "total_outside_clock_setup_s", "arm_means", "contrasts")}, indent=2))


if __name__ == "__main__":
    main()
