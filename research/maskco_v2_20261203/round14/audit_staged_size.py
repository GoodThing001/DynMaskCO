"""Independently recompute the 18 staged size endpoints and selected histories."""

import argparse
import json
from pathlib import Path
from statistics import fmean

from staged_size import (ARMS, COOLING, EPS, FIRST, MODELS, PROJ, REMOVE_COUNT, SECONDS, SEED,
                         SIZES, ExposedP10, key, np, read, schedule)


def strict_score(task, routes, claimed):
    actual = task.evaluate(routes, audit=True)
    error = abs(actual["net_benefit_U"] - claimed)
    if not actual["independently_audited"] or error > EPS:
        raise ValueError(f"Independent strict audit failed, |delta|={error:g} U")
    return error


def audit_block(panel, source, case, size, cpu):
    task, routes, initial = panel.task(case, size)
    initial_u = initial["net_benefit_U"]
    directory = source / key(case, size)
    block = read(directory / "plan.json")
    complete = read(directory / "complete.json")
    policy_order = np.random.default_rng(SEED + panel.registrations[case, size][1]).permutation(len(ARMS))
    if ((block["case"], block["N"], block["cpu"], block["seed"], block["seconds"], block["first_seconds"],
         block["identity"], tuple(map(tuple, block["initial_routes"])), block["initial_U"],
         block["cooling"], block["remove_count"], block["functional_smoke"]) != (
            case, size, cpu, SEED, SECONDS, FIRST, task.identity(), routes, initial_u, COOLING, REMOVE_COUNT, False)
        or block["arms"] != [ARMS[i][0] for i in policy_order]
        or complete["status"] != "PASS"
        or [row["arm"] for row in complete["endpoints"]] != block["arms"]
        or (source / f"{key(case, size)}.exit").read_text(encoding="utf8").strip() != "0"):
        raise ValueError(f"Registered plan or completed arm order differs for {case} N={size}")

    checks, max_error = 0, 0.0
    rows = {}
    for arm, policy in ARMS:
        row = read(directory / f"{arm}.json")
        cap = SECONDS if policy is None else FIRST
        expected_models = [path.relative_to(PROJ).as_posix() for path in MODELS] if policy == "hybrid" else []
        if (row["identity"], row["seed"], row["arm"], row["logical_cpus"], row["seconds"], row["first_seconds"],
                row["initial_U"], tuple(map(tuple, row["initial_routes"])), row["models"]) != (
            task.identity(), SEED, arm, [cpu], SECONDS, cap, initial_u, routes, expected_models
        ):
            raise ValueError(f"Arm departed from the registered case/budget/model identity: {arm}")
        phase_one = row["phase_one"]
        alns = phase_one["history"]
        refine = row["refinement"]
        if not alns or phase_one["failure"] or not phase_one["selected_incumbent_in_budget"]:
            raise ValueError(f"Invalid ALNS trajectory: {case} N={size}, {arm}")
        incumbent = row["handoff"]
        handoff = alns[-1]
        if (alns[0]["routes"] != row["initial_routes"] or alns[0]["score"]["net_benefit_U"] != initial_u
            or (incumbent["routes"], incumbent["U"], incumbent["global_elapsed_s"]) != (
                handoff["routes"], handoff["score"]["net_benefit_U"], handoff["global_elapsed_s"])):
            raise ValueError("The ALNS start or handoff does not match the retained trajectory")
        timeline = [(event["global_elapsed_s"], event["score"]["net_benefit_U"], event["routes"], cap)
                    for event in alns]
        selected = incumbent
        if policy is None:
            if refine is not None or row["sparse_prepare_s"] is not None:
                raise ValueError("Pure ALNS includes a refinement")
        else:
            if refine is None or not cap <= phase_one["global_elapsed_s"] <= refine["started_global_s"] or (
                refine["started_global_s"] + refine["elapsed_s"] > row["search_finished_s"] + EPS
            ):
                raise ValueError("Refinement is missing or its timing did not follow the handoff")
            additions = refine["history"]
            if any(event["global_elapsed_s"] < refine["started_global_s"] for event in additions):
                raise ValueError("A refinement candidate precedes its phase")
            timeline.extend((event["global_elapsed_s"], event["U"], event["routes"], SECONDS) for event in additions)
            if additions:
                selected = additions[-1]
        previous_time, previous_value = 0.0, float("-inf")
        for selected_time, utility, solution, bound in timeline:
            if not previous_time <= selected_time <= bound or utility <= previous_value:
                raise ValueError("Selected histories violate chronology or strict improvement")
            max_error = max(max_error, strict_score(task, solution, utility))
            checks += 1
            previous_time, previous_value = selected_time, utility
        if (row["U"], row["routes"], row["selected_s"]) != (
            selected["U"], selected["routes"], selected["global_elapsed_s"]
        ) or abs(row["phase_two_gain_U"] - (row["U"] - incumbent["U"])) > EPS:
            raise ValueError("Recorded endpoint differs from the last accepted incumbent")
        max_error = max(max_error, strict_score(task, row["routes"], row["U"]))
        checks += 1
        rows[arm] = {field: row[field] for field in ("U", "selected_s", "phase_two_gain_U", "handoff")}
        rows[arm]["exact_refinement_actions"] = 0 if refine is None else refine["calls"]["candidate_calls"]
    task.route.cache_clear()
    return dict(case=case, N=size, cpu=cpu, initial_U=initial_u, rows=rows,
                checked_incumbents_and_endpoints=checks, max_abs_error_U=max_error)


