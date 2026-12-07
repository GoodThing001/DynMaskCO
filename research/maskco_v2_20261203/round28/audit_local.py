"""Recompute the complete native rule pilot on original local delivery inputs."""

import argparse
import json
from pathlib import Path
from statistics import fmean
import sys

HERE = Path(__file__).resolve().parent
sys.path.insert(0, str(HERE.parent / "data"))
from admission_dev import FreightDevTask
from region_search import POLICIES
from audit_regions import CASES, read
import psutil


def main():
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument("--input", type=Path, required=True)
    parser.add_argument("--output", type=Path, required=True)
    args = parser.parse_args()
    psutil.Process().cpu_affinity([5])
    if args.output.exists():
        parser.error("choose new audit output")
    remote = read(args.input / "independent_audit.json")
    plan = read(args.input / "plan.json")
    if remote["status"] != "PASS" or remote["endpoints"] != 16 or tuple(b["case"] for b in plan["blocks"]) != CASES:
        raise ValueError("Successful complete sixteen-endpoint Linux audit required")
    rows = []
    history_checks = 0
    max_error = 0.0
    for block in plan["blocks"]:
        case, cpu = block["case"], block["cpu"]
        task = FreightDevTask(case)
        folder = args.input / "pilot16" / case
        cell = read(folder / "plan.json")
        if cell["identity"] != task.identity() or tuple(map(tuple, cell["initial_routes"])) != task.initial():
            raise ValueError("Original source or ordered common initial differs")
        initial = task.evaluate(task.initial(), audit=True)
        values = {}
        for policy in POLICIES:
            row = read(folder / f"{policy}.json")
            final = task.evaluate(row["routes"], audit=True)
            error = abs(final["net_benefit_U"] - row["U"])
            max_error = max(max_error, error)
            if error > 1e-6 or row["cpu"] != [cpu] or row["selected_s"] > 60 or row["seconds"] != 60 or (
                row["seed"] != 72319 or row["case"] != case or row["initial_routes"] != cell["initial_routes"]
                or abs(row["initial_U"] - initial["net_benefit_U"]) > 1e-6
            ):
                raise ValueError("Original-source endpoint, budget or common initial differs")
            for event in row["accepted_history"]:
                checked = task.evaluate(event["routes"], audit=True)
                error = abs(checked["net_benefit_U"] - event["score"]["net_benefit_U"])
                max_error = max(max_error, error)
                if error > 1e-6 or event["elapsed_s"] > 60:
                    raise ValueError("Original-source accepted state differs")
                history_checks += 1
            values[policy] = dict(U=final["net_benefit_U"], selected_s=row["selected_s"],
                                  forwards=row["forwards"], split_orders=row["split_orders"],
                                  region_calls=len(row["region_calls"]), region_timing=row["region_timing"])
        rows.append(dict(case=case, cpu=cpu, policies=values))
    means = {policy: fmean(row["policies"][policy]["U"] for row in rows) for policy in POLICIES}
    contrasts = {policy: means[policy] - means["native"] for policy in POLICIES[1:]}
    if any(abs(contrasts[k] - remote["rule_minus_native_mean_U"][k]) > 1e-6 for k in contrasts):
        raise ValueError("Local original-source summary differs from independent Linux result")
    result = dict(status="PASS", terminal_original_source_audits=16, accepted_history_original_source_audits=history_checks,
                  maximum_remote_error_U=max_error, cases=rows, mean_U=means, rule_minus_native_mean_U=contrasts)
    args.output.write_text(json.dumps(result, indent=2, allow_nan=False) + "\n", encoding="utf-8")
    print(contrasts)


if __name__ == "__main__":
    main()
