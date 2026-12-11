"""Refine an audited JIT ALNS incumbent with a shared absolute search deadline."""

import argparse
import json
from pathlib import Path
import sys
from time import perf_counter
from unittest.mock import patch

HERE = Path(__file__).resolve().parent
ROUND03 = HERE.parent / "round03"
sys.path.insert(0, str(ROUND03))
from state_search import (
    DATA, PILOT_DAYS, SEED, TOLERANCE, FreightDevTask, PreferenceModel,
    StateCandidates, development_entries, exact, np, psutil, read_json,
)
import jit_alns


ARMS = ("distance_random", "hybrid")


def alns_phase(task, initial, insertion, configured, deadline, started):
    search_clock = None
    clock_type = jit_alns.timed_search.SearchClock

    def clock_at_cutoff(task, seconds, **kwargs):
        nonlocal search_clock
        search_clock = clock_type(task, seconds, **kwargs)
        search_clock.deadline = deadline
        search_clock.seconds = max(0.0, deadline - search_clock.start)
        return search_clock

    def search(task, **kwargs):
        return configured(task, remove_count=jit_alns.REMOVE_COUNT, **kwargs)

    task.route.cache_clear()
    insertion.calls = insertion.route_requests = 0
    case = task.ins["name"]
    with (
        jit_alns.search_scope(case),
        patch.object(task, "initial", lambda: initial),
        patch.object(jit_alns.profit_search, "alns_search", search),
        patch.object(jit_alns.profit_search, "insertion_options", insertion),
        patch.object(jit_alns.timed_search, "SearchClock", clock_at_cutoff),
    ):
        remaining = deadline - perf_counter()
        if remaining <= 0:
            return {"status": "phase_allowance_elapsed", "history": [], "global_elapsed_s": perf_counter() - started}
        row = jit_alns.timed_search.classical_search(task, "alns", seconds=remaining,
                                                       iterations=1000000, seed=SEED)
    if row["failure"]:
        raise ValueError(f"JIT ALNS failed: {row['failure']}")
    for event in row["history"]:
        event["global_elapsed_s"] = (search_clock.start - started) + event["elapsed_s"]
    return dict(row, global_elapsed_s=perf_counter() - started,
                global_clock_offset_s=search_clock.start - started,
                jit_insertion_calls=insertion.calls, jit_route_requests=insertion.route_requests)


def refine(task, routes, value, model, policy, started, deadline):
    phase_start = perf_counter()
    task._incremental_edge_features = None
    task._vector_feature_inputs = None
    initial = task.evaluate(routes, audit=True)
    if abs(initial["net_benefit_U"] - value) > TOLERANCE:
        raise ValueError("Handoff route and strict objective differ")
    audit_s = perf_counter() - phase_start
    rng = np.random.default_rng(SEED)
    timing = dict.fromkeys(("candidate_generation_s", "features_s", "prediction_s", "ranking_s",
                            "batch_selection_s", "exact_and_audit_s"), 0.0)
    calls = dict.fromkeys(("reference_calls", "candidate_calls", "late_calls", "batches"), 0)
    history, states = [], []
    stop, state = "deadline", None

    def assess(order, origin):
        before = perf_counter()
        result = exact(task, order)
        completed = perf_counter()
        timing["exact_and_audit_s"] += completed - before
        calls["reference_calls" if origin == "unedited" else "candidate_calls"] += 1
        if completed > deadline:
            # The incumbent already contains all improvements independently audited in time.
            calls["late_calls"] += 1
            return None
        return {"U": result["strict_U"], "routes": result["routes"],
                "global_elapsed_s": completed - started, "origin": origin,
                "audit_error_U": result["audit_error_U"]}

    while perf_counter() < deadline:
        best = None
        if state is None:
            state_log = {"available": 0, "proposed": 0, "evaluated": 0, "timely": 0}
            states.append(state_log)
            order = tuple(customer for route in routes for customer in route)
            best = assess(order, "unedited")
            if best is None:
                break
            if best["U"] < value - TOLERANCE:
                raise ValueError("Unedited route orders lost a feasible partition")
            if perf_counter() < deadline:
                state = StateCandidates(task, routes, model, policy, timing, rng)
                state_log["available"] = len(state.moves)
        batch = []
        if state is not None and perf_counter() < deadline:
            before = perf_counter()
            batch = state.next_block()
            timing["batch_selection_s"] += perf_counter() - before
            calls["batches"] += int(bool(batch))
            state_log["proposed"] += len(batch)
            for order in batch:
                if perf_counter() >= deadline:
                    break
                candidate = assess(order, "relocate")
                state_log["evaluated"] += 1
                if candidate is not None:
                    state_log["timely"] += 1
                    if best is None or candidate["U"] > best["U"] + TOLERANCE:
                        best = candidate
        if best is not None and best["U"] > value + TOLERANCE:
            routes, value = best["routes"], best["U"]
            history.append(best)
            state = None
        elif not batch and perf_counter() < deadline:
            stop = "neighborhood_exhausted"
            break
    return {
        "handoff_audit_s": audit_s, "started_global_s": phase_start - started,
        "seconds_at_entry": max(0.0, deadline - phase_start), "elapsed_s": perf_counter() - phase_start,
        "history": history, "timing": timing, "calls": calls, "states": states, "stop_reason": stop,
    }


