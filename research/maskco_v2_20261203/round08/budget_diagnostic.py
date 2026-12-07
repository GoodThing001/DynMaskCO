"""Measure observed refinement yield at common-prefix time horizons."""

import argparse
from pathlib import Path
from statistics import fmean

from common_prefix import PROJ, SOURCE, block_name, read, write


HORIZONS = (0, 1, 2, 5, 10, 15)


def equal_country(rows, metric):
    days = {}
    for row in rows:
        days.setdefault((row["country"], row["case"]), []).append(row[metric])
    nations = {}
    for (nation, _), values in days.items():
        nations.setdefault(nation, []).append(fmean(values))
    return fmean(fmean(values) for values in nations.values())


def main():
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument("--input", type=Path, required=True)
    parser.add_argument("--output", type=Path, required=True)
    args = parser.parse_args()
    if args.output.exists():
        parser.error("choose a new output file")
    plans = read(args.input / "plan.json")["blocks"]
    records = []
    for block in plans:
        name = block_name(block)
        branches = {policy: read(args.input / name / f"{policy}.json")
                    for policy in ("distance_random", "hybrid")}
        random = branches["distance_random"]
        neural = branches["hybrid"]
        if random["common_handoff"] != neural["common_handoff"] or (
            random["charged_prefix_s"] != neural["charged_prefix_s"]
        ):
            raise ValueError("Time-yield diagnostic requires identical frozen prefixes")
        parent = random["common_handoff"]["U"]
        prefix = random["charged_prefix_s"]
        reference = read(SOURCE / name / "alns.json")
        at45 = [event for event in reference["history"] if event["elapsed_s"] <= 45][-1]
        physical_alns_tail = reference["U"] - at45["score"]["net_benefit_U"]
        for horizon in HORIZONS:
            row = dict(block, country=random["country"], branch_horizon_s=horizon,
                       available_branch_s=60 - prefix,
                       parent_staleness_s=prefix - random["common_handoff"]["global_elapsed_s"],
                       standalone_alns_observed_tail_U=physical_alns_tail)
            for policy, branch in branches.items():
                cutoff = min(60.0, prefix + horizon)
                accepted = [event for event in branch["refinement"]["history"]
                            if event["global_elapsed_s"] <= cutoff]
                row[f"{policy}_gain_U"] = (accepted[-1]["U"] if accepted else parent) - parent
            row["neural_minus_random_U"] = row["hybrid_gain_U"] - row["distance_random_gain_U"]
            records.append(row)
    curves = []
    for horizon in HORIZONS:
        subset = [row for row in records if row["branch_horizon_s"] == horizon]
        curves.append(dict(branch_horizon_s=horizon, **{
            field: equal_country(subset, field) for field in
            ("hybrid_gain_U", "distance_random_gain_U", "neural_minus_random_U")
        }))
    ending = [row for row in records if row["branch_horizon_s"] == 15]
    staleness = []
    for lower, upper in ((0, 5), (5, 15), (15, 60)):
        subset = [row for row in ending if lower <= row["parent_staleness_s"] < upper]
        if subset:
            staleness.append(dict(staleness_interval_s=[lower, upper], blocks=len(subset),
                                  mean_hybrid_gain_U=fmean(row["hybrid_gain_U"] for row in subset),
                                  mean_random_gain_U=fmean(row["distance_random_gain_U"] for row in subset),
                                  mean_standalone_alns_tail_U=fmean(
                                      row["standalone_alns_observed_tail_U"] for row in subset)))
    report = dict(scope="exposed ten-day common-prefix development histories",
                  endpoints_reused=60, new_solver_calls=0, branch_budget_curve_equal_country=curves,
                  parent_staleness_diagnostic=staleness,
                  standalone_alns_tail_equal_country_U=equal_country(ending, "standalone_alns_observed_tail_U"),
                  records=records)
    write(args.output, report)
    print(curves)
    print(staleness)


if __name__ == "__main__":
    main()
