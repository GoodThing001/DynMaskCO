"""Switch from strict ALNS to the unchanged state frontier on incumbent stagnation."""

import argparse
from concurrent.futures import ThreadPoolExecutor
from dataclasses import dataclass
import inspect
import json
import os
from pathlib import Path
import subprocess
import sys
from time import perf_counter
from unittest.mock import patch

HERE = Path(__file__).resolve().parent
PROJ = HERE.parent
sys.path.insert(0, str(PROJ / "round04"))
import staged
from staged import jit_alns


TOTAL = 60.0
SEED = 72319
ARMS = (("alns60", None), ("fixed45_hybrid", "hybrid"),
        ("adaptive_hybrid", "hybrid"), ("adaptive_distance_random", "distance_random"))
CPUS = (5, 7)
EPS = 1e-7


@dataclass(frozen=True)
class Timing:
    total: float
    min_alns: float
    patience: float
    max_alns: float


NORMAL = Timing(TOTAL, 10.0, 10.0, 45.0)
SMOKE = Timing(2.0, 0.5, 0.5, 1.0)


def read(path):
    return json.loads(path.read_text(encoding="utf-8"))


def write(path, record):
    path.write_text(json.dumps(record, indent=2, allow_nan=False) + "\n", encoding="utf-8")


def decision(now, last, min_alns, patience, cap):
    """Times are on the common clock; last is an independently admitted incumbent."""
    if now >= cap:
        return "hard_cap"
    if patience is not None and now >= min_alns and now - last >= patience:
        return "stale_accepted_incumbent"
    return None


def verify_staleness_rule():
    # Accepted change at .8 re-arms the timer; an unaccepted candidate does not.
    expected = [
        (.55, .1, None), (.6, .1, "stale_accepted_incumbent"),
        (.95, .8, None), (1.31, .8, "stale_accepted_incumbent"),
        (1.5, 1.45, "hard_cap"),
    ]
    actual = [decision(now, latest, .5, .5, 1.5) for now, latest, _ in expected]
    if actual != [entry[2] for entry in expected]:
        raise ValueError("The accepted-improvement timer did not reset")
    return [{"elapsed_s": now, "last_accepted_s": latest, "decision": actual[index]}
            for index, (now, latest, _) in enumerate(expected)]


def switchable_search(should_switch):
    original = jit_alns.profit_search.alns_search
    source = inspect.getsource(original)
    replacements = (
        ("SimulatedAnnealing(temperature,0.01,0.98)",
         f"SimulatedAnnealing(temperature,0.01,{jit_alns.COOLING})"),
        ("if count >= iterations or time.perf_counter() >= deadline:",
         "if should_switch() or count >= iterations or time.perf_counter() >= deadline:"),
    )
    for old, new in replacements:
        if source.count(old) != 1:
            raise ValueError(f"Unexpected pinned ALNS expression: {old}")
        source = source.replace(old, new)
    values = dict(original.__globals__, should_switch=should_switch)
    exec(compile(source, str(HERE / "adaptive_staged.py"), "exec"), values)
    return values[original.__name__]


