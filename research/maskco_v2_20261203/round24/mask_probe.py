"""Prepare observable mask contexts, run the frozen CPU repair, and audit labels."""

import argparse
import json
import os
from pathlib import Path
from statistics import fmean
import sys
from time import perf_counter

import numpy as np


HERE = Path(__file__).resolve().parent
ROOT = HERE.parent
CASES = tuple(f"vrppdl_{day}_2_f_p100" for day in ("be_fr", "be_mo", "nl_fr", "nl_mo"))
FAMILIES = ("uniform", "spatial", "quality_loss", "route_cluster")
SOURCE_SEED = 72319
SEED = 72345
EPS = 1e-6
SECONDS = 0.10
TEMPERATURE = 1.5
PROJECT = Path("/home/hzeng/project/MASKCO-Main")


def read(path):
    return json.loads(path.read_text(encoding="utf-8"))


def write(path, value):
    path.write_text(json.dumps(value, ensure_ascii=False, allow_nan=False) + "\n", encoding="utf-8")


def local_task():
    sys.path.insert(0, str(ROOT / "round03"))
    from neighborhood_opportunity import FreightDevTask, exact
    return FreightDevTask, exact


def masks(task, routes, case_index):
    rng = np.random.default_rng([SEED, case_index])
    ids = np.arange(1, 101)
    mass = np.asarray(task.ins["nodes"], dtype=np.float64)[:, 3]
    windows = np.asarray(task.ins["nodes"], dtype=np.float64)[:, 5] - np.asarray(task.ins["nodes"])[:, 4]
    due = np.asarray(task.ins["nodes"], dtype=np.float64)[:, 5]
    distances = np.asarray(task.ins["distance"], dtype=np.float64)
    quality = np.ones(101)
    waits, slack = np.zeros(101), np.zeros(101)
    for route in routes:
        for node, stop in zip(route, task.route(route).stops):
            quality[node], waits[node], slack[node] = stop["quality"], stop["wait"], due[node] - stop["start"]
    loss = task.model.price * mass * (1 - quality)
    ties = np.empty(101, dtype=np.intp)
    ties[rng.permutation(ids)] = np.arange(100)
    route_ties = rng.permutation(len(routes))
    loss_order = ids[np.lexsort((ties[ids], -loss[ids]))]
    seen = set()
    rows = []

    def neighbors(anchor):
        nearest = ids[np.lexsort((ties[ids], distances[anchor, ids]))]
        return [anchor, *[int(node) for node in nearest if node != anchor]]

    def add(family, replicate, anchor, order):
        order = list(map(int, order))
        chosen = order[:40]
        substitution = None
        if frozenset(chosen) in seen:
            for replacement in order[40:]:
                candidate = chosen[:-1] + [replacement]
                if frozenset(candidate) not in seen:
                    substitution = [chosen[-1], replacement]
                    chosen = candidate
                    break
        chosen = sorted(chosen)
        membership = frozenset(chosen)
        if membership in seen or len(membership) != 40:
            raise ValueError("Expected forty distinct eligible customers and sixteen distinct masks")
        seen.add(membership)
        pairs = distances[np.ix_(chosen, chosen)]
        nearest = pairs.copy()
        np.fill_diagonal(nearest, np.inf)
        repair_seed = int(np.random.default_rng([SEED, case_index, replicate, 19]).integers(2**32))
        rows.append({
            "family": family, "replicate": replicate, "anchor": anchor, "replacement": substitution,
            "customers": chosen, "original_customer_ids": [task.source_node_ids[node] for node in chosen],
            "repair_seed": repair_seed,
            "pre_action_features": {
                "total_mass_kg": float(mass[chosen].sum()), "quality_loss_U": float(loss[chosen].sum()),
                "mean_parent_quality": float(quality[chosen].mean()), "total_parent_wait_min": float(waits[chosen].sum()),
                "mean_window_width_min": float(windows[chosen].mean()), "mean_service_slack_min": float(slack[chosen].mean()),
                "affected_routes": sum(bool(membership.intersection(route)) for route in routes),
                "complete_routes": sum(membership.issuperset(route) for route in routes),
                "mean_pairwise_distance": float(pairs[np.triu_indices(40, 1)].mean()),
                "mean_nearest_neighbor_distance": float(nearest.min(axis=1).mean()),
            },
        })

    for replicate in range(4):
        add("uniform", replicate, None, rng.permutation(ids))
    for replicate, node in enumerate(rng.choice(ids, 4, replace=False)):
        anchor = int(node)
        add("spatial", replicate, {"customer": anchor, "original_customer_id": task.source_node_ids[anchor]},
            neighbors(anchor))
    for replicate, node in enumerate(loss_order[:4]):
        anchor = int(node)
        patch = set(neighbors(anchor)[:60])
        order = [node for node in loss_order if node in patch] + [node for node in loss_order if node not in patch]
        add("quality_loss", replicate, {"customer": anchor, "original_customer_id": task.source_node_ids[anchor]}, order)
    for replicate, index in enumerate(rng.choice(len(routes), 4, replace=False)):
        anchor = int(index)
        near = sorted((float(distances[np.ix_(routes[anchor], route)].min()), route_ties[j], j)
                      for j, route in enumerate(routes) if j != anchor)
        ranks = [anchor, *[j for _, _, j in near]]
        add("route_cluster", replicate, {"route_index": anchor}, [node for j in ranks for node in routes[j]])
    return rows


