"""Run the fixed three-arm sparse-frontier scale comparison."""

import argparse
from concurrent.futures import ThreadPoolExecutor
import json
import os
from pathlib import Path
import subprocess
import sys
from time import perf_counter
from unittest.mock import patch

from sparse_state_search import (
    DENSE, Ensemble, ExposedP10, HERE, POLICIES, PROJ, SEED, SparseNeighborhood, np, psutil, state_search, write,
)
from jit_sized import MOTHERS

SIZES = (200, 500)
CPUS = (1, 3)
SECONDS = 60.0
EPS = 1e-6


def read(path):
    return json.loads(path.read_text(encoding="utf-8"))


def blocks():
    return [dict(case=case, N=size, cpu=CPUS[(index + scale) % len(CPUS)])
            for scale, size in enumerate(SIZES) for index, case in enumerate(MOTHERS)]


def name(block):
    return f"{block['case']}_N{block['N']}"


def run(block, output):
    case, size, cpu = (block[key] for key in ("case", "N", "cpu"))
    process = psutil.Process()
    process.cpu_affinity([cpu])
    panel = ExposedP10()
    task, initial, audit = panel.task(case, size)
    task.ins["geometry_sha256"] = case
    model_paths = tuple(PROJ / "round02/neural_pairwise01/local" / f"fold{fold}_learned.npz" for fold in (0, 1))
    model = Ensemble(model_paths)
    source_index = panel.registrations[case, size][1]
    positions = np.random.default_rng(SEED + source_index).permutation(len(POLICIES))
    output.mkdir(exist_ok=False)
    write(output / "plan.json", dict(block, seconds=SECONDS, seed=SEED, initial_routes=initial,
                                    initial_U=audit["net_benefit_U"], identity=task.identity(),
                                    policies=[POLICIES[i][0] for i in positions],
                                    models=[path.relative_to(PROJ).as_posix() for path in model_paths],
                                    setup_inside_timing="all frontier setup, including static sparse lookup"))
    complete = []
    for index in positions:
        variant, policy, use_sparse = POLICIES[index]
        generator = SparseNeighborhood(task, SEED)
        with patch.object(state_search, "neighborhood", generator if use_sparse else DENSE):
            row = state_search.solve(task, initial, model if policy == "hybrid" else None, policy, SEED, SECONDS)
        if row["initial_routes"] != initial or abs(row["initial_U"] - audit["net_benefit_U"]) > EPS or (
            row["selected_s"] > SECONDS or not row["final"]["independently_audited"]
        ):
            raise ValueError("Scale endpoint initial, independent terminal or clock differs")
        row.update(variant=variant, N=size, case=case, source_identity=task.identity(),
                   logical_cpus=process.cpu_affinity(), static_search_setup_s=generator.setup_s)
        write(output / f"{variant}.json", row)
        print(variant, case, size, row["U"], row["candidate_calls"], flush=True)
        complete.append(variant)
    write(output / "complete.json", {"status": "COMPLETE", "arms": complete})


def worker(assigned, output):
    for block in assigned:
        key = name(block)
        command = [sys.executable, "-B", "-X", "utf8", str(Path(__file__).resolve()),
                   "--case", block["case"], "--size", str(block["N"]), "--output", str(output / key)]
        with (output / f"{key}.log").open("w", encoding="utf-8") as logfile:
            code = subprocess.run(command, stdout=logfile, stderr=subprocess.STDOUT).returncode
        (output / f"{key}.exit").write_text(f"{code}\n", encoding="utf-8")
        if code:
            raise RuntimeError(f"Scale block {key} failed; see its log")
        print("Completed", key, "on CPU", block["cpu"], flush=True)


def batch(schedule, output):
    output.mkdir(parents=True, exist_ok=False)
    write(output / "plan.json", {"pid": os.getpid(), "seconds": SECONDS, "seed": SEED, "blocks": schedule,
                                 "arms": [entry[0] for entry in POLICIES], "planned_endpoints": 18,
                                 "scope": "six pre-exposed P10 development scale projections; no learned-model fitting"})
    started = perf_counter()
    with ThreadPoolExecutor(max_workers=len(CPUS)) as pool:
        for future in [pool.submit(worker, [b for b in schedule if b["cpu"] == cpu], output) for cpu in CPUS]:
            future.result()
    completed = sum(len(read(output / name(block) / "complete.json")["arms"]) for block in schedule)
    if completed != 18:
        raise ValueError("Expected 18 completed endpoints")
    write(output / "complete.json", {"status": "COMPLETE", "blocks": len(schedule), "endpoints": completed,
                                     "elapsed_s": perf_counter() - started})


def main():
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument("--case", choices=MOTHERS)
    parser.add_argument("--size", type=int, choices=SIZES)
    parser.add_argument("--output", type=Path, required=True)
    args = parser.parse_args()
    schedule = blocks()
    if args.case is None and args.size is None:
        batch(schedule, args.output.resolve())
    elif args.case is not None and args.size is not None:
        block = next(b for b in schedule if b["case"] == args.case and b["N"] == args.size)
        run(block, args.output)
    else:
        parser.error("a single block requires both case and size")


if __name__ == "__main__":
    main()
