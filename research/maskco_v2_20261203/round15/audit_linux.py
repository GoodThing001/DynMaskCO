"""Recompute all matched endpoints under fresh strict tasks without model loading."""

import argparse
import json
from pathlib import Path
from statistics import fmean
import sys


def read(path):
    return json.loads(path.read_text(encoding="utf-8"))


def main():
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument("--bundle", type=Path, required=True)
    parser.add_argument("--input", type=Path, required=True)
    parser.add_argument("--output", type=Path, required=True)
    args = parser.parse_args()
    if args.output.exists():
        parser.error("choose new audit output")
    sys.path[:0] = [str(args.bundle), "/home/hzeng/project/MASKCO-Main/_maskco_cross_dataset_20261119"]
    import compare as study
    sys.path.insert(0, str(study.REPEAT / study.EXT / "scripts/static_profit"))
    import profit_core as core
    core._v2_export_base = core.ProfitTask
    access, core, _, _ = study.setup("SLOT")
    from exported_task import install
    inputs = read(args.bundle / "development_inputs.json")
    factory = install(core, access, inputs)
    plan = read(args.input / "plan.json")
    if read(args.input / "complete.json")["endpoints"] != 90:
        raise ValueError("All ninety endpoints required")
    scope = access.Scope("independent-v1-v2-development-audit", frozenset((0, "development", case)
                        for case in inputs["cases"]), frozenset({"initialize", "search"}))
    pairs = []
    with access.restricted_scope(scope):
        for block in plan["blocks"]:
            key = f"{block['case']}_{block['seed']}"
            folder = args.input / key
            if (args.input / f"{key}.exit").read_text().strip() != "0" or read(folder / "complete.json")["endpoints"] != 3:
                raise ValueError("Unsuccessful matched block")
            cell = read(folder / "plan.json")
            if cell["cpu"] != [block["cpu"]] or cell["seed"] != block["seed"] or cell["seconds"] != 60 or cell["smoke"]:
                raise ValueError("Matched CPU, seed or budget differs")
            values = {}
            for arm in ("v1", "v2", "alns60"):
                row = read(folder / f"{arm}.json")
                task = factory(block["case"])
                expected = inputs["cases"][block["case"]]
                if row["case"] != block["case"] or row["seed"] != block["seed"] or row["matched_cpu"] != [block["cpu"]] or (
                    row["matched_seconds"] != 60 or row["selected_s"] > 60 or row["initial_routes"] != expected["initial_routes"]
                    or abs(row["initial_U"] - expected["initial_audit"]["net_benefit_U"]) > 1e-6
                ):
                    raise ValueError("Endpoint identity, deadline or common start differs")
                audit = task.evaluate(row["routes"], audit=True)
                if abs(audit["net_benefit_U"] - row["U"]) > 1e-6:
                    raise ValueError("Fresh strict endpoint differs")
                if arm == "v1" and (row["method"] != "ORDER_SPLIT" or row["forwards"] < 1 or row["split_orders"] < 1):
                    raise ValueError("Frozen neural path did not execute")
                if arm != "v1":
                    first = 60 if arm == "alns60" else 45
                    events = row["phase_one"]["history"]
                    if row["phase_one"]["failure"] or not events or any(
                        not 0 <= event["global_elapsed_s"] <= first for event in events
                    ) or row["handoff"]["routes"] != events[-1]["routes"]:
                        raise ValueError("First-stage accepted history or handoff differs")
                    if row["phase_two"] is not None and any(
                        not row["phase_two"]["started_global_s"] <= event["global_elapsed_s"] <= 60
                        for event in row["phase_two"]["history"]
                    ):
                        raise ValueError("Refinement accepted an out-of-budget state")
                values[arm] = row["U"]
            pairs.append(dict(block, country=inputs["cases"][block["case"]]["country"], **values,
                              v2_minus_v1_U=values["v2"] - values["v1"],
                              v2_minus_alns_U=values["v2"] - values["alns60"]))
    import numpy as np
    days = {case: dict(country=inputs["cases"][case]["country"], **{
        metric: fmean(row[metric] for row in pairs if row["case"] == case)
        for metric in ("v2_minus_v1_U", "v2_minus_alns_U")}) for case in inputs["cases"]}
    rng = np.random.default_rng(72337)
    contrasts = {}
    for metric in ("v2_minus_v1_U", "v2_minus_alns_U"):
        countries = {nation: [day[metric] for day in days.values() if day["country"] == nation] for nation in ("BE", "NL")}
        draws = [rng.choice(v, size=(10000, len(v)), replace=True).mean(axis=1) for v in countries.values()]
        contrasts[metric] = dict(equal_country_U=fmean(fmean(v) for v in countries.values()),
                                descriptive_day_stratified_95_U=np.percentile((draws[0] + draws[1]) / 2, [2.5, 97.5]).tolist(),
                                day_wins=sum(day[metric] > 1e-7 for day in days.values()),
                                day_ties=sum(abs(day[metric]) <= 1e-7 for day in days.values()))
    result = dict(status="PASS", independently_audited_endpoints=90, bootstrap_seed=72337, pairs=pairs,
                  days=days, contrasts=contrasts, scope="exposed ten-day development only")
    args.output.write_text(json.dumps(result, indent=2, allow_nan=False) + "\n", encoding="utf-8")
    print(contrasts)


if __name__ == "__main__":
    main()