def prepare(path):
    task_type, exact = local_task()
    native_audit = read(ROOT / "round15/local_audit01.json")
    if native_audit["status"] != "PASS":
        raise ValueError("Expected the audited frozen v1 parent panel")
    old = {r["case"]: r for r in native_audit["records"] if r["seed"] == SOURCE_SEED}
    parents = {}
    began = perf_counter()
    for index, case in enumerate(CASES):
        source = ROOT / f"round15/batch_return01/matched90/{case}_{SOURCE_SEED}/v1.json"
        row = read(source)
        task = task_type(case)
        routes = tuple(map(tuple, row["routes"]))
        score = task.evaluate(routes, audit=True)
        if row["method"] != "ORDER_SPLIT" or row["seed"] != SOURCE_SEED or row["selected_s"] > 60 or (
            not score["independently_audited"] or abs(score["net_benefit_U"] - row["U"]) > EPS
            or abs(row["U"] - old[case]["v1_U"]) > EPS
        ):
            raise ValueError("The registered terminal and its independent utility differ")
        reference = exact(task, tuple(node for route in routes for node in route))
        model, config = task.model, task.c
        params = [config["routing"]["speed_km_per_min"], model.rate, model.minimum, model.price,
                  config["money"]["distance_U_per_km"], model.cold, config["routing"]["capacity_kg"]]
        parents[case] = {
            "case": case, "identity": task.identity(), "source_parent": source.relative_to(ROOT).as_posix(),
            "source_customer_ids": list(task.source_node_ids), "seed": SOURCE_SEED,
            "parent_routes": routes, "parent_score": score, "reference_U": reference["strict_U"],
            "parent_route_values": [task.route(route).net_benefit for route in routes],
            "nodes": task.ins["nodes"].tolist() if isinstance(task.ins["nodes"], np.ndarray) else task.ins["nodes"],
            "distance": np.asarray(task.ins["distance"]).tolist(), "native_params": params,
            "masks": masks(task, routes, index),
            "execution_order": np.random.default_rng([SEED, index, 81]).permutation(16).tolist(),
        }
    write(path, {"source_seed": SOURCE_SEED, "selection_seed": SEED, "families": FAMILIES, "seconds": SECONDS,
                 "temperature": TEMPERATURE, "parent_feature_preparation_s": perf_counter() - began, "parents": parents})