def first_phase(task, initial, insertion, started, cap, timing, adaptive):
    current_clock = None
    switch = None
    clock_type = jit_alns.timed_search.SearchClock
    patience = timing.patience if adaptive else None

    def clock_at_cap(task, seconds, **kwargs):
        nonlocal current_clock
        current_clock = clock_type(task, seconds, **kwargs)
        current_clock.deadline = started + cap
        current_clock.seconds = current_clock.deadline - current_clock.start
        return current_clock

    def last_accepted():
        if current_clock is None or not current_clock.events:
            return 0.0
        return current_clock.start - started + current_clock.events[-1]["elapsed_s"]

    def should_switch():
        nonlocal switch
        elapsed = perf_counter() - started
        accepted = last_accepted()
        reason = decision(elapsed, accepted, timing.min_alns, patience, cap)
        if reason is None:
            return False
        switch = {"reason": reason, "decided_global_s": elapsed, "last_accepted_global_s": accepted,
                  "stale_s": elapsed - accepted, "hard_cap_s": cap}
        return True

    configured = switchable_search(should_switch)

    def search(task, **kwargs):
        return configured(task, remove_count=jit_alns.REMOVE_COUNT, **kwargs)

    if perf_counter() >= started + cap:
        raise ValueError("Charged setup exceeded the registered ALNS phase allowance")
    with jit_alns.search_scope(task.ins["name"]), patch.object(task, "initial", lambda: initial), \
            patch.object(jit_alns.profit_search, "alns_search", search), \
            patch.object(jit_alns.profit_search, "insertion_options", insertion), \
            patch.object(jit_alns.timed_search, "SearchClock", clock_at_cap):
        row = jit_alns.timed_search.classical_search(task, "alns", seconds=started + cap - perf_counter(),
                                                     iterations=1000000, seed=SEED)
    if row["failure"] or not row["selected_incumbent_in_budget"]:
        raise ValueError(f"No in-budget strict ALNS phase result: {row['failure']}")
    for event in row["history"]:
        event["global_elapsed_s"] = current_clock.start - started + event["elapsed_s"]
    if switch is None:
        elapsed = perf_counter() - started
        accepted = last_accepted()
        switch = {"reason": "hard_cap" if elapsed >= cap else "library_work_limit",
                  "decided_global_s": elapsed, "last_accepted_global_s": accepted,
                  "stale_s": elapsed - accepted, "hard_cap_s": cap}
    final = row["history"][-1]
    if final["global_elapsed_s"] > cap or abs(final["global_elapsed_s"] - switch["last_accepted_global_s"]) > EPS:
        raise ValueError("The ALNS handoff and the scheduler's audited incumbent disagree")
    if switch["reason"] == "stale_accepted_incumbent" and (
        not adaptive or switch["decided_global_s"] < timing.min_alns or switch["stale_s"] < timing.patience
    ):
        raise ValueError("Stagnation switch preceded its registered thresholds")
    return dict(row, switch=switch, global_finish_s=perf_counter() - started)


def frozen_model(day, geometry):
    folder = PROJ / "round03/customer_rankers01"
    fold = next(row for row in read(folder / "metrics.json")["folds"] if row["held_out_day"] == day)
    if fold["held_out_geometry"] != geometry or day in fold["training_freight_days"]:
        raise ValueError("Frozen day-excluded raw-gap scorer differs")
    path = folder / day / fold["fits"]["raw_gap"]["artifact"]
    return staged.PreferenceModel.load(path), path.relative_to(PROJ).as_posix()


def run_arm(case, initial, initial_u, arm, policy, timing, measured_model):
    setup = perf_counter()
    task = staged.FreightDevTask(case)
    score = task.evaluate(initial, audit=True)
    if abs(score["net_benefit_U"] - initial_u) > EPS:
        raise ValueError("Registered starting solution differs")
    insertion = jit_alns.JitOptions(task)
    model, artifact = measured_model() if policy == "hybrid" else (None, None)
    setup_s = perf_counter() - setup
    cap = timing.total if policy is None else timing.max_alns
    adaptive = arm.startswith("adaptive")
    staged.SEED = SEED
    started = perf_counter()
    phase = first_phase(task, initial, insertion, started, cap, timing, adaptive)
    last = phase["history"][-1]
    handoff = {"routes": last["routes"], "U": last["score"]["net_benefit_U"],
               "global_elapsed_s": last["global_elapsed_s"]}
    refinement = None
    selected = handoff
    if policy is not None:
        refinement = staged.refine(task, handoff["routes"], handoff["U"], model, policy, started, started + timing.total)
        if refinement["history"]:
            selected = refinement["history"][-1]
    actual_elapsed = perf_counter() - started
    independent = staged.FreightDevTask(case)
    events = [] if refinement is None else refinement["history"]
    previous_u, previous_time = handoff["U"], handoff["global_elapsed_s"]
    for event in events:
        audited = independent.evaluate(event["routes"], audit=True)["net_benefit_U"]
        if abs(audited - event["U"]) > EPS or event["U"] <= previous_u + EPS or (
            not previous_time <= event["global_elapsed_s"] <= timing.total
        ):
            raise ValueError("Refinement history violates audited monotone time and objective")
        previous_u, previous_time = event["U"], event["global_elapsed_s"]
    final = independent.evaluate(selected["routes"], audit=True)
    if (abs(final["net_benefit_U"] - selected["U"]) > EPS or selected["global_elapsed_s"] > timing.total
            or selected["U"] < initial_u - EPS):
        raise ValueError("Selected total-time endpoint is not strictly verified")
    return {"case": case, "identity": task.identity(), "arm": arm, "seed": SEED, "timing_limits": vars(timing),
            "affinity": staged.psutil.Process().cpu_affinity(), "setup_outside_clock_s": setup_s, "model_artifact": artifact,
            "initial_routes": initial, "initial_U": initial_u, "handoff": handoff, "phase_one": phase, "refinement": refinement,
            "selected_s": selected["global_elapsed_s"], "U": selected["U"], "routes": selected["routes"], "final": final,
            "actual_elapsed_s": actual_elapsed, "jit_route_requests": insertion.route_requests,
            "jit_insertion_calls": insertion.calls}


