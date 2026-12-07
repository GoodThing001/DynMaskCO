"""Collect strict economic Split labels on the ten admitted VRPPDL development days."""

import argparse
import json
from pathlib import Path
import sys
from time import perf_counter

from online import POOL_SIZE, pool
from archived_replay import TOLERANCE_U, audited_value
from directed_features import prepare_features
from replay import exact_split

import numpy as np
import psutil

HERE = Path(__file__).resolve().parent
DATA = HERE.parent / "data"
sys.path.insert(0, str(DATA))
from admission_dev import FreightDevTask, development_entries

STEPS = 4
SEED_BASE = 12205


def audited_split(task, order):
    value, routes = exact_split(task, order)
    if tuple(customer for route in routes for customer in route) != order:
        raise ValueError(f"Split returned a different customer order for {task.ins['name']}")
    actual, error = audited_value(task, routes, value)
    return actual, routes, error


def collect_case(case, entry, admission, seed):
    task = FreightDevTask(case)
    try:
        if task.identity() != admission["case_identity"]:
            raise ValueError(f"Case identity does not match the input admission for {case}")
        initial = task.initial()
        if initial != tuple(tuple(route) for route in admission["initial_routes"]):
            raise ValueError(f"Common initial routes differ from the input admission for {case}")
        value, initial_error = audited_value(task, initial, admission["initial_audit"]["net_benefit_U"])
        routes = initial
        rng = np.random.default_rng(seed)
        seen = set()
        contexts = []
        skipped_duplicate_slots = []

        for step in range(1, STEPS + 1):
            started = perf_counter()
            base, candidates = pool(task, routes, rng)
            if len(candidates) > POOL_SIZE:
                raise ValueError(f"Candidate pool exceeded the registered limit for {case}")
            key = (base, frozenset(candidates))
            if key in seen:
                skipped_duplicate_slots.append(step)
                continue
            seen.add(key)

            parent_routes, parent_value = routes, value
            reference, reference_routes, max_error = audited_split(task, base)
            if reference < parent_value - TOLERANCE_U:
                raise ValueError(f"Exact Split returns less than the parent partition for {case}")
            if reference > value + TOLERANCE_U:
                routes, value = reference_routes, reference
            score = prepare_features(task, base)
            actions = []
            for order in candidates:
                distance, economy, features = score(order)
                candidate, candidate_routes, error = audited_split(task, order)
                max_error = max(max_error, error)
                actions.append({"order": order, "distance": distance, "economy": economy,
                                "features": features, "gain_U": candidate - reference})
                if candidate > value + TOLERANCE_U:
                    routes, value = candidate_routes, candidate
            contexts.append({
                "case": case, "geometry": task.ins["geometry_sha256"], "state": f"{case}_seed{seed}",
                "bundle": step, "base_order": base, "base_split_lift_U": reference - parent_value,
                "actions": actions, "maximum_audit_error_U": max_error,
                "country": entry["country"], "source_delivery_day": entry["source_delivery_day"],
                "case_identity": admission["case_identity"],
                "seed": seed, "parent_routes": parent_routes, "parent_U": parent_value,
                "reference_U": reference, "next_incumbent_U": value,
                "exact_split_calls": len(actions) + 1, "elapsed_s": perf_counter() - started,
            })
        return {
            "contexts": contexts, "skip_duplicate_slots": skipped_duplicate_slots,
            "initial_U": admission["initial_audit"]["net_benefit_U"], "initial_audit_error_U": initial_error,
        }
    finally:
        task.route.cache_clear()


def main():
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument("--output", type=Path, required=True)
    args = parser.parse_args()
    psutil.Process().cpu_affinity([7])
    entries = development_entries()
    admission = json.loads((DATA / "admission_dev01.json").read_text(encoding="utf-8"))
    if admission["status"] != "PASS" or set(admission["cases"]) != set(entries) or (
        any(record["status"] != "PASS" for record in admission["cases"].values())
    ):
        raise ValueError("Complete admission is required for the registered development-only labels")

    args.output.mkdir(parents=True, exist_ok=False)
    started = perf_counter()
    reports = {}
    with (args.output / "actions.jsonl").open("w", encoding="utf-8") as combined:
        for index, (case, entry) in enumerate(entries.items()):
            collected = collect_case(case, entry, admission["cases"][case], SEED_BASE + index)
            contexts = collected.pop("contexts")
            collected["contexts"] = len(contexts)
            collected["labeled_moves"] = sum(len(context["actions"]) for context in contexts)
            collected["exact_split_calls"] = sum(context["exact_split_calls"] for context in contexts)
            collected["maximum_audit_error_U"] = max(context["maximum_audit_error_U"] for context in contexts)
            collected["country"] = entry["country"]
            reports[case] = collected
            (args.output / f"{case}.json").write_text(
                json.dumps({"summary": collected, "contexts": contexts}, allow_nan=False) + "\n", encoding="utf-8"
            )
            for context in contexts:
                combined.write(json.dumps(context, allow_nan=False) + "\n")
            combined.flush()
            print(f"{case}: {len(contexts)} distinct pools, {collected['labeled_moves']} labels", flush=True)

    moves = sum(record["labeled_moves"] for record in reports.values())
    calls = sum(record["exact_split_calls"] for record in reports.values())
    summary = {
        "status": "COMPLETE",
        "scope": "VRPPDL v2 registered index-2 development cases",
        "candidate_family": "whole-route relocation",
        "reference": "exact Split on the unedited 100-customer order",
        "contexts": sum(record["contexts"] for record in reports.values()),
        "labeled_moves": moves,
        "skipped_duplicate_slots": sum(len(record["skip_duplicate_slots"]) for record in reports.values()),
        "exact_split_calls": calls,
        "exact_split_call_limit": len(entries) * STEPS * (POOL_SIZE + 1),
        "independent_full_solution_audits": calls + len(reports),
        "maximum_audit_error_U": max(max(record["initial_audit_error_U"], record["maximum_audit_error_U"])
                                     for record in reports.values()),
        "logical_cpus": psutil.Process().cpu_affinity(),
        "elapsed_s": perf_counter() - started,
        "cases": reports,
    }
    (args.output / "metrics.json").write_text(json.dumps(summary, indent=2, allow_nan=False) + "\n", encoding="utf-8")
    print(f"{summary['status']}: {moves} labels, {calls} audited Split calls")


if __name__ == "__main__":
    main()