def native(path, output, cpu):
    if os.sched_getaffinity(0) != {cpu}:
        raise ValueError("Native probe requires the admitted single logical CPU")
    plan = read(path)
    if tuple(plan["parents"]) != CASES or plan["seconds"] != SECONDS or plan["temperature"] != TEMPERATURE:
        raise ValueError("Unexpected input plan for the fixed native probe")
    sys.path[:0] = [str(HERE / "frozen_solver"), str(PROJECT / "_maskco_cross_dataset_20261119")]
    import block_split
    import pool_search as pool

    before = perf_counter()
    library, split_fn = pool.library(), block_split.library()
    setup_s = perf_counter() - before
    preflight, prepared = {}, {}
    start = perf_counter()
    for case, parent in plan["parents"].items():
        inputs = tuple(np.ascontiguousarray(parent[key], dtype=np.float64) for key in ("nodes", "distance", "native_params"))
        state = pool.pack(parent["parent_routes"])
        routes = pool.unpack(state)
        if routes != tuple(map(tuple, parent["parent_routes"])) or len(parent["masks"]) != 16:
            raise ValueError("Parent route packing or registered mask allocation differs")
        values = [library.route_score(*inputs, np.asarray(route, np.int32), len(route)) for route in routes]
        discrepancy = max(abs(value - reference) for value, reference in zip(values, parent["parent_route_values"]))
        reference, _, calls = block_split.split(split_fn, inputs, tuple(node for route in routes for node in route))
        if discrepancy > EPS or abs(reference - parent["reference_U"]) > EPS:
            raise ValueError("Native route pricing or unedited Split differs from the original evaluator")
        preflight[case] = {"route_prices_checked": len(values), "route_max_error_U": discrepancy,
                           "unedited_split_U": reference, "unedited_split_route_calls": calls}
        prepared[case] = inputs, state, np.ascontiguousarray(-inputs[1])
    preflight_s = perf_counter() - start
    rows = []
    for case, parent in plan["parents"].items():
        inputs, initial, distance_heat = prepared[case]
        for index in parent["execution_order"]:
            mask = parent["masks"][index]
            eligible = np.asarray(mask["customers"], dtype=np.int32)
            current = initial.copy()
            best = initial.copy()
            stat = np.zeros(3, dtype=np.int64)
            start = perf_counter()
            library.repair_batch(*inputs, distance_heat, eligible, len(eligible), current, best, mask["repair_seed"],
                                 SECONDS, TEMPERATURE, 0, 0, 0, stat)
            repair_s = perf_counter() - start
            repaired = pool.unpack(best)
            order = tuple(node for route in repaired for node in route)
            if sorted(order) != list(range(1, 101)) or not stat[0]:
                raise ValueError("Repair did not execute or returned an incomplete customer order")
            start = perf_counter()
            split_u, final, split_calls = block_split.split(split_fn, inputs, order)
            split_s = perf_counter() - start
            rows.append({
                "case": case, "mask_index": index, "repair_seed": mask["repair_seed"], "repair_s": repair_s,
                "repair_iterations": int(stat[0]), "repair_improvements": int(stat[1]), "repair_route_calls": int(stat[2]),
                "native_best_changed": bool(np.any(best != initial)), "native_repair_routes": repaired,
                "split_U": split_u, "routes": final, "split_route_calls": split_calls, "split_s": split_s,
            })
        print(case, "16 native masks", flush=True)
    write(output, {"linux_cpu": cpu, "native_compile_and_load_s": setup_s, "preflight_s": preflight_s,
                   "preflight": preflight, "rows": rows})


