"""Reprice the 27 exposed order-bank archives into a geometry-grouped development corpus."""

import argparse
from collections import Counter, defaultdict
import json
import os
from pathlib import Path
import sys
from time import perf_counter

HERE = Path(__file__).resolve().parent
for directory in ("data", "round02", "round03", "round05"):
    sys.path.insert(0, str(HERE.parent / directory))
from exposed_external import CASE_COUNT, ROOT, ExposedExternalTask, exposed_cases, read
from neighborhood_opportunity import exact, np, psutil
from route_conditioned import parent_context
from vector_features import prepare_features

LABEL_TOLERANCE_U = 1e-6
EXPECTED_GROUPS = {"PDPCDPG-D100": 5, "XTW-p100": 10, "GH-p100": 5}
EXPECTED_CASES = {"PDPCDPG-D100": 5, "XTW-p100": 10, "GH-p100": 12}
REFERENCE_POOLS = 6
ORDERS_PER_POOL = 48


def write(path, contents):
    path.write_text(json.dumps(contents, indent=2, allow_nan=False) + "\n", encoding="utf-8")


def admit(task):
    singletons = [task.route((customer,)) for customer in range(1, 101)]
    bad = {customer: result.reason for customer, result in enumerate(singletons, start=1) if not result.feasible}
    if bad:
        raise ValueError(f"Previously scored case {task.ins['name']} has infeasible singleton customers: {bad}")
    initial = task.initial()
    return {"case_identity": task.identity(), "singleton_audits": len(singletons), "initial_routes": initial,
            "initial_score": task.evaluate(initial, audit=True)}


def stored_orders(row):
    if len(row["orders"]) != ORDERS_PER_POOL or len(row["U"]) != ORDERS_PER_POOL + 1:
        raise ValueError("Expected 48 persisted order rows and 49 historical objectives")
    orders = [tuple(order) for order in row["orders"]]
    if len(set(orders)) != len(orders) or any(sorted(order) != list(range(1, 101)) for order in orders):
        raise ValueError("Historical order is repeated or has invalid mandatory customer coverage")
    # Historical U[0] represented an original anchor that is not persisted with
    # orders. Candidate j was evaluated at historical U[j+1].
    return orders, np.asarray(row["U"][1:], dtype=np.float64)


def audit_pool(task, row, pool_index):
    orders, stored_U = stored_orders(row)
    base_order = orders[0]
    base = exact(task, base_order)
    features = prepare_features(task, base_order).score_many(orders)
    X12 = np.asarray([(distance, economy, *other) for distance, economy, other in features])
    strict_U, split_error = [], []
    for index, (order, stored) in enumerate(zip(orders, stored_U)):
        result = exact(task, order)
        value = result["strict_U"]
        if abs(value - stored) > LABEL_TOLERANCE_U:
            raise ValueError(f"Stored objective differs in {task.ins['name']}, pool {pool_index}, "
                             f"candidate {index}: {value} versus {stored} U")
        strict_U.append(value)
        split_error.append(result["audit_error_U"])
    strict_U = np.asarray(strict_U)
    if abs(strict_U[0] - base["strict_U"]) > LABEL_TOLERANCE_U:
        raise ValueError("First candidate and recomputed common reference differ")
    metadata = {
        "pool_index_zero_based": pool_index, "historical_mask_index": row["mask_index"],
        "base_order": base_order, "reference": base,
        "parent_routes": base["routes"], "historical_anchor_U_without_persisted_order": row["U"][0],
        "max_stored_objective_abs_error_U": float(np.max(np.abs(strict_U - stored_U))),
        "max_split_audit_abs_error_U": max(*split_error, base["audit_error_U"]),
    }
    arrays = {
        "orders": np.asarray(orders, dtype=np.int16), "X12": X12, "strict_U": strict_U,
        "stored_U": stored_U, "gain_U": strict_U - base["strict_U"],
        "parent_node_context": parent_context(task, base["routes"]),
    }
    return metadata, arrays