def audit(source):
    planned = read(source / "plan.json")
    completed = read(source / "complete.json")
    jobs = schedule()
    if (planned["seed"], planned["seconds"], planned["first_seconds"], planned["planned_endpoints"],
            planned["jobs"], completed["status"], completed["endpoints"]) != (
        SEED, SECONDS, FIRST, 18, [list(job) for job in jobs], "PASS", 18
    ):
        raise ValueError("Batch plan and final receipt differ from the registered protocol")
    panel = ExposedP10()
    blocks = [audit_block(panel, source, *job) for job in jobs]
    comparisons = (("neural_minus_alns", "sparse_hybrid", "alns60"),
                   ("distance_random_minus_alns", "sparse_distance_random", "alns60"),
                   ("neural_minus_distance_random", "sparse_hybrid", "sparse_distance_random"))
    summary = {}
    for size in SIZES:
        group = [block for block in blocks if block["N"] == size]
        summary[size] = {}
        for metric, left, right in comparisons:
            pairs = [(block["case"], block["rows"][left], block["rows"][right]) for block in group]
            deltas = [l["U"] - r["U"] for _, l, r in pairs]
            summary[size][metric] = {
                "mean_U": fmean(deltas), "wins": sum(x > EPS for x in deltas),
                "ties": sum(abs(x) <= EPS for x in deltas), "losses": sum(x < -EPS for x in deltas),
                "cases": [{"case": case, "delta_U": delta,
                           "handoff_delta_U": l["handoff"]["U"] - r["handoff"]["U"],
                           "refinement_delta_U": l["phase_two_gain_U"] - r["phase_two_gain_U"],
                           "same_handoff_routes": l["handoff"]["routes"] == r["handoff"]["routes"]}
                          for (case, l, r), delta in zip(pairs, deltas)],
            }
    return {"status": "PASS", "audited_endpoints": 18, "blocks": blocks, "by_N": summary,
            "checked_incumbents_and_endpoints": sum(block["checked_incumbents_and_endpoints"] for block in blocks),
            "max_abs_error_U": max(block["max_abs_error_U"] for block in blocks)}


def main():
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument("--input", type=Path, required=True)
    parser.add_argument("--output", type=Path, required=True)
    args = parser.parse_args()
    report = audit(args.input)
    with args.output.open("x", encoding="utf8") as stream:
        json.dump(report, stream, indent=2, allow_nan=False)
        stream.write("\n")
    print(report["status"], report["audited_endpoints"], report["checked_incumbents_and_endpoints"], flush=True)


if __name__ == "__main__":
    main()
