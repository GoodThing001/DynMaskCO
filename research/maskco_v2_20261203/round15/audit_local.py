"""Audit downloaded Linux endpoints against the original local development sources."""

import argparse
import json
from pathlib import Path
from statistics import fmean
import sys

HERE = Path(__file__).resolve().parent
sys.path.insert(0, str(HERE.parent / "data"))
from admission_dev import FreightDevTask, development_entries
import psutil


def read(path):
    return json.loads(path.read_text(encoding="utf-8"))


def main():
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument("--input", type=Path, required=True)
    parser.add_argument("--output", type=Path, required=True)
    parser.add_argument("--cpu", type=int, default=5)
    args = parser.parse_args()
    psutil.Process().cpu_affinity([args.cpu])
    if args.output.exists():
        parser.error("choose a new output file")
    remote = read(args.input / "independent_audit.json")
    plan = read(args.input / "plan.json")
    if remote["status"] != "PASS" or remote["independently_audited_endpoints"] != 90 or len(plan["blocks"]) != 30:
        raise ValueError("Complete independently audited Linux matrix required")
    entries = development_entries()
    rows = []
    max_error = 0.0
    for block in plan["blocks"]:
        case, seed, cpu = (block[key] for key in ("case", "seed", "cpu"))
        task = FreightDevTask(case)
        initial = task.initial()
        initial_value = task.evaluate(initial, audit=True)["net_benefit_U"]
        folder = args.input / "matched90" / f"{case}_{seed}"
        cell = read(folder / "plan.json")
        if cell["cpu"] != [cpu] or cell["case"] != case or cell["seed"] != seed or cell["seconds"] != 60 or cell["smoke"]:
            raise ValueError("Downloaded block plan differs")
        value = dict(block, country=entries[case]["country"])
        for arm in ("v1", "v2", "alns60"):
            result = read(folder / f"{arm}.json")
            task.route.cache_clear()
            audit = task.evaluate(tuple(map(tuple, result["routes"])), audit=True)
            error = abs(audit["net_benefit_U"] - result["U"])
            max_error = max(max_error, error)
            if error > 1e-6 or result["matched_cpu"] != [cpu] or result["selected_s"] > 60 or (
                tuple(map(tuple, result["initial_routes"])) != initial or abs(result["initial_U"] - initial_value) > 1e-6
            ):
                raise ValueError("Local original-source evaluator rejects endpoint, common start or budget")
            value[f"{arm}_U"] = audit["net_benefit_U"]
            value[f"{arm}_selected_s"] = result["selected_s"]
            value[f"{arm}_quality_loss_value_U"] = audit["quality_loss_value_U"]
            value[f"{arm}_distance_km"] = audit["distance_km"]
            value[f"{arm}_refrigeration_cost_U"] = audit["refrigeration_cost_U"]
        value["v2_minus_v1_U"] = value["v2_U"] - value["v1_U"]
        value["v2_minus_alns_U"] = value["v2_U"] - value["alns60_U"]
        rows.append(value)
    days = {case: {metric: fmean(r[metric] for r in rows if r["case"] == case)
                   for metric in ("v2_minus_v1_U", "v2_minus_alns_U")} for case in entries}
    equal_country = {metric: fmean(fmean(days[case][metric] for case in entries if entries[case]["country"] == nation)
                                  for nation in ("BE", "NL")) for metric in ("v2_minus_v1_U", "v2_minus_alns_U")}
    for metric, actual in equal_country.items():
        if abs(actual - remote["contrasts"][metric]["equal_country_U"]) > 1e-6:
            raise ValueError("Fresh local paired summary differs from the Linux audit")
    result = dict(status="PASS", local_original_source_final_audits=90, paired_initial_checks=90,
                  maximum_remote_value_error_U=max_error, equal_country_contrasts_U=equal_country,
                  descriptive_intervals_from_linux=remote["contrasts"], by_day=days, records=rows)
    args.output.write_text(json.dumps(result, indent=2, allow_nan=False) + "\n", encoding="utf-8")
    print(json.dumps({key: value for key, value in result.items() if key not in ("records", "by_day")}, indent=2))


if __name__ == "__main__":
    main()
