"""Audit the downloaded sixteen endpoints against the original local source tasks."""

import argparse
import json
from pathlib import Path
from statistics import fmean
import sys

HERE = Path(__file__).resolve().parent
sys.path.insert(0, str(HERE.parent / "data"))
from admission_dev import FreightDevTask
from audit_pilot import ARMS, CASES, audit_block, read
import psutil


def main():
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument("--input", type=Path, required=True)
    parser.add_argument("--output", type=Path, required=True)
    args = parser.parse_args()
    psutil.Process().cpu_affinity([5])
    if args.output.exists():
        parser.error("choose a new output file")
    remote = read(args.input / "independent_audit.json")
    if remote["status"] != "PASS" or remote["independently_audited_endpoints"] != 16:
        raise ValueError("Successful independent sixteen-endpoint Linux audit required")
    plan = read(args.input / "plan.json")
    if tuple(row["case"] for row in plan["blocks"]) != CASES:
        raise ValueError("Expected the four preselected pilot days")
    inputs = read(HERE / "bundle03/development_inputs.json")
    rows = []
    for block in plan["blocks"]:
        task = FreightDevTask(block["case"])
        source = inputs["cases"][block["case"]]
        if task.identity() != source["identity"] or task.source_node_ids != source["source_node_ids"] or (
            task.initial() != tuple(map(tuple, source["initial_routes"]))
        ):
            raise ValueError("Exported original membership, source identity or common start differs")
        rows.append(audit_block(args.input / "pilot16" / block["case"], FreightDevTask, inputs, 60.0, block["cpu"]))
    contrasts = {metric: fmean(row[metric] for row in rows) for metric in remote["contrasts_mean_U"]}
    if any(abs(value - remote["contrasts_mean_U"][metric]) > 1e-6 for metric, value in contrasts.items()):
        raise ValueError("Original-source local contrast differs from independent Linux result")
    output = dict(status="PASS", original_source_terminal_audits=16, original_source_handoff_audits=16,
                  shared_initial_and_source_checks=4, contrasts_mean_U=contrasts, cases=rows,
                  scope="four preselected exposed development days, one seed")
    args.output.write_text(json.dumps(output, indent=2, allow_nan=False) + "\n", encoding="utf-8")
    print(contrasts)


if __name__ == "__main__":
    main()
