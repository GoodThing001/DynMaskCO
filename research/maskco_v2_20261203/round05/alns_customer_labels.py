"""Label the full cross-route customer neighborhood at four frozen ALNS endpoints."""

import argparse
import json
import os
from pathlib import Path
import sys
from time import perf_counter

HERE = Path(__file__).resolve().parent
ROUND03 = HERE.parent / "round03"
sys.path.insert(0, str(ROUND03))
from neighborhood_opportunity import FreightDevTask, exact, np, psutil
from incremental_action_features import prepare
from state_search import distance_delta, neighborhood, relocated
from route_conditioned import incident_vertices, parent_context


CONTROL = ROUND03 / "jit_alns_online01"
CPU = 6
CHECKPOINT_ROWS = 500
MAX_SPLITS = 40000
EPS = 1e-7


def read(path):
    return json.loads(path.read_text(encoding="utf-8"))


def write(path, data):
    path.write_text(json.dumps(data, indent=2, allow_nan=False) + "\n", encoding="utf-8")


def load_case(case):
    task = FreightDevTask(case)
    path = CONTROL / f"{case}.json"
    endpoint = read(path)
    if (task.identity() != endpoint["task"] or endpoint["case"] != case or endpoint["method"] != "ALNS_JIT_V2"
            or endpoint["seed"] != 72318 or endpoint["timing"]["budget_s"] != 60 or endpoint["selected_s"] > 60
            or not endpoint["selected_incumbent_in_budget"] or not endpoint["fresh_audit"]["final"]["independently_audited"]):
        raise ValueError("Only the four completed registered JIT ALNS endpoints are accepted")
    routes = tuple(tuple(route) for route in endpoint["routes"])
    parent_score = task.evaluate(routes, audit=True)
    if abs(parent_score["net_benefit_U"] - endpoint["U"]) > EPS:
        raise ValueError("Frozen parent objective differs from the independent audit")
    base, descriptors = neighborhood(routes)
    return task, path, routes, parent_score, base, np.asarray(descriptors, dtype=np.intp)


def save_rows(path, moves, matrix, scores, errors):
    np.savez_compressed(path, moves=moves, X12=matrix, gain_U=scores, audit_error_U=errors)


