"""Summarize recovered attempt06 records without evaluating routes again."""
from __future__ import annotations

import argparse
import csv
import json
from collections import Counter, defaultdict
from math import fsum
from pathlib import Path


ARMS = ("B60", "G", "P", "Z", "ALNS60")
FIELDS = ("net_benefit_U", "quality_loss_value_U", "distance_cost_U",
          "refrigeration_cost_U", "used_vehicles", "distance_km")


def mean(values):
    values = list(values)
    return fsum(values) / len(values)


def score_fields(cell):
    score = cell["score"]
    return {
        "net_benefit_U": score["net_benefit_U"],
        "quality_loss_value_U": score["quality_loss_value_U"],
        "distance_cost_U": score["equivalent_loss_cost_U"]
                           - score["quality_loss_value_U"]
                           - score["refrigeration_cost_U"],
        "refrigeration_cost_U": score["refrigeration_cost_U"],
        "used_vehicles": score["used_vehicles"],
        "distance_km": score["distance_km"],
    }


def write_csv(path, rows, fields):
    with path.open("w", encoding="utf-8-sig", newline="") as stream:
        writer = csv.DictWriter(stream, fieldnames=fields)
        writer.writeheader()
        writer.writerows(rows)


def summarize(package, recovered, activity):
    matrix = list(csv.DictReader((package / "matrix_380_DISABLED.csv").open(
        encoding="utf-8-sig", newline="")))
    state = json.loads(activity.read_text(encoding="utf-8"))
    progress_path = recovered / "progress.json"
    progress = json.loads(progress_path.read_text(encoding="utf-8")) if progress_path.is_file() else {}
    cells = []
    status = Counter()
    for row in matrix:
        path = recovered / "cells" / (row["unit_id"] + ".json")
        if not path.is_file():
            status["MISSING"] += 1
            continue
        cell = json.loads(path.read_text(encoding="utf-8"))
        status[cell.get("status", "UNKNOWN")] += 1
        if cell.get("status") == "AUDITED_COMPLETE":
            cells.append(cell)
    complete = (len(matrix) == 380 and len(cells) == 380
                and state.get("status") == "COMPLETE"
                and progress.get("status") == "WORKER_COMPLETE")
    result = {"complete": complete, "matrix_status": dict(status),
              "execution_status": state.get("status"),
              "worker_status": progress.get("status"),
              "decision": progress.get("decision") if complete else None}
    close_path = package / "delivery_close_attempt06.json"
    if close_path.is_file():
        result["delivery_status"] = json.loads(close_path.read_text(encoding="utf-8")).get("status")
        result["delivery_close_file"] = close_path.name
    if not complete:
        return result

    by_key = {(cell["case"], cell["seed"], cell["arm"]): cell for cell in cells}
    cases = {row["case"]: row["geometry"] for row in matrix}
    case_rows = []
    geometry_rows = []
    for case, geometry in cases.items():
        means = {arm: {field: mean(score_fields(by_key[case, seed, arm])[field]
                                  for seed in (8100, 8101))
                       for field in FIELDS} for arm in ARMS}
        case_rows.append({"case": case, "geometry": geometry,
                          **{f"{arm}_{field}": means[arm][field]
                             for arm in ARMS for field in FIELDS},
                          **{f"G_minus_{arm}_{field}": means["G"][field] - means[arm][field]
                             for arm in ARMS if arm != "G" for field in FIELDS}})
    for geometry in ("R", "RC"):
        selected = [row for row in case_rows if row["geometry"] == geometry]
        for arm in ARMS:
            geometry_rows.append({"geometry": geometry, "arm": arm,
                                  **{field: mean(row[f"{arm}_{field}"] for row in selected)
                                     for field in FIELDS}})
    case_fields = list(case_rows[0])
    write_csv(package / "paired_by_case.csv", case_rows, case_fields)
    write_csv(package / "decomposition_by_geometry.csv", geometry_rows,
              ["geometry", "arm", *FIELDS])

    mechanism = {}
    for arm in ARMS:
        subset = [cell for cell in cells if cell["arm"] == arm]
        counts = Counter()
        mip = Counter()
        selection = Counter()
        base_time = []
        online_time = []
        for cell in subset:
            mip[cell.get("mip_status", "UNKNOWN")] += 1
            selection[cell.get("selection", "UNKNOWN")] += 1
            online_time.append(cell["online_elapsed_s"])
            if isinstance(cell.get("base"), dict):
                base_time.append(cell["base"].get("elapsed_s"))
            for column in cell.get("pricing", []):
                counts["returned_columns"] += 1
                counts["master_admitted_columns"] += int(bool(column.get("admitted")))
                counts["selected_new_columns"] += int(bool(column.get("admitted")
                                                          and column.get("selected_in_integer")))
            for lp in cell.get("lp", []):
                for key, value in lp.get("pricing_counts", {}).items():
                    if key != "admitted_columns" and isinstance(value, (int, float)):
                        counts[key] += value
        mechanism[arm] = {"cells": len(subset), "pricing_counts": dict(counts),
                          "mip_status": dict(mip), "selection": dict(selection),
                          "mean_online_elapsed_s": mean(online_time),
                          "mean_base_elapsed_s": mean([x for x in base_time if x is not None])
                          if any(x is not None for x in base_time) else None}
    result["mechanism"] = mechanism
    result["macro_G_minus"] = {
        arm: {field: mean(mean(row[f"G_minus_{arm}_{field}"]
                                 for row in case_rows if row["geometry"] == geometry)
                          for geometry in ("R", "RC"))
              for field in FIELDS} for arm in ARMS if arm != "G"}
    (package / "analysis_attempt06.json").write_text(
        json.dumps(result, ensure_ascii=False, indent=2) + "\n", encoding="utf-8")
    return result


def main():
    parser = argparse.ArgumentParser()
    parser.add_argument("--recovered", type=Path, required=True)
    parser.add_argument("--activity", type=Path, required=True)
    args = parser.parse_args()
    package = Path(__file__).resolve().parent
    result = summarize(package, args.recovered.resolve(), args.activity.resolve())
    print(json.dumps({k: result.get(k) for k in
                      ("complete", "matrix_status", "execution_status", "worker_status",
                       "decision", "macro_G_minus", "mechanism")}, ensure_ascii=False))


if __name__ == "__main__":
    main()
