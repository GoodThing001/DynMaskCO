"""Compare audited state-frontier pilots with the completed JIT ALNS control."""

import json
from pathlib import Path
import sys

HERE = Path(__file__).resolve().parent
ROUND03 = HERE.parent / "round03"
sys.path.insert(0, str(ROUND03))
from jit_batch import verify
from jit_alns import FreightDevTask


def main():
    folder = ROUND03 / "jit_alns_online01"
    summary = json.loads((folder / "summary.json").read_text())
    plan = json.loads((folder / "plan.json").read_text())
    admission = json.loads((HERE.parent / "data/admission_dev01.json").read_text())["cases"]
    if summary["status"] != "COMPLETE" or len(summary["endpoints"]) != len(plan["cases"]):
        raise ValueError("The JIT control batch is incomplete")
    controls = {}
    for case in plan["cases"]:
        row = json.loads((folder / f"{case}.json").read_text())
        verify(case, row, admission[case], plan["seconds_per_case"])
        controls[case] = row
    policies = ("distance", "distance_random", "neural", "hybrid")
    contrasts = {}
    for policy in policies:
        paired = []
        for case, control in controls.items():
            row = json.loads((ROUND03 / "state_online01" / case / f"{policy}.json").read_text())
            if (row["initial_routes"] != control["initial_routes"] or row["seed"] != control["seed"]
                    or row["seconds"] != plan["seconds_per_case"] or row["selected_s"] > row["seconds"]):
                raise ValueError("State-frontier and classical control have different paired inputs or budgets")
            actual = FreightDevTask(case).evaluate(row["routes"], audit=True)["net_benefit_U"]
            if abs(actual - row["U"]) > 1e-7:
                raise ValueError("State-frontier stored value differs from the canonical evaluator")
            paired.append({"case": case, "country": row["country"], "U": row["U"],
                           "ALNS_U": control["U"], "delta_U": row["U"] - control["U"]})
        countries = {country: sum(r["delta_U"] for r in paired if r["country"] == country) /
                             sum(r["country"] == country for r in paired) for country in ("BE", "NL")}
        contrasts[policy] = {"delta_U_equal_country": sum(countries.values())/len(countries),
                             "delta_U_by_country": countries,
                             "wins": sum(r["delta_U"] > 1e-7 for r in paired), "paired": paired}
    report = {"role": "four-day development comparison, independent batches and different fixed logical cores",
              "control": "ALNS_JIT_V2, cooling0.995, removal10, complete economic insertion options",
              "seed": plan["seed"], "seconds": plan["seconds_per_case"], "contrasts": contrasts,
              "confirmation_days_evaluated": 0}
    (HERE / "baseline_comparison01.json").write_text(json.dumps(report, indent=2) + "\n", encoding="utf-8")
    print(json.dumps({p: {k:v for k,v in data.items() if k != "paired"} for p,data in contrasts.items()}, indent=2))


if __name__ == "__main__":
    main()
