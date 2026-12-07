"""Screen the Round 01 rankers on complete archived route-block Split pools."""

import argparse
import csv
import gzip
import json
import math
from pathlib import Path, PurePosixPath
from time import perf_counter
from zipfile import ZipFile

from replay import (
    METHODS, ROOT, TOP_K, ProfitTask, Scope, evaluate, exact_split,
    group_summary, identity, restricted_scope,
)
from directed_features import prepare_features

RESULTS = ROOT / "C-VRP_Cold-chainVehicleRoutingProblem/results/static_delivery"
ARCHIVE = RESULTS / "route_block_economic_split_20261109/attempt02/evidence.zip"
FOLDS = RESULTS / "publication_protocol_v1_preflight_20261021/geometry_folds.json"
TOLERANCE_U = 1e-7
POOL_SIZE = 16


def archived_events():
    with ZipFile(ARCHIVE) as archive:
        members = sorted(
            name for name in archive.namelist()
            if name.endswith("_D_block/terminal.json.gz")
        )
        for name in members:
            with archive.open(name) as member, gzip.open(member, "rt", encoding="utf-8") as handle:
                terminal = json.load(handle)
            task_identity = terminal["task"]
            if terminal["role"] != "train" or task_identity["fold"] != 0:
                raise ValueError(f"Unexpected archive scope in {name}")
            yield PurePosixPath(name).parent.name, task_identity, terminal["split"]["events"]


def complete_pool(event):
    if not event["pool_complete"] or event["pool_size"] != POOL_SIZE:
        return False
    records = event["candidate_records"]
    return len(records) == POOL_SIZE and all(row["status"] == "COMPLETE" for row in records)


def audited_value(task, routes, reported):
    actual = task.evaluate(routes, audit=True)["net_benefit_U"]
    error = abs(actual - reported)
    if not math.isfinite(reported) or error > TOLERANCE_U:
        raise ValueError(f"Archived Split objective mismatch for {task.ins['name']}: {error} U")
    return actual, error


def context_from_event(task, slot, event):
    base = tuple(event["original_sequence"])
    parent, max_error = audited_value(task, event["input_routes"], event["input_U"])
    base_value, base_routes = exact_split(task, base)
    base_value, error = audited_value(task, base_routes, base_value)
    max_error = max(max_error, error)
    if base_value < parent - TOLERANCE_U:
        raise ValueError("Unedited exact Split cannot be worse than the archived parent partition")

    pool = sorted(event["pool"], key=lambda row: row["distance_rank"])
    records = {row["id"]: row for row in event["candidate_records"]}
    if len(records) != POOL_SIZE or [row["id"] for row in pool] != event["distance_order"] or (
        set(records) != {row["id"] for row in pool}
    ):
        raise ValueError("Incomplete candidate identity in archived pool")
    actions = []
    evaluate_order = prepare_features(task, base)
    for proposal in pool:
        order = tuple(proposal["pi"])
        record = records[proposal["id"]]
        if tuple(customer for route in record["routes"] for customer in route) != order:
            raise ValueError("Archived candidate partition does not match its proposed customer order")
        score, error = audited_value(task, record["routes"], record["split_U"])
        max_error = max(max_error, error)
        distance, economy, features = evaluate_order(order)
        distance_record = -proposal["distance_score"] * task.c["money"]["distance_U_per_km"]
        if abs(distance - distance_record) > TOLERANCE_U:
            raise ValueError("Frozen block-distance score differs from replay feature")
        actions.append({"order": order, "distance": distance_record, "economy": economy,
                        "features": features, "gain_U": score - base_value})

    return {
        "case": task.ins["name"], "geometry": task.ins["geometry_sha256"], "state": slot,
        "bundle": event["ordinal"], "base_order": base, "base_split_lift_U": base_value - parent,
        "actions": actions, "maximum_audit_error_U": max_error,
    }


def collect():
    cases = tuple(json.loads(FOLDS.read_text(encoding="utf-8"))["folds"][0]["train"])
    scope = Scope("maskco_v2_round01_archived", frozenset(identity(case, 0, "train") for case in cases))
    pending = {case: [] for case in cases}
    attempts = 0
    for slot, task_identity, events in archived_events():
        pending[task_identity["case"]].append((slot, task_identity, events))
        attempts += len(events)

    contexts = []
    with restricted_scope(scope):
        for case, terminals in pending.items():
            task = ProfitTask(case, fold=0, role="train")
            actual_identity = task.identity()
            for slot, task_identity, events in terminals:
                if actual_identity != task_identity:
                    raise ValueError(f"Frozen archive task identity mismatch in {slot}")
                for event in events:
                    if complete_pool(event):
                        contexts.append(context_from_event(task, slot, event))
            print(f"Audited archived pools for {case}", flush=True)

    return attempts, contexts


def main():
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument("--output", type=Path, required=True)
    args = parser.parse_args()
    if args.output.exists():
        parser.error("choose a new output directory")

    started = perf_counter()
    attempts, contexts = collect()
    rows = evaluate(contexts)
    summary = group_summary(rows)
    geometry_names = {context["geometry"]: context["case"].rstrip("0123456789").upper()
                      for context in contexts}
    context_counts = {geometry: sum(c["geometry"] == geometry for c in contexts) for geometry in summary}
    case_counts = {geometry: len({c["case"] for c in contexts if c["geometry"] == geometry})
                   for geometry in summary}
    audits = sum(len(c["actions"]) for c in contexts)
    metrics = {
        "archive": ARCHIVE.relative_to(ROOT).as_posix(),
        "reference": "exact Split on the unedited 100-customer order",
        "candidate_family": "archived whole-route relocation",
        "attempts": attempts,
        "contexts": len(contexts),
        "labeled_moves": audits,
        "independent_solution_audits": audits + 2 * len(contexts),
        "maximum_audit_error_U": max(c["maximum_audit_error_U"] for c in contexts),
        "geometry_names": geometry_names,
        "contexts_by_geometry": context_counts,
        "cases_by_geometry": case_counts,
        "contexts_with_positive_archived_oracle": sum(
            max(a["gain_U"] for a in context["actions"]) > TOLERANCE_U for context in contexts
        ),
        "elapsed_s": perf_counter() - started,
        "regret_U_by_geometry": summary,
        "regret_U_equal_geometry": {
            method: {k: math.fsum(group[method][k] for group in summary.values()) / len(summary)
                     for k in TOP_K}
            for method in METHODS
        },
    }
    args.output.mkdir(parents=True, exist_ok=False)
    (args.output / "metrics.json").write_text(json.dumps(metrics, indent=2) + "\n", encoding="utf-8")
    with (args.output / "paired.csv").open("w", encoding="utf-8", newline="") as handle:
        writer = csv.DictWriter(handle, fieldnames=list(rows[0]))
        writer.writeheader()
        writer.writerows(rows)
    with (args.output / "actions.jsonl").open("w", encoding="utf-8") as handle:
        for context in contexts:
            handle.write(json.dumps(context, allow_nan=False) + "\n")
    print(json.dumps(metrics, indent=2))


if __name__ == "__main__":
    main()
