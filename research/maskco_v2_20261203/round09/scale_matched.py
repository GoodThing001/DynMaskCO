"""Run matched size-aware JIT ALNS and state-search comparisons on exposed P10 cases."""

import argparse
from concurrent.futures import ThreadPoolExecutor
import json
from pathlib import Path
import subprocess
import sys
from time import perf_counter


HERE = Path(__file__).resolve().parent
MOTHERS = ("xtw_n716_p100", "xtw_n819_p100", "xtw_n979_p100")
SIZES = (200, 500)
ARMS = ("alns", "distance_random", "hybrid")
CPUS = (5, 7)
SECONDS = 60.0
SEED = 72319


def read(path):
    return json.loads(path.read_text(encoding="utf-8"))


def write(path, value):
    path.write_text(json.dumps(value, indent=2, allow_nan=False) + "\n", encoding="utf-8")


def tool_paths():
    root = HERE.parent
    sys.path[:0] = [str(root / name) for name in ("round07", "round03")]


def run_cell(case, size, cpu, seconds, output):
    import psutil
    psutil.Process().cpu_affinity([cpu])
    tool_paths()
    from jit_sized import ExposedP10, JitOptions, load_pinned_alns, np, solve as solve_alns
    from scale_state_search import Ensemble, ROUND02
    from state_search import solve as solve_moves

    panel = ExposedP10()
    task, initial, initial_audit = panel.task(case, size)
    identity = task.identity()
    task.ins["geometry_sha256"] = case  # Same mother identifier used by the prior scale pilot.
    model_paths = [ROUND02 / "neural_pairwise01/local" / f"fold{fold}_learned.npz" for fold in (0, 1)]
    model = Ensemble(model_paths)
    model_artifacts = [path.relative_to(HERE.parent).as_posix() for path in model_paths]
    if any(model_state.hidden_weights.shape != (12, 16) for model_state in model.models):
        raise ValueError("Expected the two fixed local 12-to-16 action-utility models")
    load_pinned_alns()
    JitOptions(task)(task, ((2,),), 1)
    arms = list(ARMS)
    np.random.default_rng(SEED + MOTHERS.index(case) + size).shuffle(arms)
    output.mkdir(parents=True, exist_ok=False)
    write(output / "plan.json", {
        "case": case, "N": size, "cpu": cpu, "seed": SEED, "seconds": seconds,
        "arms_in_execution_order": arms, "task_identity": identity,
        "initial_audit": initial_audit, "initial_routes": initial, "hybrid_model_artifacts": model_artifacts,
    })
    for arm in arms:
        row = solve_alns(panel, case, size, seconds, SEED) if arm == "alns" else solve_moves(
            task, initial, model if arm == "hybrid" else None, arm, SEED, seconds,
        )
        if row["initial_routes"] != initial or abs(row["initial_U"] - initial_audit["net_benefit_U"]) > 1e-7:
            raise ValueError(f"Matched common start changed for {case}, N={size}, {arm}")
        routes = tuple(map(tuple, row["routes"]))
        audited = task.evaluate(routes, audit=True)
        if row["selected_s"] > seconds or abs(row["U"] - audited["net_benefit_U"]) > 1e-7:
            raise ValueError(f"Endpoint time or strict route audit failed for {case}, N={size}, {arm}")
        row.update(
            N=size, task_identity=identity, matched_policy=arm, independent_matched_audit=audited,
            matched_cpu=psutil.Process().cpu_affinity(),
            hybrid_model_artifacts=model_artifacts if arm == "hybrid" else [],
        )
        write(output / f"{arm}.json", row)
        print(case, size, arm, f"{row['U']:.6f}", "selected_s", f"{row['selected_s']:.6f}", flush=True)
        task.route.cache_clear()
    write(output / "complete.json", {"endpoints": len(ARMS)})


def case_name(case, size):
    return f"N{size}_{case}"


def worker(items, output):
    for item in items:
        case, size, cpu = (item[key] for key in ("case", "N", "cpu"))
        name = case_name(case, size)
        command = [sys.executable, "-B", "-X", "utf8", str(Path(__file__).resolve()), "--case", case,
                   "--size", str(size), "--cpu", str(cpu), "--output", str(output / name)]
        with (output / f"{name}.log").open("w", encoding="utf-8") as log:
            status = subprocess.run(command, stdout=log, stderr=subprocess.STDOUT).returncode
        (output / f"{name}.exit").write_text(f"{status}\n", encoding="utf-8")
        if status:
            raise RuntimeError(f"Matched size block {name} failed, see its log")
        print("Completed", name, "on CPU", cpu, flush=True)


def batch(output):
    schedule = [(case, size) for size in SIZES for case in MOTHERS]
    blocks = [dict(case=case, N=size, cpu=CPUS[i % len(CPUS)]) for i, (case, size) in enumerate(schedule)]
    assignments = {cpu: [item for item in blocks if item["cpu"] == cpu] for cpu in CPUS}
    output = output.resolve()
    output.mkdir(parents=True, exist_ok=False)
    write(output / "plan.json", {
        "scope": "exposed P10 development", "mothers": MOTHERS, "sizes": SIZES, "arms": ARMS,
        "seed": SEED, "seconds": SECONDS, "blocks": blocks, "planned_endpoints": 18, "confirmation_days_used": 0,
    })
    started = perf_counter()
    with ThreadPoolExecutor(max_workers=len(CPUS)) as pool:
        results = [pool.submit(worker, assigned, output) for assigned in assignments.values()]
        for result in results:
            result.result()
    count = sum(read(output / case_name(case, size) / "complete.json")["endpoints"] for case, size in schedule)
    if count != 18:
        raise ValueError("Expected all 18 matched endpoints")
    write(output / "complete.json", {"blocks": len(schedule), "endpoints": count,
                                     "elapsed_s": perf_counter() - started})


def main():
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument("--case", choices=MOTHERS)
    parser.add_argument("--size", type=int, choices=SIZES)
    parser.add_argument("--cpu", type=int, default=7)
    parser.add_argument("--seconds", type=float, default=SECONDS)
    parser.add_argument("--output", type=Path, required=True)
    args = parser.parse_args()
    if args.case:
        if args.size is None:
            parser.error("a single-case run also requires --size")
        run_cell(args.case, args.size, args.cpu, args.seconds, args.output)
    else:
        if args.seconds != SECONDS or args.size is not None:
            parser.error("custom size and time require --case")
        batch(args.output)


if __name__ == "__main__":
    main()
