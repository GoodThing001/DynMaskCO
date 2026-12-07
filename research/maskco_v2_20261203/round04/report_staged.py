"""Audit global-cutoff staged endpoints and compare their full-budget controls."""

import argparse
import json
from pathlib import Path
import sys

HERE = Path(__file__).resolve().parent
sys.path.insert(0, str(HERE.parent / "round03"))
from jit_alns import FreightDevTask


def read(path):
    return json.loads(path.read_text(encoding="utf-8"))


def main():
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument("--batch", type=Path, required=True)
    parser.add_argument("--output", type=Path, required=True)
    args = parser.parse_args()
    plan = read(args.batch / "plan.json")
    complete = read(args.batch / "complete.json")
    rows, handoff_equal = [], {}
    baseline = HERE.parent / "round03/jit_alns_online01"
    for case in plan["cases"]:
        task = FreightDevTask(case)
        control = read(baseline / f"{case}.json")
        expected_cpu = next(int(cpu) for cpu,cases in plan["cpu_assignments"].items() if case in cases)
        case_rows = []
        for policy in plan["arms"]:
            row = read(args.batch / case / f"{policy}.json")
            if (row["case"] != case or row["policy"] != policy or row["logical_cpus"] != [expected_cpu]
                    or row["seed"] != plan["seed"] or row["seconds"] != plan["seconds"]
                    or row["first_phase_s"] != plan["first_seconds"]
                    or row["initial_routes"] != control["initial_routes"] or row["seed"] != control["seed"]):
                raise ValueError("Staged endpoint differs from the paired plan or classical common start")
            initial = task.evaluate(row["initial_routes"], audit=True)["net_benefit_U"]
            if abs(initial - row["initial_U"]) > 1e-7:
                raise ValueError("Staged initial objective differs from independent recomputation")
            handoff = row["handoff"]
            if handoff["global_elapsed_s"] > plan["first_seconds"]:
                raise ValueError("ALNS handoff was selected after its phase cutoff")
            stages = [(event["routes"], event["score"]["net_benefit_U"], event["global_elapsed_s"], plan["first_seconds"])
                      for event in row["phase_one"]["history"]]
            stages += [(event["routes"], event["U"], event["global_elapsed_s"], plan["seconds"])
                       for event in row["phase_two"]["history"]]
            for routes, value, timestamp, cutoff in stages:
                actual = task.evaluate(routes, audit=True)["net_benefit_U"]
                if not 0 <= timestamp <= cutoff or abs(actual - value) > 1e-7:
                    raise ValueError("Staged history contains a late or incorrectly priced incumbent")
            for label in ("handoff", "final"):
                routes = handoff["routes"] if label == "handoff" else row["routes"]
                value = handoff["U"] if label == "handoff" else row["U"]
                if abs(task.evaluate(routes, audit=True)["net_benefit_U"] - value) > 1e-7:
                    raise ValueError("Staged handoff/final routes fail independent recomputation")
            if (row["selected_s"] > plan["seconds"] or row["U"] < handoff["U"] - 1e-7
                    or abs(row["phase_two_gain_U"] - (row["U"] - handoff["U"])) > 1e-7):
                raise ValueError("Staged phase-two accounting or final cutoff is inconsistent")
            row["ALNS_U"] = control["U"]
            row["audited_incumbents"] = len(stages)
            case_rows.append(row)
        handoff_equal[case] = (case_rows[0]["handoff"]["routes"] == case_rows[1]["handoff"]["routes"]
                               and abs(case_rows[0]["handoff"]["U"] - case_rows[1]["handoff"]["U"]) <= 1e-7)
        rows.extend(case_rows)
    if len(rows) != complete["endpoints"]:
        raise ValueError("Staged batch completion count differs from its artifacts")
    comparisons = {}
    for reference in ("ALNS60", "distance_random"):
        comparisons[reference] = {}
        for policy in plan["arms"]:
            paired = []
            for row in rows:
                if row["policy"] != policy:
                    continue
                value = row["ALNS_U"] if reference == "ALNS60" else next(
                    r["U"] for r in rows if r["case"] == row["case"] and r["policy"] == reference)
                paired.append(dict(case=row["case"], country=row["country"], delta_U=row["U"] - value,
                                   handoff_U=row["handoff"]["U"], phase_two_gain_U=row["phase_two_gain_U"]))
            countries = {c: sum(p["delta_U"] for p in paired if p["country"] == c) /
                         sum(p["country"] == c for p in paired) for c in ("BE", "NL")}
            comparisons[reference][policy] = dict(
                delta_U_equal_country=sum(countries.values())/len(countries), delta_U_by_country=countries,
                wins=sum(p["delta_U"] > 1e-7 for p in paired),
                ties=sum(abs(p["delta_U"]) <= 1e-7 for p in paired), paired=paired)
    metrics = {"role": "four already exposed development days, one seed, strong classical and matched refinement controls",
               "endpoints_independently_audited": len(rows),
               "incumbents_independently_audited": sum(r["audited_incumbents"] for r in rows),
               "phase_one_handoffs_identical": handoff_equal, "comparisons": comparisons,
               "max_selected_s": max(r["selected_s"] for r in rows),
               "max_search_finished_s": max(r["search_finished_s"] for r in rows),
               "confirmation_days_evaluated": 0}
    args.output.write_text(json.dumps(metrics, indent=2) + "\n", encoding="utf-8")
    print(json.dumps({ref: {policy: {k:v for k,v in data.items() if k != "paired"}
                            for policy,data in policies.items()} for ref,policies in comparisons.items()}, indent=2))


if __name__ == "__main__":
    main()
