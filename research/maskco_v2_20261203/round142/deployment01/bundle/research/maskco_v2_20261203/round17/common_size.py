"""Compare sparse suffix policies on identical audited ALNS scale handoffs."""

import argparse
from concurrent.futures import ThreadPoolExecutor
import os
from pathlib import Path
import shutil
import subprocess
import sys
from time import perf_counter
from unittest.mock import patch

HERE = Path(__file__).resolve().parent
PROJ = HERE.parent
sys.path[:0] = [str(PROJ / "round14"), str(PROJ / "round16")]
from staged_size import (EPS, FIRST, MODELS, SECONDS, SEED, ExposedP10, Ensemble, SparseNeighborhood,
                         key, np, operation_scope, psutil, read, schedule, staged, state_search, write)
from bound_online import PartitionCandidates
from local_bound import JitOptions, local_split_value


DONORS = PROJ / "round14/staged_size_online01"
ARM_ORDER_SEED = 72339
ARMS = ("distance_random", "old_neural", "local_bound")
ORIGINAL_CANDIDATES = staged.StateCandidates


def common_parent(panel, job):
    case, size, cpu = job
    task, initial, score = panel.task(case, size)
    path = DONORS / key(case, size) / "sparse_distance_random.json"
    row = read(path)
    handoff, phase = row["handoff"], row["phase_one"]
    last = phase["history"][-1]
    charged = phase["global_elapsed_s"]
    if ((row["case"], row["N"], row["logical_cpus"], row["seed"], row["arm"], row["seconds"],
         row["first_seconds"], row["identity"], tuple(map(tuple, row["initial_routes"])), row["initial_U"]) != (
             case, size, [cpu], SEED, "sparse_distance_random", SECONDS,
             FIRST, task.identity(), initial, score["net_benefit_U"])
        or phase["failure"] or not phase["selected_incumbent_in_budget"]
        or FIRST > charged or charged >= SECONDS
        or not 0 <= handoff["global_elapsed_s"] <= FIRST
        or (last["routes"], last["score"]["net_benefit_U"], last["global_elapsed_s"]) != (
             handoff["routes"], handoff["U"], handoff["global_elapsed_s"])):
        raise ValueError(f"Frozen Round 14 parent identity or measured prefix differs for {case} N={size}")
    score = task.evaluate(handoff["routes"], audit=True)
    if not score["independently_audited"] or abs(score["net_benefit_U"] - handoff["U"]) > EPS:
        raise ValueError("Frozen ALNS prefix failed fresh strict recomputation")
    return {"donor": path.relative_to(PROJ).as_posix(), "handoff": handoff, "charged_prefix_s": charged,
            "archived_initial_routes": row["initial_routes"], "archived_initial_U": row["initial_U"],
            "identity": task.identity()}


def branch(panel, job, parent, arm, model, smoke):
    outside = perf_counter()
    case, size, cpu = job
    task, _, _ = panel.task(case, size)
    common = parent["handoff"]
    prefix = parent["charged_prefix_s"]
    total = prefix + smoke if smoke is not None else SECONDS
    routes = tuple(map(tuple, common["routes"]))
    generator = SparseNeighborhood(task, SEED)
    provider = PartitionCandidates if arm == "local_bound" else ORIGINAL_CANDIDATES
    policy = "distance_random" if arm == "distance_random" else "hybrid"
    task.route.cache_clear()
    setup = perf_counter() - outside
    with operation_scope(task), patch.object(state_search, "neighborhood", generator), \
            patch.object(staged, "StateCandidates", provider):
        began = perf_counter()
        started = began - prefix
        refined = staged.refine(task, routes, common["U"], model if arm == "old_neural" else None,
                                policy, started, started + total)
        wall = perf_counter() - began
    selected = refined["history"][-1] if refined["history"] else common
    fresh, _, _ = panel.task(case, size)
    full = fresh.evaluate(selected["routes"], audit=True)
    if (abs(full["net_benefit_U"] - selected["U"]) > EPS or not full["independently_audited"]
            or not common["global_elapsed_s"] <= selected["global_elapsed_s"] <= total
            or selected["U"] < common["U"] - EPS):
        raise ValueError(f"Strict endpoint, monotonicity or cutoff differs for {arm}")
    return {"case": case, "N": size, "seed": SEED, "logical_cpus": [cpu], "arm": arm, "policy": policy,
            "common": parent, "charged_limit_s": total, "remaining_suffix_s": total - prefix,
            "branch_wall_s": wall, "charged_finish_s": prefix + wall, "setup_outside_clock_s": setup,
            "selected_s": selected["global_elapsed_s"], "routes": selected["routes"], "U": selected["U"],
            "gain_over_handoff_U": selected["U"] - common["U"], "final": full, "refinement": refined,
            "static_sparse_lookup_s": generator.setup_s,
            "models": [path.relative_to(PROJ).as_posix() for path in MODELS] if arm == "old_neural" else []}


