"""Prepare parent-only mask features and audit every returned native repair."""

import argparse
import json
from pathlib import Path
from statistics import fmean
import sys
from time import perf_counter

import numpy as np

HERE = Path(__file__).resolve().parent
ROOT = HERE.parent
sys.path.insert(0, str(ROOT / "round24"))
from mask_probe import EPS, SECONDS, TEMPERATURE, local_task, read, write

SEED = 72350
PARENT_SEEDS = (72318, 72319, 72320)


def make_pools(task, routes, case_index, seed_index):
    rng = np.random.default_rng([SEED, case_index, seed_index])
    ids = np.arange(1, 101)
    nodes = np.asarray(task.ins["nodes"], dtype=float)
    distances = np.asarray(task.ins["distance"], dtype=float)
    mass, window = nodes[:, 3], nodes[:, 5] - nodes[:, 4]
    quality = np.ones(101)
    waits, slack = np.zeros(101), np.zeros(101)
    for route in routes:
        for node, stop in zip(route, task.route(route).stops):
            quality[node], waits[node], slack[node] = stop["quality"], stop["wait"], nodes[node, 5] - stop["start"]
    loss = task.model.price * mass * (1 - quality)
    late_quality = quality < (1 + task.model.minimum) / 2
    left, right = map(np.asarray, zip(*(arc for route in routes for arc in zip((0, *route), (*route, 0)))))
    arc_distances = distances[left, right]
    tie_break = rng.permutation(100)
    seen, pools = set(), []

    def add(family, members, anchor=None):
        selected = tuple(sorted(map(int, members)))
        if selected in seen:
            return
        seen.add(selected)
        indices = list(selected)
        membership = np.zeros(101, dtype=bool)
        membership[indices] = True
        geometric = distances[np.ix_(indices, indices)]
        nearest = geometric.copy()
        np.fill_diagonal(nearest, np.inf)
        pools.append({
            "pool_index": len(pools), "family": family, "customers": selected,
            "original_customer_ids": [task.source_node_ids[node] for node in selected],
            "anchor": anchor, "anchor_original_customer_id": None if anchor is None else task.source_node_ids[anchor],
            "pre_action_features": {
                "total_mass_kg": float(mass[indices].sum()), "quality_loss_U": float(loss[indices].sum()),
                "mean_parent_quality": float(quality[indices].mean()), "total_parent_wait_min": float(waits[indices].sum()),
                "mean_window_width_min": float(window[indices].mean()), "mean_service_slack_min": float(slack[indices].mean()),
                "affected_routes": sum(bool(membership[list(route)].any()) for route in routes),
                "complete_routes": sum(bool(membership[list(route)].all()) for route in routes),
                "mean_pairwise_distance": float(geometric[np.triu_indices(40, 1)].mean()),
                "mean_nearest_neighbor_distance": float(nearest.min(axis=1).mean()),
                "high_quality_loss_mass_kg": float(mass[membership & late_quality].sum()),
                "boundary_distance": float(arc_distances[membership[left] != membership[right]].sum()),
            },
        })

    for node in rng.permutation(ids):
        anchor = int(node)
        near = ids[np.lexsort((tie_break, distances[anchor, ids]))]
        add("spatial", [anchor, *near[near != anchor][:39]], anchor)
        if len(pools) == 24:
            break
    if len(pools) != 24:
        raise ValueError("Twenty-four different nearest-neighbor pools required")
    while len(pools) < 32:
        add("uniform", rng.choice(ids, size=40, replace=False))
    return pools


def prepare(output):
    task_type, exact = local_task()
    audit = read(ROOT / "round15/local_audit01.json")
    source = read(ROOT / "round15/bundle02/development_inputs.json")
    parents, inputs = {}, {}
    ids = {(row["case"], row["seed"]): row for row in audit["records"]}
    cases = sorted(source["cases"])
    if audit["status"] != "PASS" or len(cases) != 10 or source["confirmation_days_used"] != 0:
        raise ValueError("Expected ten admitted and independently audited development days")
    for case_index, case in enumerate(cases):
        task = task_type(case)
        case_data = source["cases"][case]
        if case_data["identity"] != task.identity() or case_data["source_node_ids"] != list(task.source_node_ids):
            raise ValueError("Registered instance and original customer membership differ")
        model, config = task.model, task.c
        inputs[case] = {
            "nodes": np.asarray(task.ins["nodes"]).tolist(), "distance": np.asarray(task.ins["distance"]).tolist(),
            "params": [config["routing"]["speed_km_per_min"], model.rate, model.minimum, model.price,
                       config["money"]["distance_U_per_km"], model.cold, config["routing"]["capacity_kg"]],
        }
        for seed_index, seed in enumerate(PARENT_SEEDS):
            parent_id = f"{case}_{seed}"
            source_path = ROOT / f"round15/batch_return01/matched90/{parent_id}/v1.json"
            row = read(source_path)
            routes = tuple(map(tuple, row["routes"]))
            score = task.evaluate(routes, audit=True)
            if row["case"] != case or row["seed"] != seed or row["method"] != "ORDER_SPLIT" or row["selected_s"] > 60 or (
                not score["independently_audited"] or abs(score["net_benefit_U"] - row["U"]) > EPS
                or abs(ids[case, seed]["v1_U"] - row["U"]) > EPS
            ):
                raise ValueError(f"Strict parent audit differs for {parent_id}")
            reference = exact(task, tuple(node for route in routes for node in route))
            streams = np.random.default_rng([SEED, case_index, seed_index, 19]).choice(2**32, 3, replace=False)
            execution = [(index // 3, index % 3) for index in np.random.default_rng(
                [SEED, case_index, seed_index, 81]).permutation(96).tolist()]
            parents[parent_id] = {
                "case": case, "day": case_data["day"], "country": case_data["country"], "seed": seed,
                "identity": task.identity(), "source_customer_ids": list(task.source_node_ids),
                "source_parent": source_path.relative_to(ROOT).as_posix(), "parent_routes": routes, "parent_score": score,
                "reference_U": reference["strict_U"], "parent_route_values": [task.route(route).net_benefit for route in routes],
                "masks": make_pools(task, routes, case_index, seed_index),
                "repair_seeds": streams.tolist(), "execution_order": execution,
            }
    write(output / "plan.json", {"scope": "development", "seed": SEED, "seconds": SECONDS,
                                 "temperature": TEMPERATURE, "parents": parents})
    write(output / "inputs.json", inputs)


