"""Compare strong ALNS and its sparse refinements on six exposed P10 projections."""

import argparse
from concurrent.futures import ThreadPoolExecutor
import json
import os
from pathlib import Path
from statistics import fmean
import subprocess
import sys
from time import perf_counter
from unittest.mock import patch

for variable in ("OMP_NUM_THREADS", "OPENBLAS_NUM_THREADS", "MKL_NUM_THREADS"):
    os.environ[variable] = "1"

HERE = Path(__file__).resolve().parent
PROJ = HERE.parent
sys.path[:0] = [str(PROJ / "round09"), str(PROJ / "round07"), str(PROJ / "round04")]
from jit_sized import (COOLING, EPS, MOTHERS, REMOVE_COUNT, ExposedP10, JitOptions,
                       dimension_adjusted, load_pinned_alns, operation_scope, profit_search, write)
from sparse_state_search import Ensemble, SEED, SparseNeighborhood, np, psutil, state_search
import staged


SIZES = (200, 500)
CPUS = (5, 7)
SECONDS = 60.0
FIRST = 45.0
ARMS = (("alns60", None), ("sparse_distance_random", "distance_random"), ("sparse_hybrid", "hybrid"))
MODELS = tuple(PROJ / "round02/neural_pairwise01/local" / f"fold{fold}_learned.npz" for fold in (0, 1))


def read(path):
    return json.loads(path.read_text(encoding="utf8"))


def schedule():
    return [(case, size, CPUS[(index + scale) % len(CPUS)])
            for scale, size in enumerate(SIZES) for index, case in enumerate(MOTHERS)]


def search_for_size(size):
    return dimension_adjusted(profit_search.alns_search, (
        ("1,101", f"1,{size + 1}", 3),
        ("SimulatedAnnealing(temperature,0.01,0.98)", f"SimulatedAnnealing(temperature,0.01,{COOLING})", 1),
    ))


def run_arm(panel, case, size, arm, policy, configured, initial, initial_u, seconds, first):
    setup = perf_counter()
    task, original_routes, original_score = panel.task(case, size)
    if original_routes != initial or abs(original_score["net_benefit_U"] - initial_u) > EPS:
        raise ValueError("P10 projected common start differs across arms")
    insertion = JitOptions(task)
    model = Ensemble(MODELS) if policy == "hybrid" else None
    generator = None if policy is None else SparseNeighborhood(task, SEED)
    setup_s = perf_counter() - setup
    phase_cap = seconds if policy is None else first
    started = perf_counter()
    with patch.object(staged.jit_alns, "search_scope", lambda case: operation_scope(task)):
        phase_one = staged.alns_phase(task, initial, insertion, configured, started + phase_cap, started)
    if not phase_one["history"] or not phase_one["selected_incumbent_in_budget"]:
        raise ValueError("The N-aware ALNS has no strictly selected in-budget incumbent")
    end = phase_one["history"][-1]
    handoff = {"routes": end["routes"], "U": end["score"]["net_benefit_U"],
               "global_elapsed_s": end["global_elapsed_s"]}
    if not 0 <= handoff["global_elapsed_s"] <= phase_cap:
        raise ValueError("The selected ALNS incumbent missed the absolute phase cutoff")
    selected, refinement = handoff, None
    if policy is not None:
        with operation_scope(task), patch.object(state_search, "neighborhood", generator):
            refinement = staged.refine(task, handoff["routes"], handoff["U"], model,
                                       policy, started, started + seconds)
        if refinement["history"]:
            selected = refinement["history"][-1]
    search_finished_s = perf_counter() - started
    fresh, _, _ = panel.task(case, size)
    handoff_audit = fresh.evaluate(handoff["routes"], audit=True)
    final = fresh.evaluate(selected["routes"], audit=True)
    if not (handoff_audit["independently_audited"] and final["independently_audited"] and
            abs(handoff_audit["net_benefit_U"] - handoff["U"]) <= EPS and
            abs(final["net_benefit_U"] - selected["U"]) <= EPS and
            initial_u <= selected["U"] + EPS and 0 <= selected["global_elapsed_s"] <= seconds):
        raise ValueError("Fresh strict audit or total endpoint cutoff differs")
    trace = [(row["global_elapsed_s"], row["score"]["net_benefit_U"]) for row in phase_one["history"]]
    if refinement is not None:
        if refinement["started_global_s"] < phase_one["global_elapsed_s"]:
            raise ValueError("Refinement clock preceded ALNS handoff")
        trace.extend((row["global_elapsed_s"], row["U"]) for row in refinement["history"])
    if (trace[0][1] != initial_u or any(t1 < t0 or u1 <= u0 for (t0, u0), (t1, u1) in zip(trace, trace[1:]))):
        raise ValueError("Combined strict incumbent history differs from the common-clock trajectory")
    return dict(case=case, N=size, identity=task.identity(), arm=arm, seed=SEED,
                logical_cpus=psutil.Process().cpu_affinity(), initial_routes=initial, initial_U=initial_u,
                seconds=seconds, first_seconds=phase_cap, setup_outside_clock_s=setup_s,
                search_finished_s=search_finished_s, phase_one=phase_one, handoff=handoff,
                handoff_audit=handoff_audit, refinement=refinement, final=final, U=selected["U"],
                routes=selected["routes"], selected_s=selected["global_elapsed_s"],
                phase_two_gain_U=selected["U"] - handoff["U"],
                sparse_prepare_s=None if generator is None else generator.setup_s,
                models=[path.relative_to(PROJ).as_posix() for path in MODELS] if model is not None else [])


