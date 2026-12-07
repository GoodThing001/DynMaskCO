"""Independently audit saved online endpoints and aggregate paired development gains."""

import argparse
import json
from pathlib import Path

from online import CASES, GEOMETRIES, ProfitTask, Scope, identity, restricted_scope


def load_and_audit(folder):
    plan = json.loads((folder / "plan.json").read_text())
    complete = json.loads((folder / "complete.json").read_text())
    rows = []
    scope = Scope("maskco_v2_online_report", frozenset(identity(case, 0, "train") for case in CASES))
    with restricted_scope(scope):
        for case in CASES:
            task = ProfitTask(case, fold=0, role="train")
            expected_cpu = next(int(cpu) for cpu, cases in plan["cpu_assignments"].items() if case in cases)
            for arm in plan["arms"]:
                row = json.loads((folder / case / f"{arm}.json").read_text())
                if (row["case"] != case or row["arm"] != arm or row["seed"] != plan["seeds"][0]
                        or row["logical_cpu"] != [expected_cpu] or row["seconds"] != plan["seconds"]):
                    raise ValueError("Endpoint identity differs from the registered online plan")
                initial = task.evaluate(row["initial_routes"], audit=True)["net_benefit_U"]
                final = task.evaluate(row["routes"], audit=True)["net_benefit_U"]
                if abs(initial - row["initial_U"]) > 1e-7 or abs(final - row["U"]) > 1e-7:
                    raise ValueError("Saved online scores differ from independent recomputation")
                history = row["history"]
                if (any(event["elapsed_s"] > row["seconds"] for event in history)
                        or any(right["U"] <= left["U"] for left, right in zip(history, history[1:]))
                        or final < initial - 1e-7):
                    raise ValueError("Incumbent history violates the timing or improvement rule")
                rows.append(row)
    if len(rows) != complete["completed_endpoints"]:
        raise ValueError("Online batch completion count is inconsistent")
    return rows


def compare(rows, references):
    output = {}
    for arm in ("learned_proxy", "learned", "neural"):
        paired = []
        for row in rows:
            if row["arm"] != arm:
                continue
            reference = references[row["case"]]
            if row["initial_routes"] != reference["initial_routes"]:
                raise ValueError("Paired methods have different initial routes")
            paired.append({"case": row["case"], "geometry": row["geometry"],
                           "delta_U": row["U"] - reference["U"]})
        by_geometry = {g: sum(p["delta_U"] for p in paired if p["geometry"] == g) /
                           sum(p["geometry"] == g for p in paired) for g in GEOMETRIES}
        output[arm] = {"delta_U_equal_geometry": sum(by_geometry.values()) / len(by_geometry),
                       "delta_U_by_geometry": by_geometry,
                       "wins": sum(p["delta_U"] > 1e-7 for p in paired),
                       "ties": sum(abs(p["delta_U"]) <= 1e-7 for p in paired), "paired": paired}
    return output


def main():
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument("--batch", type=Path, required=True)
    parser.add_argument("--distance", type=Path, required=True)
    parser.add_argument("--output", type=Path, required=True)
    args = parser.parse_args()
    rows = load_and_audit(args.batch)
    fast = load_and_audit(args.distance)
    common = {row["case"]: row for row in rows if row["arm"] == "distance"}
    optimized = {row["case"]: row for row in fast}
    metrics = {"role": "six already exposed training cases; two geometry groups; one search seed",
               "separate_control_plan": json.loads((args.distance / "plan.json").read_text()),
               "independently_reaudited_endpoints": len(rows) + len(fast),
               "versus_common_feature_distance": compare(rows, common),
               "versus_optimized_distance_separate_batch": compare(rows, optimized),
               "execution": {arm: {
                   "mean_exact_calls": sum(r["exact_calls"] for r in rows if r["arm"] == arm)/len(CASES),
                   "mean_ranking_s": sum(r["timing"]["ranking_s"] for r in rows if r["arm"] == arm)/len(CASES),
                   "mean_cpu_s": sum(r["cpu_s"] for r in rows if r["arm"] == arm)/len(CASES),
                   "max_search_finished_s": max(r["search_finished_s"] for r in rows if r["arm"] == arm)
               } for arm in ("distance", "learned_proxy", "learned", "neural")}}
    args.output.write_text(json.dumps(metrics, indent=2) + "\n", encoding="utf-8")
    print(json.dumps(metrics, indent=2))


if __name__ == "__main__":
    main()
