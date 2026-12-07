"""Independently replay terminal routes and audit all common-prefix block pairs."""

import argparse
import json
from pathlib import Path
from statistics import fmean
import sys

HERE = Path(__file__).resolve().parent
PROJ = HERE.parent
sys.path.insert(0, str(PROJ / "data"))
from admission_dev import FreightDevTask

import numpy as np

EPS = 1e-7


def read(path):
    return json.loads(path.read_text(encoding="utf-8"))


def verify_block(directory, block):
    folder = directory / f"{block['case']}_{block['seed']}"
    task = FreightDevTask(block["case"])
    plan = read(folder / "plan.json")
    prefix = plan["shared"]
    donor = read(PROJ / prefix["source"])
    handoff = donor["handoff"]
    charge = donor["phase_one"]["global_elapsed_s"]
    if plan["identity"] != task.identity() or donor["phase_one"]["task"] != task.identity() or (
        prefix["handoff"] != handoff or prefix["charged_prefix_s"] != charge
        or donor["policy"] != "distance_random" or not prefix["replayed_frozen_prefix_computational_charge"]
        or handoff["global_elapsed_s"] > 45 or read(folder / "complete.json")["branches"] != 2
    ):
        raise ValueError("Frozen donor identity or charge differs")
    handoff_u = task.evaluate(handoff["routes"], audit=True)["net_benefit_U"]
    if abs(handoff_u - handoff["U"]) > EPS:
        raise ValueError("Frozen donor fails fresh audit")
    outcomes = []
    for policy in ("distance_random", "hybrid"):
        record = read(folder / f"{policy}.json")
        if (record["case"] != block["case"] or record["seed"] != block["seed"] or record["policy"] != policy
                or record["logical_cpus"] != [block["cpu"]] or record["charged_prefix_s"] != charge
                or record["remaining_branch_allowance_s"] != 60 - charge or record["charged_limit_s"] != 60
                or record["common_handoff"] != handoff or record["selected_s"] > 60):
            raise ValueError("Branch pairing or access changed")
        before_u, before_t = handoff_u, charge
        for event in record["refinement"]["history"]:
            audited_u = task.evaluate(event["routes"], audit=True)["net_benefit_U"]
            if not before_t <= event["global_elapsed_s"] <= 60 or audited_u <= before_u + EPS or (
                abs(audited_u - event["U"]) > EPS
            ):
                raise ValueError("Branch incumbent fails numeric or clock parity")
            before_u, before_t = audited_u, event["global_elapsed_s"]
        terminal = task.evaluate(record["routes"], audit=True)
        if abs(terminal["net_benefit_U"] - record["U"]) > EPS or abs(record["U"] - before_u) > EPS:
            raise ValueError("Branch selected endpoint fails fresh independent evaluation")
        outcomes.append(terminal["net_benefit_U"])
    return outcomes[1] - outcomes[0], plan["country"]


def main():
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument("--input", type=Path, required=True)
    parser.add_argument("--output", type=Path, required=True)
    args = parser.parse_args()
    if args.output.exists():
        parser.error("choose a new audit report")
    plan = read(args.input / "plan.json")
    summary = read(args.input / "summary.json")
    if read(args.input / "complete.json")["branches"] != 60 or len(plan["blocks"]) != 30:
        raise ValueError("Expected all registered branches")
    paired = [dict(block, delta_U=delta, country=country)
              for block in plan["blocks"] for delta, country in (verify_block(args.input, block),)]
    day_means = {country: [fmean(r["delta_U"] for r in paired if r["case"] == day)
                          for day in sorted({r["case"] for r in paired if r["country"] == country})]
                 for country in ("BE", "NL")}
    delta = fmean(fmean(days) for days in day_means.values())
    if abs(delta - summary["neural_minus_random_U_equal_country"]) > EPS:
        raise ValueError("Country-equal independently recomputed mean differs")
    rng = np.random.default_rng(72327)
    group_means = np.zeros(10000)
    for days in day_means.values():
        length = len(days)
        index = rng.integers(length, size=(10000, length))
        group_means += .5 * np.mean(np.asarray(days)[index], axis=1)
    interval = np.percentile(group_means, [2.5, 97.5]).tolist()
    if not np.allclose(interval, summary["descriptive_day_bootstrap_95_U"], rtol=0, atol=EPS):
        raise ValueError("Independently recomputed day-stratified percentile interval differs")
    report = {"status": "PASS", "verified_endpoints": len(paired) * 2, "exact_common_handoffs": len(paired),
              "recomputed_neural_minus_random_U_equal_country": delta,
              "recomputed_descriptive_interval_U": interval, "ordered_by_country": day_means, "paired": paired}
    args.output.write_text(json.dumps(report, indent=2, allow_nan=False) + "\n", encoding="utf-8")
    print({key: value for key, value in report.items() if key != "paired"})


if __name__ == "__main__":
    main()