def collect(case, entry, output):
    started = perf_counter()
    task = ExposedExternalTask(case)
    try:
        cohort = read(entry["archive"])
        if cohort["case"] != case or len(cohort["rows"]) != REFERENCE_POOLS:
            raise ValueError("Unexpected historical order-bank cohort")
        admission = admit(task)
        output.mkdir(exist_ok=False)
        write(output / "admission.json", admission)
        pools, arrays = [], defaultdict(list)
        for index, row in enumerate(cohort["rows"]):
            metadata, values = audit_pool(task, row, index)
            pools.append(metadata)
            for key, value in values.items():
                arrays[key].append(value)
        np.savez_compressed(output / "labels.npz", **{key: np.stack(values) for key, values in arrays.items()})
        write(output / "contexts.json", {
            "case": case, "source": entry["dataset"], "mother_geometry": entry["geometry"],
            "projection_input": entry["path"].relative_to(ROOT).as_posix(),
            "source_original_reference": entry["source_original_reference"],
            "historical_case_archive": entry["archive"].relative_to(ROOT).as_posix(),
            "case_identity": admission["case_identity"], "pools": pools,
            "reference_role": "first already scored candidate, not the original archived search state",
        })
        return {"case": case, "source": entry["dataset"], "mother_geometry": entry["geometry"],
                "pools": len(pools), "orders": len(pools) * ORDERS_PER_POOL,
                "exact_split_calls": len(pools) * (ORDERS_PER_POOL + 1),
                "independent_full_solution_audits": 1 + len(pools) * (ORDERS_PER_POOL + 1),
                "singleton_checks": admission["singleton_audits"],
                "max_stored_objective_abs_error_U": max(row["max_stored_objective_abs_error_U"] for row in pools),
                "max_split_audit_abs_error_U": max(row["max_split_audit_abs_error_U"] for row in pools),
                "elapsed_s": perf_counter() - started}
    finally:
        task.route.cache_clear()


def main():
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument("--output", type=Path, required=True)
    args = parser.parse_args()
    process = psutil.Process()
    process.cpu_affinity([6])
    cases = exposed_cases()
    groups = Counter(source for source, _ in {(row["dataset"], row["geometry"]) for row in cases.values()})
    counts = Counter(row["dataset"] for row in cases.values())
    if len(cases) != CASE_COUNT or counts != EXPECTED_CASES or groups != EXPECTED_GROUPS:
        raise ValueError("Previously exposed registered source and geometry panel differs")
    args.output.mkdir(exist_ok=False)
    write(args.output / "plan.json", {
        "pid": os.getpid(), "scope": "already scored arbitrary full-order pools, for model pretraining",
        "logical_cpus": process.cpu_affinity(), "cases": list(cases),
        "cases_per_source": counts, "mother_geometries_per_source": groups,
        "expected_orders": CASE_COUNT * REFERENCE_POOLS * ORDERS_PER_POOL,
        "expected_exact_split_calls": CASE_COUNT * REFERENCE_POOLS * (ORDERS_PER_POOL + 1),
        "archive_labels": "candidate ordinal j matches original stored U[j+1]",
        "new_reference": "first persisted candidate in each pool",
    })
    started = perf_counter()
    results = {}
    for case, entry in cases.items():
        try:
            result = collect(case, entry, args.output / case)
        except ValueError as error:
            write(args.output / "failure.json", {"case": case, "reason": str(error), "cases_complete": list(results)})
            raise
        results[case] = result
        write(args.output / case / "summary.json", result)
        print(f"{case}: {result['orders']} archived objectives confirmed", flush=True)
    write(args.output / "summary.json", {
        "status": "COMPLETE", "logical_cpus": process.cpu_affinity(), "cases": results,
        "cases_per_source": counts, "mother_geometries_per_source": groups,
        "pools": sum(row["pools"] for row in results.values()),
        "orders": sum(row["orders"] for row in results.values()),
        "exact_split_calls": sum(row["exact_split_calls"] for row in results.values()),
        "independent_full_solution_audits": sum(row["independent_full_solution_audits"] for row in results.values()),
        "singleton_checks": sum(row["singleton_checks"] for row in results.values()),
        "max_stored_objective_abs_error_U": max(row["max_stored_objective_abs_error_U"] for row in results.values()),
        "max_split_audit_abs_error_U": max(row["max_split_audit_abs_error_U"] for row in results.values()),
        "elapsed_s": perf_counter() - started,
    })


if __name__ == "__main__":
    main()
