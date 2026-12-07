"""Recompute strict endpoints and summarize matched state-frontier policies."""

import argparse
import json
from pathlib import Path

from state_search import DATA, FreightDevTask, read_json


def main():
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument("--batch", type=Path, required=True)
    parser.add_argument("--output", type=Path, required=True)
    args = parser.parse_args()
    plan = read_json(args.batch / "plan.json")
    completed = read_json(args.batch / "complete.json")
    admission = read_json(DATA / "admission_dev01.json")["cases"]
    rows = []
    for case in plan["cases"]:
        task = FreightDevTask(case)
        cpu = next(int(cpu) for cpu, cases in plan["cpu_assignments"].items() if case in cases)
        for policy in plan["policies"]:
            row = read_json(args.batch / case / f"{policy}.json")
            if (row["case"] != case or row["policy"] != policy or row["seed"] != plan["seed"]
                    or row["seconds"] != plan["seconds"] or row["logical_cpus"] != [cpu]):
                raise ValueError("State-frontier endpoint identity differs from the registered plan")
            if row["initial_routes"] != admission[case]["initial_routes"]:
                raise ValueError("State-frontier policy changed the registered common start")
            for field, reported in (("initial_routes", "initial_U"), ("routes", "U")):
                value = task.evaluate(row[field], audit=True)["net_benefit_U"]
                if abs(value - row[reported]) > 1e-7:
                    raise ValueError("State-frontier objective differs from independent recomputation")
            if (row["U"] < row["initial_U"] - 1e-7
                    or row["history"][-1]["U"] != row["U"]
                    or any(h["elapsed_s"] > row["seconds"] for h in row["history"])
                    or any(b["U"] <= a["U"] for a, b in zip(row["history"], row["history"][1:]))):
                raise ValueError("State-frontier history violates the improvement or budget rule")
            progress = row["state_progress"]
            if sum(p["evaluated_unique_actions"] for p in progress) != row["candidate_calls"]:
                raise ValueError("Per-state evaluation counts differ from the endpoint accounting")
            for state in progress:
                available = state["available_actions"]
                if available is not None and (
                    state["remaining_unevaluated_actions"] != available - state["evaluated_unique_actions"]
                    or not 0 <= state["timely_evaluated_unique_actions"] <= state["evaluated_unique_actions"] <=
                    state["proposed_unique_actions"] <= available
                ):
                    raise ValueError("State candidate frontier accounting is inconsistent")
            rows.append(row)
    if len(rows) != completed["endpoints"]:
        raise ValueError("State-frontier batch completion count differs")
    comparisons = {}
    for control in ("distance", "distance_random"):
        reference = {r["case"]: r for r in rows if r["policy"] == control}
        comparisons[control] = {}
        for policy in plan["policies"]:
            if policy == control:
                continue
            paired = [dict(case=r["case"], country=r["country"], delta_U=r["U"] - reference[r["case"]]["U"])
                      for r in rows if r["policy"] == policy]
            countries = {country: sum(p["delta_U"] for p in paired if p["country"] == country) /
                         sum(p["country"] == country for p in paired) for country in ("BE", "NL")}
            comparisons[control][policy] = {
                "delta_U_equal_country": sum(countries.values()) / len(countries),
                "delta_U_by_country": countries, "wins": sum(p["delta_U"] > 1e-7 for p in paired),
                "ties": sum(abs(p["delta_U"]) <= 1e-7 for p in paired), "paired": paired}
    metrics = {"role": "four already exposed development days, one seed, shared state-frontier mechanism",
               "endpoints_independently_audited": len(rows), "comparisons": comparisons,
               "max_selected_s": max(r["selected_s"] for r in rows),
               "max_search_finished_s": max(r["search_finished_s"] for r in rows),
               "by_policy": {p: {
                   "mean_exact_calls": sum(r["exact_calls"] for r in rows if r["policy"] == p)/len(plan["cases"]),
                   "first_improvement_s_by_case": {r["case"]: r["first_improvement_s"] for r in rows if r["policy"] == p},
                   "mean_features_and_prediction_s": sum(r["timing"]["features_s"] + r["timing"]["prediction_s"]
                                                          for r in rows if r["policy"] == p)/len(plan["cases"])
               } for p in plan["policies"]}, "confirmation_days_evaluated": 0}
    args.output.write_text(json.dumps(metrics, indent=2) + "\n", encoding="utf-8")
    print(json.dumps(comparisons, indent=2))


if __name__ == "__main__":
    main()
