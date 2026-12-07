"""Compare equal-size edit proposals selected from all directed route relocations."""

import argparse
import csv
import json
from pathlib import Path
from statistics import fmean
import sys
from time import perf_counter

HERE = Path(__file__).resolve().parent
ROUND01 = HERE.parent / "round01"
ROUND02 = HERE.parent / "round02"
DATA = HERE.parent / "data"
sys.path[:0] = [str(ROUND01), str(ROUND02), str(DATA)]
from replay import ARCHIVE, CASES, ProfitTask, Scope, identity, np, restricted_scope
from admission_dev import FreightDevTask, development_entries
from incremental_split import split
from neural_preference import PreferenceModel
from route_pool import pool
from vector_features import prepare_features

import psutil


METHODS = ("distance_random", "neural", "distance_neural")
TOLERANCE = 1e-7
SEED = 12206
POOL_SIZE = 16
NEAR = 8


def all_relocations(routes):
    """Relocate one existing block, preserving its directed internal order."""
    blocks = tuple(range(len(routes)))
    seen = set()
    orders = []
    for source in blocks:
        remainder = blocks[:source] + blocks[source + 1:]
        for target in range(len(blocks)):
            if target == source:
                continue
            order = remainder[:target] + (source,) + remainder[target:]
            if order not in seen:
                seen.add(order)
                orders.append(tuple(customer for index in order for customer in routes[index]))
    return orders


def exact(task, order):
    value, routes = split(task, order)
    if tuple(customer for route in routes for customer in route) != order:
        raise ValueError("Economic Split did not preserve candidate visit order")
    verified = task.evaluate(routes, audit=True)["net_benefit_U"]
    if abs(verified - value) > TOLERANCE:
        raise ValueError("Economic Split differs from audited whole-solution value")
    return {"split_U": value, "strict_U": verified, "routes": routes, "audit_error_U": abs(verified - value)}


def choose(task, initial, model, seed):
    started = perf_counter()
    base, control = pool(task, initial, np.random.default_rng(seed))
    old_pool_time = perf_counter() - started
    started = perf_counter()
    orders = all_relocations(initial)
    order_index = {order: i for i, order in enumerate(orders)}
    enumeration_time = perf_counter() - started
    count = min(POOL_SIZE, len(orders))
    if len(control) != count or len(set(control)) != count or any(order not in order_index for order in control):
        raise ValueError("Prior control pool is inconsistent with exhaustive relocation enumeration")
    valid = set(range(len(orders)))
    started = perf_counter()
    feature_rows = prepare_features(task, base).score_many(orders)
    X = np.asarray([(distance, economy, *features) for distance, economy, features in feature_rows])
    feature_time = perf_counter() - started
    started = perf_counter()
    scores = model.predict(X)
    prediction_time = perf_counter() - started
    rank = np.argsort(-scores, kind="stable")
    admitted = [order_index[o] for o in control]
    near = admitted[:NEAR]
    near_set = set(near)
    hybrid = near + [int(i) for i in rank if i not in near_set][:count - len(near)]
    selections = {"distance_random": admitted, "neural": rank[:count].tolist(), "distance_neural": hybrid}
    if any(len(set(indices)) != count or not set(indices) <= valid for indices in selections.values()):
        raise ValueError("Candidate selections must have the same unique exact-Split budget")
    return base, orders, X, scores, selections, {
        "control_pool_generation_s": old_pool_time,
        "full_pool_enumeration_s": enumeration_time, "full_raw_features_s": feature_time,
        "full_neural_prediction_s": prediction_time,
    }


def evaluate(task, initial, initial_value, model_file, group, seed, *, choose_candidates=choose):
    task.route.cache_clear()
    audited = task.evaluate(initial, audit=True)["net_benefit_U"]
    if abs(audited - initial_value) > TOLERANCE:
        raise ValueError("Common initial solution differs from its archived value")
    model = PreferenceModel.load(model_file)
    base, orders, X, scores, selections, timing = choose_candidates(task, initial, model, seed)
    started = perf_counter()
    ref = exact(task, base)
    if ref["strict_U"] < audited - TOLERANCE:
        raise ValueError("Unedited order Split is worse than the original partition")
    retained = {}
    for index in sorted(set().union(*map(set, selections.values()))):
        order = orders[index]
        scores_exact = exact(task, order)
        retained[index] = dict(
            scores_exact, order=order, distance_cost_U=float(X[index, 0]),
            utility=float(scores[index]), gain_U=scores_exact["strict_U"] - ref["strict_U"],
        )
    timing["strict_split_and_full_audit_s"] = perf_counter() - started
    rows = {}
    for method, indices in selections.items():
        best = max(indices, key=lambda i: retained[i]["strict_U"])
        raw_gain = retained[best]["gain_U"]
        rows[method] = {
            "selected_indices": indices, "best_gain_U": max(0.0, raw_gain),
            "best_edit_index": best if raw_gain > TOLERANCE else None,
        }
    case = task.ins["name"]
    print(case, group, "routes", len(initial), "pool", len(orders), "union", len(retained),
          {method: round(row["best_gain_U"], 3) for method, row in rows.items()}, flush=True)
    task.route.cache_clear()
    return {
        "case": case, "geometry": task.ins["geometry_sha256"], "group": group, "seed": seed,
        "model": model_file.relative_to(HERE.parent).as_posix(), "initial_routes": initial,
        "initial_U": audited, "base_order": base, "unedited_split": ref, "relocations": len(orders),
        "exact_calls": len(retained) + 1, "evaluated_candidates": retained, "methods": rows, "timing": timing,
        "maximum_audit_error_U": max(row["audit_error_U"] for row in (ref, *retained.values())),
    }