def run_block(job, output, smoke=None):
    case, size, cpu = job
    psutil.Process().cpu_affinity([cpu])
    panel = ExposedP10()
    parent = common_parent(panel, job)
    task, _, _ = panel.task(case, size)
    started = perf_counter()
    model = Ensemble(MODELS)
    model_setup_s = perf_counter() - started
    started = perf_counter()
    jit = JitOptions(task)
    local_split_value(jit.nodes, jit.distances, jit.params, np.asarray([1, 2], dtype=np.int32))
    local_jit_setup_s = perf_counter() - started
    del jit, task
    order = list(ARMS)
    np.random.default_rng(ARM_ORDER_SEED + schedule().index(job)).shuffle(order)
    staged.SEED = SEED
    output.mkdir(parents=True, exist_ok=False)
    write(output / "plan.json", {"job": job, "seed": SEED, "order": order, "common": parent, "smoke": smoke,
                                 "model_setup_s": model_setup_s, "local_jit_setup_s": local_jit_setup_s})
    for arm in order:
        row = branch(panel, job, parent, arm, model, smoke)
        write(output / f"{arm}.json", row)
        print(case, size, arm, f"gain={row['gain_over_handoff_U']:.6f}",
              f"candidates={row['refinement']['calls']['candidate_calls']}", flush=True)
    write(output / "complete.json", {"status": "COMPLETE", "branches": len(order)})


def worker(jobs, output):
    for case, size, cpu in jobs:
        name = key(case, size)
        command = [sys.executable, "-B", "-X", "utf8", str(Path(__file__).resolve()), "--block", case,
                   str(size), "--output", str(output / name)]
        with (output / f"{name}.log").open("w", encoding="utf-8") as stream:
            code = subprocess.run(command, stdout=stream, stderr=subprocess.STDOUT).returncode
        (output / f"{name}.exit").write_text(f"{code}\n", encoding="utf-8")
        if code:
            raise RuntimeError(f"Scale suffix block {name} failed; see its log")
        print("Completed", name, "on CPU", cpu, flush=True)


def resources(output):
    use = psutil.cpu_percent(interval=2.0, percpu=True)
    result = {"available_memory_bytes": psutil.virtual_memory().available,
              "free_disk_bytes": shutil.disk_usage(output.parent).free,
              "logical_cpu_percent": use, "affinity": psutil.Process().cpu_affinity()}
    if result["available_memory_bytes"] <= 700 * 2**20 or any(cpu not in result["affinity"] or use[cpu] >= 85 for cpu in (5, 7)):
        raise RuntimeError(f"Resource sample did not admit both fixed suffix cores: {result}")
    return result


def batch(output):
    jobs = schedule()
    snapshot = resources(output)
    output.mkdir(parents=True, exist_ok=False)
    write(output / "plan.json", {"pid": os.getpid(), "jobs": jobs, "arms": ARMS, "seed_for_arm_order": ARM_ORDER_SEED,
                                 "search_seed": SEED, "full_charged_budget_s": SECONDS,
                                 "expected_branches": len(jobs) * len(ARMS), "resources": snapshot,
                                 "clock": "frozen measured ALNS prefix charge plus actual refinement wall time"})
    started = perf_counter()
    with ThreadPoolExecutor(max_workers=2) as lanes:
        active = [lanes.submit(worker, [job for job in jobs if job[2] == cpu], output) for cpu in (5, 7)]
        for future in active:
            future.result()
    branches = sum(read(output / key(case, size) / "complete.json")["branches"] for case, size, _ in jobs)
    if branches != 18:
        raise ValueError("Expected all 18 scale suffixes")
    write(output / "complete.json", {"status": "COMPLETE", "branches": branches, "elapsed_s": perf_counter() - started})


def main():
    parser = argparse.ArgumentParser(description=__doc__)
    mode = parser.add_mutually_exclusive_group()
    mode.add_argument("--smoke", action="store_true")
    mode.add_argument("--block", nargs=2, metavar=("CASE", "N"))
    parser.add_argument("--output", type=Path, required=True)
    args = parser.parse_args()
    if args.smoke:
        job = next(job for job in schedule() if job[1:] == (500, 7))
        run_block(job, args.output, smoke=2.0)
    elif args.block:
        case, size = args.block
        job = next(job for job in schedule() if job[:2] == (case, int(size)))
        run_block(job, args.output)
    else:
        batch(args.output.resolve())


if __name__ == "__main__":
    main()