def run_block(case, size, cpu, output, seconds, first, *, smoke):
    psutil.Process().cpu_affinity([cpu])
    setup = perf_counter()
    panel = ExposedP10()
    task, initial, audit = panel.task(case, size)
    initial_u = audit["net_benefit_U"]
    load_pinned_alns()
    JitOptions(task)(task, ((2,),), 1)
    configured = search_for_size(size)
    index = panel.registrations[case, size][1]
    order = np.random.default_rng(SEED + index).permutation(len(ARMS))
    staged.SEED = SEED
    output.mkdir(parents=True, exist_ok=False)
    write(output / "plan.json", {"case": case, "N": size, "identity": task.identity(), "cpu": cpu,
                                 "seed": SEED, "initial_U": initial_u, "initial_routes": initial,
                                 "seconds": seconds, "first_seconds": first, "cooling": COOLING,
                                 "remove_count": REMOVE_COUNT, "block_setup_s": perf_counter() - setup,
                                 "arms": [ARMS[i][0] for i in order], "functional_smoke": smoke})
    summary = []
    for i in order:
        arm, policy = ARMS[i]
        endpoint = run_arm(panel, case, size, arm, policy, configured, initial, initial_u, seconds, first)
        write(output / f"{arm}.json", endpoint)
        summary.append({key: endpoint[key] for key in ("arm", "U", "selected_s", "phase_two_gain_U",
                                                       "sparse_prepare_s", "setup_outside_clock_s")})
        print(case, size, arm, f"U={endpoint['U']:.6f}", f"selected={endpoint['selected_s']:.4f}s", flush=True)
    write(output / "complete.json", {"status": "PASS", "endpoints": summary})


def key(case, size):
    return f"{case}_N{size}"


def worker(jobs, output):
    for case, size, _ in jobs:
        block = key(case, size)
        command = [sys.executable, "-B", "-X", "utf8", str(Path(__file__).resolve()), "--block",
                   case, str(size), "--output", str(output / block)]
        with (output / f"{block}.log").open("w", encoding="utf8") as stream:
            code = subprocess.run(command, stdout=stream, stderr=subprocess.STDOUT).returncode
        (output / f"{block}.exit").write_text(f"{code}\n", encoding="utf8")
        if code:
            raise RuntimeError(f"Scaled staged block {block} failed; see its log")


def batch(output):
    jobs = schedule()
    output.mkdir(parents=True, exist_ok=False)
    write(output / "plan.json", {"pid": os.getpid(), "seed": SEED, "seconds": SECONDS,
                                 "first_seconds": FIRST, "jobs": jobs, "planned_endpoints": 18})
    with ThreadPoolExecutor(max_workers=len(CPUS)) as pool:
        futures = [pool.submit(worker, [job for job in jobs if job[2] == cpu], output) for cpu in CPUS]
        for future in futures:
            future.result()
    differences = []
    for case, size, cpu in jobs:
        directory = output / key(case, size)
        completed = read(directory / "complete.json")
        endpoints = {arm: read(directory / f"{arm}.json") for arm, _ in ARMS}
        original = endpoints["alns60"]
        for arm, policy in ARMS:
            row = endpoints[arm]
            if (row["case"], row["N"], row["seed"], row["arm"], row["seconds"], row["first_seconds"],
                    row["logical_cpus"], row["identity"], row["initial_U"], row["initial_routes"]) != (
                    case, size, SEED, arm, SECONDS, SECONDS if policy is None else FIRST,
                    [cpu], original["identity"], original["initial_U"], original["initial_routes"]):
                raise ValueError("Batch output changed match, wall clock or common initialization")
        if len(completed["endpoints"]) != len(ARMS):
            raise ValueError("A P10 scale block is incomplete")
        neural, control, alone = (endpoints[arm]["U"] for arm in ("sparse_hybrid", "sparse_distance_random", "alns60"))
        differences.append(dict(case=case, N=size, neural_minus_alns_U=neural - alone,
                                control_minus_alns_U=control - alone, neural_minus_control_U=neural - control))
    metrics = ("neural_minus_alns_U", "control_minus_alns_U", "neural_minus_control_U")
    write(output / "complete.json", {"status": "PASS", "endpoints": len(ARMS) * len(differences),
                                     "differences": differences,
                                     "mean_by_N": {size: {metric: fmean(row[metric] for row in differences if row["N"] == size)
                                                           for metric in metrics} for size in SIZES}})


def main():
    parser = argparse.ArgumentParser(description=__doc__)
    mode = parser.add_mutually_exclusive_group()
    mode.add_argument("--smoke", action="store_true")
    mode.add_argument("--block", nargs=2, metavar=("CASE", "N"))
    parser.add_argument("--output", type=Path, required=True)
    args = parser.parse_args()
    if args.smoke:
        run_block(MOTHERS[0], 500, 7, args.output, 2.0, 1.0, smoke=True)
    elif args.block:
        case, raw_size = args.block
        job = next(item for item in schedule() if item[:2] == (case, int(raw_size)))
        run_block(*job, args.output, SECONDS, FIRST, smoke=False)
    else:
        batch(args.output.resolve())


if __name__ == "__main__":
    main()
