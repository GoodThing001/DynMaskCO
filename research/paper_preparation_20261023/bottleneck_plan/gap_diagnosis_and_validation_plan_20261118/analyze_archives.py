"""Summarize archived solver outputs without evaluating routes."""
from __future__ import annotations

import argparse
import csv
import gzip
import json
import math
import statistics as stats
from collections import defaultdict
from pathlib import Path

HERE = Path(__file__).resolve().parent
SOURCE = HERE.parent / "autonomous_timewindow_throughput_20261117"
TARGETS = {"XTW-n106", "XTW-n181", "XTW-n190"}
ARMS = ("ALNS", "REFERENCE", "PREFILTER")


def value(row):
    return row["score"]["net_benefit_U"]


def best_before(history, seconds):
    eligible = [value(row) for row in history if row["elapsed_s"] <= seconds]
    return max(eligible) if eligible else None


def costs(final):
    quality = final["quality_loss_value_U"]
    refrigeration = final["refrigeration_cost_U"]
    return {"quality_U": quality, "refrigeration_U": refrigeration,
            "distance_U": final["equivalent_loss_cost_U"] - quality - refrigeration}


def common_incumbents(left, right):
    count = 0
    for a, b in zip(left, right):
        if a["routes"] != b["routes"]:
            break
        count += 1
    return count


def load_terminal(stage, block, arm):
    path = SOURCE / stage / "recovered/outputs/cells" / (block + "_" + arm) / "terminal.json.gz"
    with gzip.open(path, "rt", encoding="utf-8") as stream:
        return json.load(stream), str(path.relative_to(SOURCE))


def self_test():
    history = [{"elapsed_s": 1, "iteration": -1, "score": {"net_benefit_U": 2}},
               {"elapsed_s": 3, "iteration": 8, "score": {"net_benefit_U": 5}},
               {"elapsed_s": 2, "iteration": -1, "score": {"net_benefit_U": 4}}]
    assert best_before(history, .5) is None
    assert best_before(history, 2) == 4
    assert best_before(history, 3) == 5
    result = costs({"quality_loss_value_U": 7, "refrigeration_cost_U": 2,
                    "equivalent_loss_cost_U": 20})
    assert result == {"quality_U": 7, "refrigeration_U": 2, "distance_U": 11}
    assert common_incumbents([{"routes": [[1]]}, {"routes": [[2]]}],
                             [{"routes": [[1]]}, {"routes": [[3]]}]) == 1
    print("PASS: time filtering, out-of-order records, unknown prefix, cost units, route prefix")