def collect(case, output, task, path, routes, parent_score, base, moves):
    output.mkdir(exist_ok=False)
    started = perf_counter()
    row_order = {customer: index for index, customer in enumerate(base)}
    X12 = prepare(task, base).score_moves(moves)
    distances = distance_delta(task, base, moves)
    np.testing.assert_allclose(X12[:, 0], distances * task.c["money"]["distance_U_per_km"], rtol=0, atol=1e-8)
    rank = np.argsort(distances, kind="stable")
    observed_context = parent_context(task, routes)
    moved_vertices = incident_vertices(base, moves)
    reference = exact(task, base)
    if reference["strict_U"] < parent_score["net_benefit_U"] - EPS:
        raise ValueError("Reference exact Split fell below the frozen parent partition")
    header = {
        "case": case, "day_role": "development", "identity": task.identity(),
        "source_control": path.relative_to(HERE.parent).as_posix(), "source_node_ids": task.source_node_ids,
        "cpu": CPU, "move_order": "state_search.neighborhood; (moved customer, after customer), 0 denotes depot start",
        "move_count": len(moves), "base_order": base, "parent_routes": routes, "parent_score": parent_score,
        "reference": reference, "node_context": "one six-component parent_context row per dense customer ID",
        "node_context_order": ["completion age", "quality margin", "service-start slack", "route load",
                               "later customer mass", "later waiting"],
    }
    write(output / "context.json", header)
    np.savez_compressed(output / "parent_observables.npz", node_context=observed_context,
                        move_incident_vertices=moved_vertices, distance_rank=rank)
    labels = np.empty(len(moves))
    errors = np.empty(len(moves))
    largest_U = -np.inf
    best = None
    for offset in range(0, len(moves), CHECKPOINT_ROWS):
        stop = min(offset + CHECKPOINT_ROWS, len(moves))
        for index in range(offset, stop):
            move = tuple(map(int, moves[index]))
            order = relocated(base, row_order, move)
            result = exact(task, order)
            value = result["strict_U"]
            labels[index] = value - reference["strict_U"]
            errors[index] = result["audit_error_U"]
            if value > largest_U:
                largest_U = value
                best = {"index_zero_based": index, "move": move,
                        "move_source_node_ids": [task.source_node_ids[customer] for customer in move], **result}
        save_rows(output / f"moves_{offset:06d}_{stop:06d}.npz", moves[offset:stop], X12[offset:stop],
                  labels[offset:stop], errors[offset:stop])
        with (output / "progress.jsonl").open("a", encoding="utf-8") as handle:
            handle.write(json.dumps({"rows_checked": stop, "rows_total": len(moves),
                                     "elapsed_s": perf_counter() - started}) + "\n")
        print(f"{case} {stop}/{len(moves)} exact and independently audited", flush=True)

    save_rows(output / "labels.npz", moves, X12, labels, errors)
    oracle = max(0.0, float(labels.max()))
    prefix = {}
    for k in (4, 16, 32):
        shortlisted = labels[rank[:k]]
        found = max(0.0, float(shortlisted.max()))
        prefix[k] = {"best_gain_U": found, "regret_U": oracle - found, "positive_labels": int((shortlisted > EPS).sum())}
    summary = {
        "status": "COMPLETE", "case": case, "source_control": header["source_control"], "move_count": len(moves),
        "positive_moves": int((labels > EPS).sum()), "zero_moves": int((np.abs(labels) <= EPS).sum()),
        "negative_moves": int((labels < -EPS).sum()), "exact_calls": len(moves) + 1,
        "independent_full_audits": len(moves) + 2, "max_audit_error_U": float(max(reference["audit_error_U"], errors.max())),
        "parent_U": parent_score["net_benefit_U"], "unedited_reference_U": reference["strict_U"],
        "unedited_gain_over_parent_U": reference["strict_U"] - parent_score["net_benefit_U"],
        "oracle_edit_gain_over_reference_U": oracle,
        "oracle_selected_gain_over_parent_U": reference["strict_U"] + oracle - parent_score["net_benefit_U"],
        "best_edited_candidate": best, "distance_prefix": prefix, "elapsed_s": perf_counter() - started,
    }
    write(output / "summary.json", summary)
    return summary


def main():
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument("--output", type=Path, required=True)
    args = parser.parse_args()
    process = psutil.Process()
    process.cpu_affinity([CPU])
    cases = read(CONTROL / "plan.json")["cases"]
    if len(cases) != 4 or read(CONTROL / "summary.json")["status"] != "COMPLETE":
        raise ValueError("Expected the complete four-day development control")
    prepared = {case: load_case(case) for case in cases}
    expected = sum(len(params[-1]) + 1 for params in prepared.values())
    if expected > MAX_SPLITS:
        raise ValueError("The registered exact-label allowance would be exceeded")
    args.output.mkdir(exist_ok=False)
    write(args.output / "plan.json", {
        "status": "RUNNING", "pid": os.getpid(), "logical_cpus": process.cpu_affinity(), "cases": cases,
        "expected_split_calls": expected, "max_split_calls": MAX_SPLITS, "checkpoint_rows": CHECKPOINT_ROWS,
        "source": CONTROL.relative_to(HERE.parent).as_posix(),
        "evidence_scope": "four already used VRPPDL development days, one frozen 60-second ALNS parent each",
    })
    started = perf_counter()
    summaries = {}
    for case in cases:
        params = prepared.pop(case)
        try:
            summaries[case] = collect(case, args.output / case, *params)
        finally:
            params[0].route.cache_clear()
    write(args.output / "summary.json", {
        "status": "COMPLETE", "logical_cpus": process.cpu_affinity(), "cases": summaries,
        "exact_calls": sum(row["exact_calls"] for row in summaries.values()),
        "independent_full_audits": sum(row["independent_full_audits"] for row in summaries.values()),
        "max_audit_error_U": max(row["max_audit_error_U"] for row in summaries.values()),
        "total_edited_moves": sum(row["move_count"] for row in summaries.values()),
        "total_positive_labels": sum(row["positive_moves"] for row in summaries.values()),
        "elapsed_s": perf_counter() - started,
    })


if __name__ == "__main__":
    main()