def registration():
    entries = staged.development_entries()
    return [(case, CPUS[index % len(CPUS)]) for index, case in enumerate(sorted(entries))]


def run_case(case, cpu, output, timing):
    staged.psutil.Process().cpu_affinity([cpu])
    entry = staged.development_entries()[case]
    admitted = read(PROJ / "data/admission_dev01.json")["cases"][case]
    if admitted["status"] != "PASS":
        raise ValueError("Only the ten previously admitted development cases may be used")
    initial = tuple(tuple(route) for route in admitted["initial_routes"])
    initial_u = admitted["initial_audit"]["net_benefit_U"]

    # Warm the machine-code signature once for the process, before comparing arms.
    before = perf_counter()
    jit_alns.load_pinned_alns()
    bootstrap_task = staged.FreightDevTask(case)
    if bootstrap_task.identity() != admitted["case_identity"]:
        raise ValueError("Registered original development identity differs")
    jit_alns.JitOptions(bootstrap_task)(bootstrap_task, ((2,),), 1)
    warmup = perf_counter() - before
    output.mkdir(exist_ok=False)
    order = staged.np.random.default_rng(SEED + sorted(staged.development_entries()).index(case)).permutation(len(ARMS))
    write(output / "plan.json", {"case": case, "cpu": cpu, "seed": SEED, "time_s": vars(timing),
                                  "arms": [ARMS[index][0] for index in order], "numba_warmup_once_s": warmup,
                                  "clock": "model-ready; task/array/initial audit/model loading outside"})
    for index in order:
        arm, policy = ARMS[index]
        row = run_arm(case, initial, initial_u, arm, policy, timing,
                      lambda: frozen_model(entry["source_delivery_day"], admitted["case_identity"]["geometry_sha256"]))
        write(output / f"{arm}.json", row)
        print(case, arm, row["phase_one"]["switch"]["reason"],
              round(row["phase_one"]["global_finish_s"], 5), row["U"], flush=True)
    write(output / "complete.json", {"status": "COMPLETE", "arms": len(ARMS)})


def worker(cases, cpu, output):
    for case in cases:
        cmd = [sys.executable, "-B", "-X", "utf8", str(Path(__file__).resolve()), "--case", case,
               "--output", str(output / case)]
        with (output / f"{case}.log").open("w", encoding="utf-8") as file:
            result = subprocess.run(cmd, stdout=file, stderr=subprocess.STDOUT).returncode
        (output / f"{case}.exit").write_text(f"{result}\n", encoding="utf-8")
        if result:
            raise RuntimeError(f"{case} failed on CPU{cpu}; see worker log")
        print("Completed", case, "CPU", cpu, flush=True)


def main():
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument("--case", choices=[case for case, _ in registration()])
    parser.add_argument("--smoke", action="store_true")
    parser.add_argument("--output", required=True, type=Path)
    args = parser.parse_args()
    check = verify_staleness_rule()
    if args.case:
        run_case(args.case, 7 if args.smoke else dict(registration())[args.case],
                 args.output, SMOKE if args.smoke else NORMAL)
        if args.smoke:
            write(args.output / "staleness_rule_check.json", check)
    elif args.smoke:
        parser.error("The reduced timing test requires one registered case")
    else:
        args.output.mkdir(exist_ok=False)
        write(args.output / "plan.json", {"pid": os.getpid(), "cases": registration(), "seed": SEED,
                                         "timing": vars(NORMAL), "arms": ARMS, "planned_endpoints": 40,
                                         "clock": "model-ready; all per-state setup and handoff audits inside"})
        with ThreadPoolExecutor(max_workers=len(CPUS)) as pool:
            futures = [pool.submit(worker, [case for case, assigned in registration() if assigned == cpu],
                                   cpu, args.output) for cpu in CPUS]
            for future in futures:
                future.result()
        done = sum(read(args.output / case / "complete.json")["arms"] for case, _ in registration())
        if done != 40:
            raise ValueError("Expected all preregistered adaptive development endpoints")
        write(args.output / "complete.json", {"status": "COMPLETE", "endpoints": done})


if __name__ == "__main__":
    main()