def run_case(case, output, *, cpu, seconds, first_seconds):
    if not np.isfinite((seconds, first_seconds)).all() or not 0 < first_seconds < seconds:
        raise ValueError("ALNS stage must be shorter than the positive total budget")
    process = psutil.Process()
    process.cpu_affinity([cpu])
    entry = development_entries()[case]
    day = entry["source_delivery_day"]
    if day not in PILOT_DAYS:
        raise ValueError("Expected one of the four registered staged development days")
    task = FreightDevTask(case)
    admission = read_json(DATA / "admission_dev01.json")["cases"][case]
    initial = tuple(map(tuple, admission["initial_routes"]))
    start_audit = task.evaluate(initial, audit=True)
    if (
        task.identity() != admission["case_identity"] or task.initial() != initial
        or abs(start_audit["net_benefit_U"] - admission["initial_audit"]["net_benefit_U"]) > TOLERANCE
    ):
        raise ValueError("Common start failed strict admission")
    checkpoint = ROUND03 / "customer_rankers01"
    fold = next(row for row in read_json(checkpoint / "metrics.json")["folds"] if row["held_out_day"] == day)
    if fold["held_out_geometry"] != task.ins["geometry_sha256"] or day in fold["training_freight_days"]:
        raise ValueError("Neural model did not leave the evaluation day and geometry out")
    path = checkpoint / day / fold["fits"]["raw_gap"]["artifact"]
    model = PreferenceModel.load(path)
    jit_alns.load_pinned_alns()
    insertion = jit_alns.JitOptions(task)
    insertion(task, ((2,),), 1)
    configured = jit_alns.configured_search(jit_alns.profit_search.alns_search, jit_alns.COOLING)
    arms = list(ARMS)
    np.random.default_rng(SEED + sorted(development_entries()).index(case)).shuffle(arms)
    output.mkdir(parents=True, exist_ok=False)
    write(output / "plan.json", {"case": case, "day": day, "seed": SEED, "seconds": seconds,
                                "first_seconds": first_seconds, "cpu": cpu, "arms": arms,
                                "initial_routes": initial, "initial_audit": start_audit})
    for arm in arms:
        rss_before = process.memory_info().rss
        started = perf_counter()
        phase_one = alns_phase(task, initial, insertion, configured, started + first_seconds, started)
        handoff = {"routes": initial, "U": start_audit["net_benefit_U"], "global_elapsed_s": 0.0}
        if phase_one["history"]:
            last = phase_one["history"][-1]
            handoff = {"routes": tuple(map(tuple, last["routes"])), "U": last["score"]["net_benefit_U"],
                       "global_elapsed_s": last["global_elapsed_s"]}
        if handoff["global_elapsed_s"] > first_seconds:
            raise ValueError("ALNS produced a late handoff selection")
        phase_two = refine(task, handoff["routes"], handoff["U"], model, arm, started, started + seconds)
        selected = phase_two["history"][-1] if phase_two["history"] else handoff
        finish = perf_counter() - started
        final = task.evaluate(selected["routes"], audit=True)
        if selected["global_elapsed_s"] > seconds or abs(final["net_benefit_U"] - selected["U"]) > TOLERANCE:
            raise ValueError("Selected endpoint missed the global cutoff or failed independent audit")
        improvements = [
            event["global_elapsed_s"] for event in phase_one["history"] if event["iteration"] != 0
        ] + [event["global_elapsed_s"] for event in phase_two["history"]]
        write(output / f"{arm}.json", {
            "case": case, "day": day, "country": entry["country"], "seed": SEED, "policy": arm,
            "first_phase_s": first_seconds, "seconds": seconds, "logical_cpus": process.cpu_affinity(),
            "initial_U": start_audit["net_benefit_U"], "initial_routes": initial,
            "handoff": handoff, "U": selected["U"], "routes": selected["routes"], "final": final,
            "phase_two_gain_U": selected["U"] - handoff["U"], "selected_s": selected["global_elapsed_s"],
            "first_improvement_s": improvements[0] if improvements else None, "search_finished_s": finish,
            "phase_one": phase_one, "phase_two": phase_two,
            "neural_artifact": str(path.relative_to(HERE.parent)) if arm == "hybrid" else None,
            "rss_before_arm_bytes": rss_before, "rss_after_arm_bytes": process.memory_info().rss,
        })
        print(case, arm, f"{selected['U']:.6f}", "handoff", f"{handoff['U']:.6f}",
              "stage-two actions", phase_two["calls"]["candidate_calls"], flush=True)


def write(path, contents):
    path.write_text(json.dumps(contents, indent=2, allow_nan=False) + "\n", encoding="utf-8")


def main():
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument("--case", required=True)
    parser.add_argument("--cpu", type=int, default=5)
    parser.add_argument("--seconds", type=float, default=60)
    parser.add_argument("--first-seconds", type=float, default=45)
    parser.add_argument("--output", type=Path, required=True)
    args = parser.parse_args()
    run_case(args.case, args.output, cpu=args.cpu, seconds=args.seconds, first_seconds=args.first_seconds)


if __name__ == "__main__":
    main()