def audit(path, results, output):
    task_type, _ = local_task()
    plan, raw = read(path), read(results)
    tasks = {case: task_type(case) for case in CASES}
    if [(row["case"], row["mask_index"]) for row in raw["rows"]] != [
        (case, index) for case in CASES for index in plan["parents"][case]["execution_order"]
    ]:
        raise ValueError("Returned trials differ from the sixty-four planned masks")
    labels, maximum_error = [], 0.0
    for row in raw["rows"]:
        case = row["case"]
        parent = plan["parents"][case]
        task, mask = tasks[case], parent["masks"][row["mask_index"]]
        repaired = task.evaluate(row["native_repair_routes"], audit=True)
        final = task.evaluate(row["routes"], audit=True)
        value = final["net_benefit_U"]
        initial = parent["parent_score"]["net_benefit_U"]
        original_order = [node for route in row["native_repair_routes"] for node in route]
        if original_order != [node for route in row["routes"] for node in route] or row["repair_seed"] != mask["repair_seed"] or (
            not (final["independently_audited"] and repaired["independently_audited"])
            or value + EPS < repaired["net_benefit_U"] or repaired["net_benefit_U"] + EPS < initial
            or abs(row["split_U"] - value) > EPS
        ):
            raise ValueError("Returned native repair or exact Split failed the independent source audit")
        maximum_error = max(maximum_error, abs(row["split_U"] - value))
        labels.append({**mask, **row, "parent_U": initial, "unedited_U": parent["reference_U"],
                       "native_repair_U": repaired["net_benefit_U"], "strict_U": value, "gain_U": value - initial,
                       "gain_over_unedited_U": value - parent["reference_U"]})
    with (output / "labels.jsonl").open("w", encoding="utf-8") as handle:
        for row in labels:
            handle.write(json.dumps(row, allow_nan=False) + "\n")
    by_family = {}
    for family in FAMILIES:
        rows = [row for row in labels if row["family"] == family]
        by_family[family] = {
            "positive_labels": sum(row["gain_over_unedited_U"] > EPS for row in rows),
            "positive_parents": len({row["case"] for row in rows if row["gain_over_unedited_U"] > EPS}),
            "max_gain_U": max(row["gain_over_unedited_U"] for row in rows),
            "mean_gain_U": fmean(row["gain_over_unedited_U"] for row in rows),
            "best_gain_by_parent_U": {case: max(row["gain_over_unedited_U"] for row in rows if row["case"] == case)
                                      for case in CASES},
            "mean_repair_iterations": fmean(row["repair_iterations"] for row in rows),
        }
    summary = {
        "status": "COMPLETE", "parents": len(CASES), "trials": len(labels), "independent_repair_and_split_audits": 2*len(labels),
        "independent_parent_audits": len(CASES), "parent_U": {case: plan["parents"][case]["parent_score"]["net_benefit_U"] for case in CASES},
        "linux_cpu": raw["linux_cpu"], "native_compile_and_load_s": raw["native_compile_and_load_s"],
        "preflight_s": raw["preflight_s"], "preflight": raw["preflight"], "max_strict_split_error_U": maximum_error,
        "repair_s": sum(row["repair_s"] for row in labels), "split_s": sum(row["split_s"] for row in labels),
        "repair_iterations": sum(row["repair_iterations"] for row in labels),
        "repair_route_calls": sum(row["repair_route_calls"] for row in labels),
        "split_route_calls": sum(row["split_route_calls"] for row in labels),
        "mean_positive_gain_U": fmean(max(0.0, row["gain_over_unedited_U"]) for row in labels),
        "by_family": by_family,
    }
    write(output / "summary.json", summary)
    print(json.dumps(by_family, indent=2))


def main():
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument("stage", choices=("prepare", "native", "audit"))
    parser.add_argument("--plan", type=Path, required=True)
    parser.add_argument("--results", type=Path)
    parser.add_argument("--cpu", type=int)
    parser.add_argument("--output", type=Path)
    args = parser.parse_args()
    if args.stage == "prepare":
        prepare(args.plan)
    elif args.stage == "native":
        native(args.plan, args.results, args.cpu)
    else:
        audit(args.plan, args.results, args.output)


if __name__ == "__main__":
    main()