def read_json(path):
    return json.loads(path.read_text(encoding="utf-8"))


def old_results(*, evaluator=evaluate):
    checkpoint_folder = ROUND02 / "neural_pairwise01/archive"
    checkpoint_registry = read_json(checkpoint_folder / "metrics.json")
    geometries = {fit["geometry"]: fit["artifact"] for fit in checkpoint_registry["fits"]
                  if fit["method"] == "learned"}
    scope = Scope("maskco_v2_neighborhood_opportunity", frozenset(identity(case, 0, "train") for case in CASES))
    with restricted_scope(scope):
        for index, case in enumerate(CASES):
            archived = read_json(ARCHIVE / f"{index}_68311_native_0995.json")
            task = ProfitTask(case, fold=0, role="train")
            initial = tuple(map(tuple, archived["initial_routes"]))
            group = case.rstrip("0123456789").upper()
            registered_model = checkpoint_folder / geometries[task.ins["geometry_sha256"]]
            yield evaluator(task, initial, archived["initial_U"], registered_model, group, SEED + index)


def freight_results(*, evaluator=evaluate):
    manifest = development_entries()
    admission = read_json(DATA / "admission_dev01.json")
    checkpoint_folder = ROUND02 / "multigeometry01"
    registry = read_json(checkpoint_folder / "metrics.json")
    folds = {fold["held_out_day"]: fold for fold in registry["folds"]}
    if admission["status"] != "PASS" or set(manifest) != set(admission["cases"]):
        raise ValueError("Expected admitted VRPPDL development cases")
    for index, (case, manifest_entry) in enumerate(manifest.items(), start=len(CASES)):
        day = manifest_entry["source_delivery_day"]
        task = FreightDevTask(case)
        archived = admission["cases"][case]
        if task.identity() != archived["case_identity"]:
            raise ValueError(f"Manifest and initial solution do not match for {case}")
        fold = folds[day]
        geometry = task.ins["geometry_sha256"]
        if fold["held_out_geometry"] != geometry or geometry in fold["training_freight_geometries"]:
            raise ValueError(f"Mixed-source neural model trained on a held-out geometry for {case}")
        initial = tuple(map(tuple, archived["initial_routes"]))
        registered_model = checkpoint_folder / day / fold["fits"]["mixed_neural_full"]["artifact"]
        result = evaluator(task, initial, archived["initial_audit"]["net_benefit_U"], registered_model,
                           manifest_entry["country"], SEED + index)
        yield dict(result, source_delivery_day=day)


def summarize(cases):
    groups = {}
    for group in sorted({case["group"] for case in cases}):
        subset = [case for case in cases if case["group"] == group]
        report = {}
        for method in METHODS:
            gains = [case["methods"][method]["best_gain_U"] for case in subset]
            delta = [gain - case["methods"]["distance_random"]["best_gain_U"]
                     for gain, case in zip(gains, subset)]
            wins = sum(value > TOLERANCE for value in delta)
            losses = sum(value < -TOLERANCE for value in delta)
            report[method] = {
                "gain_U": fmean(gains), "versus_distance_random_U": fmean(delta),
                "wins": wins, "ties": len(subset) - wins - losses, "losses": losses,
            }
        groups[group] = report
    return groups


def main():
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument("--output", type=Path, default=HERE / "neighborhood_opportunity01")
    args = parser.parse_args()
    psutil.Process().cpu_affinity([5])
    args.output.mkdir(parents=True, exist_ok=False)
    started = perf_counter()
    cases = []
    with (args.output / "states.jsonl").open("w", encoding="utf-8") as handle:
        for source, results in (("R_RC", old_results()), ("VRPPDL", freight_results())):
            for result in results:
                result["source"] = source
                cases.append(result)
                handle.write(json.dumps(result, allow_nan=False) + "\n")
                handle.flush()
    summary = summarize(cases)
    metrics = {
        "evidence_role": "fixed common initial states on previously used development cases",
        "cases": len(cases), "pool_size_per_arm": POOL_SIZE,
        "identical_selections_deduplicated_before_exact_evaluation": True,
        "relocations": sum(case["relocations"] for case in cases),
        "exact_calls": sum(case["exact_calls"] for case in cases),
        "independent_audits": sum(case["exact_calls"] + 1 for case in cases),
        "maximum_audit_error_U": max(case["maximum_audit_error_U"] for case in cases),
        "by_group": summary,
        "equal_group_gain_U_by_source": {
            source: {method: fmean(summary[group][method]["gain_U"] for group in groups)
                     for method in METHODS}
            for source, groups in (("R_RC", ("R", "RC")), ("VRPPDL", ("BE", "NL")))
        },
        "timing_totals_s": {key: sum(case["timing"][key] for case in cases) for key in cases[0]["timing"]},
        "logical_cpus": psutil.Process().cpu_affinity(), "elapsed_s": perf_counter() - started,
    }
    (args.output / "metrics.json").write_text(json.dumps(metrics, indent=2, allow_nan=False) + "\n",
                                               encoding="utf-8")
    with (args.output / "paired.csv").open("w", newline="", encoding="utf-8") as handle:
        writer = csv.writer(handle)
        writer.writerow(("source", "group", "case", "relocations", "exact_calls", *METHODS))
        for result in cases:
            writer.writerow((*[result[key] for key in ("source", "group", "case", "relocations", "exact_calls")],
                             *[result["methods"][method]["best_gain_U"] for method in METHODS]))
    print(json.dumps(metrics, indent=2))


if __name__ == "__main__":
    main()
