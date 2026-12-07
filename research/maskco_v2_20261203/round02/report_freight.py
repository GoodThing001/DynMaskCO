"""Independently audit per-day online development endpoints and paired country means."""

import argparse
import json
from pathlib import Path
import sys

import online

HERE = Path(__file__).resolve().parent
sys.path.insert(0, str(HERE.parent / "data"))
from admission_dev import FreightDevTask, development_entries


def main():
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument("--batch", type=Path, required=True)
    parser.add_argument("--output", type=Path, required=True)
    parser.add_argument("--folds", type=Path, default=HERE / "multigeometry01/metrics.json")
    args = parser.parse_args()
    plan = json.loads((args.batch / "plan.json").read_text())
    complete = json.loads((args.batch / "complete.json").read_text())
    folds = json.loads(args.folds.read_text())["folds"]
    rows = []
    for case in plan["cases"]:
        task = FreightDevTask(case)
        entry = development_entries()[case]
        expected_cpu = next(int(cpu) for cpu, cases in plan["cpu_assignments"].items() if case in cases)
        fold = next(f for f in folds if f["held_out_day"] == entry["source_delivery_day"])
        if (task.ins["geometry_sha256"] != fold["held_out_geometry"]
                or task.ins["geometry_sha256"] in fold.get("training_freight_geometries", [])
                or entry["source_delivery_day"] in fold["training_freight_days"]):
            raise ValueError("Online model includes its held-out day's geometry")
        case_rows = []
        for arm in plan["arms"]:
            row = json.loads((args.batch / case / f"{arm}.json").read_text())
            if (row["case"] != case or row["arm"] != arm or row["seconds"] != plan["seconds"]
                    or row["seed"] != plan["seed"] or row["logical_cpu"] != [expected_cpu]):
                raise ValueError("Freight endpoint identity differs from the registered plan")
            initial = task.evaluate(row["initial_routes"], audit=True)["net_benefit_U"]
            final = task.evaluate(row["routes"], audit=True)["net_benefit_U"]
            if abs(initial - row["initial_U"]) > 1e-7 or abs(final - row["U"]) > 1e-7:
                raise ValueError("Freight endpoint objective differs from independent recomputation")
            history = row["history"]
            if (any(h["elapsed_s"] > row["seconds"] for h in history)
                    or any(b["U"] <= a["U"] for a, b in zip(history, history[1:]))
                    or history[-1]["U"] != row["U"] or final < initial - 1e-7):
                raise ValueError("Freight incumbent history violates the timing or improvement rule")
            case_rows.append(row)
        if any(row["initial_routes"] != case_rows[0]["initial_routes"] for row in case_rows):
            raise ValueError("Freight arms did not start from the same routes")
        rows.extend(case_rows)
    if len(rows) != complete["endpoints"]:
        raise ValueError("Freight batch completion count is inconsistent")
    references = {row["case"]: row for row in rows if row["arm"] == "distance"}
    paired = {}
    for arm in plan["arms"]:
        if arm == "distance":
            continue
        selected = [dict(case=row["case"], country=row["country"],
                         delta_U=row["U"] - references[row["case"]]["U"],
                         exact_calls=row["exact_calls"], ranking_s=row["timing"]["ranking_s"])
                    for row in rows if row["arm"] == arm]
        countries = {country: sum(r["delta_U"] for r in selected if r["country"] == country) /
                             sum(r["country"] == country for r in selected) for country in ("BE", "NL")}
        paired[arm] = {"delta_U_equal_country": sum(countries.values()) / len(countries),
                       "delta_U_by_country": countries,
                       "wins": sum(r["delta_U"] > 1e-7 for r in selected),
                       "ties": sum(abs(r["delta_U"]) <= 1e-7 for r in selected), "days": selected}
    metrics = {"role": "registered development days, one operator, one search seed",
               "endpoints_independently_audited": len(rows), "versus_distance": paired,
               "max_selected_s": max(row["selected_s"] for row in rows),
               "max_search_finished_s": max(row["search_finished_s"] for row in rows),
               "confirmation_days_evaluated": 0}
    if "all" in plan["arms"]:
        full = {row["case"]: row for row in rows if row["arm"] == "all"}
        metrics["versus_full_pool"] = {
            arm: {"delta_U_equal_country": sum(
                sum(row["U"] - full[row["case"]]["U"] for row in rows
                    if row["arm"] == arm and row["country"] == country) /
                sum(row["arm"] == arm and row["country"] == country for row in rows)
                for country in ("BE", "NL")) / 2,
                  "wins": sum(row["U"] > full[row["case"]]["U"] + 1e-7 for row in rows if row["arm"] == arm)}
            for arm in plan["arms"] if arm != "all"}
    args.output.write_text(json.dumps(metrics, indent=2) + "\n", encoding="utf-8")
    print(json.dumps({arm: {key: value for key, value in data.items() if key != "days"}
                      for arm, data in paired.items()}, indent=2))


if __name__ == "__main__":
    main()
