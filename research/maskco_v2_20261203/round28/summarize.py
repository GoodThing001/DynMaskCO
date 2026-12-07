"""Summarize the audited rule pilot and observed eligibility-pool diversity."""

import argparse
import json
from pathlib import Path
from statistics import fmean

from region_search import POLICIES
from audit_regions import read


def main():
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument("--input", type=Path, required=True)
    parser.add_argument("--audit", type=Path, required=True)
    parser.add_argument("--output", type=Path, required=True)
    args = parser.parse_args()
    audit = read(args.audit)
    if audit["status"] != "PASS" or audit["terminal_original_source_audits"] != 16 or args.output.exists():
        raise ValueError("Complete original-source audit and a new output file are required")
    records, setup = [], []
    for case in audit["cases"]:
        folder = args.input / "pilot16" / case["case"]
        plan = read(folder / "plan.json")
        setup.append(plan["setup_s"])
        policies = {}
        for policy in POLICIES:
            row = read(folder / f"{policy}.json")
            masks = [set(record["customers"]) for record in row["region_calls"]]
            overlap = [len(a & b) / len(a | b) for a, b in zip(masks, masks[1:])]
            policies[policy] = dict(U=row["U"], native_forwards=row["forwards"], native_forward_s=row["forward_s"],
                                    native_split_orders=row["split_orders"], selected_s=row["selected_s"],
                                    region_calls=len(masks), region_timing=row["region_timing"],
                                    total_region_s=sum(row["region_timing"].values()),
                                    unique_selected_groups=len({tuple(sorted(group)) for group in masks}),
                                    consecutive_group_jaccard=fmean(overlap) if overlap else None)
        records.append(dict(case=case["case"], country=case["case"].split("_")[1].upper(), policies=policies,
                            rule_minus_native_U={policy: policies[policy]["U"] - policies["native"]["U"]
                                                for policy in POLICIES[1:]}))
    summaries = {}
    for policy in POLICIES:
        values = [row["policies"][policy] for row in records]
        summaries[policy] = {metric: fmean(value[metric] for value in values) for metric in
                             ("U", "native_forwards", "native_forward_s", "native_split_orders", "region_calls",
                              "total_region_s", "unique_selected_groups")}
        summaries[policy]["region_timing"] = {metric: fmean(value["region_timing"][metric] for value in values)
                                                for metric in values[0]["region_timing"]}
        if policy != "native":
            deltas = [row["rule_minus_native_U"][policy] for row in records]
            summaries[policy].update(delta_native_mean_U=fmean(deltas), wins=sum(v > 1e-7 for v in deltas),
                                     ties=sum(abs(v) <= 1e-7 for v in deltas), losses=sum(v < -1e-7 for v in deltas),
                                     consecutive_group_jaccard=fmean(value["consecutive_group_jaccard"] for value in values),
                                     delta_native_by_country_U={country: fmean(row["rule_minus_native_U"][policy]
                                         for row in records if row["country"] == country) for country in ("BE", "NL")})
    result = dict(status="PASS", policies=summaries, cases=records,
                  actual_double_worker_wall_s=read(args.input / "pilot16__complete.json")["elapsed_s"],
                  total_outside_solve_setup_s=sum(setup), mean_outside_solve_setup_s=fmean(setup),
                  counterfactual_scope="four separate complete policies per common case/seed/core/initial; adaptive states may diverge",
                  new_region_neural_weights_used=False, original_heatmap_model_used_by_all_policies=True,
                  original_source_final_audits=16, original_source_accepted_history_audits=audit["accepted_history_original_source_audits"])
    args.output.write_text(json.dumps(result, indent=2, allow_nan=False) + "\n", encoding="utf-8")
    print(json.dumps(summaries, indent=2))


if __name__ == "__main__":
    main()