def audit(output):
    started = perf_counter()
    task_type, _ = local_task()
    plan = read(output / "plan.json")
    task = None
    labels, trials, max_error = [], [], 0.0
    for parent_id, parent in plan["parents"].items():
        case = parent["case"]
        if task is None or task.ins["name"] != case:
            task = task_type(case)
        record = read(output / "native" / f"{parent_id}.json")
        raw = record["rows"]
        parent_score = task.evaluate(parent["parent_routes"], audit=True)
        if record["parent_id"] != parent_id or abs(parent_score["net_benefit_U"] - parent["parent_score"]["net_benefit_U"]) > EPS or (
            not parent_score["independently_audited"] or not 0 <= record["route_max_error_U"] <= EPS
            or abs(record["native_reference_U"] - parent["reference_U"]) > EPS
            or [[row["pool_index"], row["stream_index"]] for row in raw] != parent["execution_order"]
        ):
            raise ValueError(f"Parent, reference or allocated trials differ for {parent_id}")
        attached = [[] for _ in range(32)]
        case_fields = {key: parent[key] for key in ("case", "day", "country", "seed")}
        case_fields.update(parent_id=parent_id, parent_U=parent_score["net_benefit_U"], unedited_U=parent["reference_U"])
        for row in raw:
            repaired = task.evaluate(row["native_repair_routes"], audit=True)
            final = task.evaluate(row["routes"], audit=True)
            strict = final["net_benefit_U"]
            repair_u = repaired["net_benefit_U"]
            discrepancy = abs(row["split_U"] - strict)
            if discrepancy > EPS or not (final["independently_audited"] and repaired["independently_audited"]) or (
                strict + EPS < repair_u or repair_u + EPS < case_fields["parent_U"]
                or row["repair_seed"] != parent["repair_seeds"][row["stream_index"]]
                or [n for r in row["routes"] for n in r] != [n for r in row["native_repair_routes"] for n in r]
            ):
                raise ValueError(f"Independent repair or Split audit failed for {parent_id}/{row['pool_index']}")
            max_error = max(max_error, discrepancy)
            score_fields = ("net_benefit_U", "quality_loss_value_U", "distance_km", "refrigeration_cost_U")
            trial = {**case_fields, **row, "strict_U": strict, "native_repair_U": repair_u,
                     "repair_score": {key: repaired[key] for key in score_fields},
                     "final_score": {key: final[key] for key in score_fields},
                     "gain_U": strict - case_fields["parent_U"], "gain_over_unedited_U": strict - case_fields["unedited_U"]}
            trials.append(trial)
            attached[row["pool_index"]].append(trial)
        for pool, observed in zip(parent["masks"], attached):
            ordered = sorted(observed, key=lambda row: row["stream_index"])
            gains = [row["gain_over_unedited_U"] for row in ordered]
            labels.append({**case_fields, **pool, "repair_seeds": parent["repair_seeds"],
                           "gains_U": gains, "mean_gain_U": fmean(gains)})
        task.route.cache_clear()
    if len(labels) != 960 or len(trials) != 2880:
        raise ValueError("The registered supervised data are incomplete")
    for name, records in (("labels", labels), ("trials", trials)):
        with (output / f"{name}.jsonl").open("x", encoding="utf-8") as handle:
            for row in records:
                handle.write(json.dumps(row, allow_nan=False) + "\n")
    summary = {"status": "COMPLETE", "parents": len(plan["parents"]), "pools": len(labels), "trials": len(trials),
               "independent_parent_audits": len(plan["parents"]), "independent_repair_and_split_audits": 2 * len(trials),
               "maximum_split_audit_error_U": max_error, "windows_audit_s": perf_counter() - started,
               "repair_s": sum(row["repair_s"] for row in trials), "split_s": sum(row["split_s"] for row in trials),
               "repair_route_calls": sum(row["repair_route_calls"] for row in trials),
               "split_route_calls": sum(row["split_route_calls"] for row in trials), "by_family": {}}
    for family in ("spatial", "uniform"):
        rows = [row for row in labels if row["family"] == family]
        groups = [[row for row in rows if row["parent_id"] == parent_id] for parent_id in plan["parents"]]
        best = [max(row["mean_gain_U"] for row in group) for group in groups]
        summary["by_family"][family] = {
            "pools": len(rows), "positive_mean_gain_pools": sum(row["mean_gain_U"] > EPS for row in rows),
            "parents_with_positive_pool": sum(value > EPS for value in best), "mean_pool_gain_U": fmean(
                row["mean_gain_U"] for row in rows), "mean_best_gain_U": fmean(best), "max_pool_mean_gain_U": max(best),
        }
    write(output / "summary.json", summary)
    print(json.dumps(summary, indent=2))


if __name__ == "__main__":
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument("stage", choices=("prepare", "audit"))
    parser.add_argument("--output", type=Path, required=True)
    args = parser.parse_args()
    (prepare if args.stage == "prepare" else audit)(args.output)