def run():
    cases, source_states, all_pairs = [], [], []
    for stage in ("B", "C"):
        with (SOURCE / stage / "paired_blocks.csv").open(encoding="utf-8-sig", newline="") as stream:
            pairs = list(csv.DictReader(stream))
        for pair in pairs:
            all_pairs.append(dict(pair, phase=stage))
            p, path = load_terminal(stage, pair["block_id"], "PREFILTER")
            for call in p["economic_calls"]:
                source_states.append({"phase": stage, "geometry": pair["geometry"],
                                      "seed": int(pair["seed"]), "terminal": path,
                                      "call": call["call"], "source_origin": call["source_origin"],
                                      "source_net_benefit_U": call["source_net_benefit_U"],
                                      "route_lengths": list(map(len, call["source_routes"])),
                                      "cut_count": sum(len(r) - 1 for r in call["source_routes"]),
                                      "source_audit_late": call["source_audit_late"]})
            if pair["geometry"] not in TARGETS:
                continue
            terminals = {"PREFILTER": p}
            paths = {"PREFILTER": path}
            for arm in ("ALNS", "REFERENCE"):
                terminals[arm], paths[arm] = load_terminal(stage, pair["block_id"], arm)
            for arm, terminal in terminals.items():
                assert terminal["final"]["independently_audited"]
                assert math.isclose(terminal["final"]["net_benefit_U"], float(pair[arm]), abs_tol=1e-7)
            a, r = terminals["ALNS"], terminals["REFERENCE"]
            diff = float(pair["PREFILTER"]) - float(pair["ALNS"])
            cp, ca = costs(p["final"]), costs(a["final"])
            delta_costs = {key: cp[key] - ca[key] for key in cp}
            assert math.isclose(diff, -sum(delta_costs.values()), abs_tol=1e-7)
            exceed = [h["elapsed_s"] for h in a["history"] if value(h) > float(pair["PREFILTER"]) + 1e-8]
            calls = []
            for c in p["economic_calls"]:
                calls.append({"call": c["call"], "gain_U": c["gain_U"],
                              "source_U": c["source_net_benefit_U"],
                              "wall_s": c["actual_end_s"] - c["actual_start_s"],
                              "boundary_s": c["actual_boundary_s"],
                              "completed_iterations": c["continuation"]["completed_iterations"],
                              "cache_cleared": c["cache_cleared_after_call"],
                              "injected": c["feedback"]["injected"],
                              "native_groups": sum(rec.get("native", {}).get("native_groups", 0)
                                                   for rec in c["result"]["records"]),
                              "accepted_components": [h["component"] for h in c["result"]["history"]]})
            cases.append({"phase": stage, "geometry": pair["geometry"], "seed": int(pair["seed"]),
                          "P_minus_ALNS_U": diff,
                          "P_minus_R_U": float(pair["PREFILTER"]) - float(pair["REFERENCE"]),
                          "R_minus_ALNS_U": float(pair["REFERENCE"]) - float(pair["ALNS"]),
                          "P_minus_ALNS_cost_U": delta_costs,
                          "vehicles": {arm: t["final"]["used_vehicles"] for arm, t in terminals.items()},
                          "iterations": {arm: t["iterations"] for arm, t in terminals.items()},
                          "best_before_28_9_s_U": {arm: best_before(t["history"], 28.9)
                                                   for arm, t in terminals.items()},
                          "ALNS_first_exceeds_P_final_s": min(exceed) if exceed else None,
                          "common_recorded_native_incumbents": common_incumbents(a["history"], p["alns_native_history"]),
                          "P_calls": calls, "files": paths})
    grouped = defaultdict(list)
    for case in cases:
        grouped[case["geometry"]].append(case)
    geometry_summary = {g: {"blocks": len(rows), **{
        key: stats.mean(r[key] for r in rows)
        for key in ("P_minus_ALNS_U", "P_minus_R_U", "R_minus_ALNS_U")}}
        for g, rows in sorted(grouped.items())}
    assert len(cases) == 8 and len(source_states) == 98
    assert all(not s["source_audit_late"] for s in source_states)
    result = {"status": "ARCHIVE_ANALYSIS_COMPLETE", "new_route_evaluations": 0,
              "source_campaign": str(SOURCE), "geometry_summary": geometry_summary,
              "cases": cases, "source_state_count": len(source_states),
              "interpretation": "Observed costs and trajectories; no causal counterfactual is available."}
    (HERE / "diagnosis.json").write_text(json.dumps(result, ensure_ascii=False, indent=2) + "\n", encoding="utf-8")
    (HERE / "split_source_manifest.json").write_text(json.dumps(source_states, ensure_ascii=False, indent=2) + "\n", encoding="utf-8")
    fields = ["phase", "geometry", "seed", "P_minus_ALNS_U", "P_minus_R_U", "R_minus_ALNS_U"]
    with (HERE / "paired_cases.csv").open("w", encoding="utf-8-sig", newline="") as stream:
        writer = csv.DictWriter(stream, fieldnames=fields)
        writer.writeheader()
        writer.writerows({key: case[key] for key in fields} for case in cases)
    print(json.dumps(geometry_summary, ensure_ascii=False, indent=2))
    print("24 audited target terminals; 98 source-state references; no new route evaluation.")


if __name__ == "__main__":
    parser = argparse.ArgumentParser()
    parser.add_argument("--self-test", action="store_true")
    args = parser.parse_args()
    self_test() if args.self_test else run()
