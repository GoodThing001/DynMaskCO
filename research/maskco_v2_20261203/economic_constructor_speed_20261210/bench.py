"""Run paired fixed-budget benchmarks with a constructor-only substitution."""
from concurrent.futures import ThreadPoolExecutor
from functools import partial
import gzip
from importlib.util import module_from_spec, spec_from_file_location
import json
import os
from pathlib import Path
from random import Random
import subprocess
import sys
from time import perf_counter
from unittest.mock import patch

import numpy as np

import acceleration

HERE = Path(__file__).resolve().parent
ROOT = HERE.parent if (HERE.parent / "budget_validation_20261210").is_dir() else HERE.parents[1]
spec = spec_from_file_location("fixed_budget", ROOT / "budget_validation_20261210/run.py")
run = module_from_spec(spec)
spec.loader.exec_module(run)

SEEDS = (74821, 74822)
BUDGETS = (5, 60)
ARMS = ("frozen", "accelerated")


def write(name, record):
    with gzip.open(HERE / f"{name}.json.gz", "xt", encoding="utf-8") as out:
        json.dump(record, out, allow_nan=False)


def validate_constructor(row, task_type, faster_init, frozen, faster, cpu, base_first):
    records, fleets, matrices = {}, {}, {}
    order = ARMS if base_first else ARMS[::-1]
    for arm in order:
        start = perf_counter()
        if arm == "frozen":
            task = task_type(row)
            constructor = frozen
        else:
            task = task_type.__new__(task_type)
            faster_init(task, row)
            constructor = faster
        distance = np.asarray(task.ins["distance"], dtype=np.float64)
        modeled = perf_counter()
        task.budget_started, task.budget_deadline = start, start + 60
        fleet, stats = constructor(task, distance, None, screened=False)
        constructed = perf_counter()
        score = task.evaluate(fleet, audit=True)
        fleets[arm], matrices[arm] = fleet, distance
        records[arm] = dict(model_s=modeled-start, economic_s=constructed-modeled,
                            fleet_audit_s=perf_counter()-constructed, U=score["net_benefit_U"],
                            priced=stats["candidates"], feasible=stats["feasible"], vehicles=len(fleet))
    original, candidate = (records[arm] for arm in ARMS)
    if (not np.array_equal(*[matrices[arm].view(np.uint64) for arm in ARMS])
            or fleets["frozen"] != fleets["accelerated"]
            or any(original[k] != candidate[k] for k in ("U", "priced", "feasible"))):
        raise ValueError(f"Accelerated construction diverged for {row['case']}")
    write(f"parity_{row['case']}", dict(kind="parity", case=row["case"], mother=row["mother"],
                                      cpu=cpu, base_first=base_first, **records))


def evaluate(row, arm, seed, cap, cpu, normal, fast, combined, task_type, faster_init, faster, trial):
    if arm == "accelerated":
        with patch.object(task_type, "__init__", faster_init), patch.dict(
                trial.solve.__globals__, economic=faster):
            result = run.v2(row, seed, cap, normal, fast, combined, quick=False)
    else:
        result = run.v2(row, seed, cap, normal, fast, combined, quick=False)
    history = result["history"]
    if history:
        if any(len(event["routes"]) > row["K"] for event in history):
            raise ValueError(f"Fleet over the original evaluation cap for {row['case']}")
        audit = trial.replay(row, history, cap)
        terminal_score = task_type(row).evaluate(history[-1]["routes"], audit=True)
    else:
        audit, terminal_score = dict(states=0, routes=0), None
    write(f"{row['case']}_{seed}_{cap}_{arm}", dict(
        kind="endpoint", case=row["case"], mother=row["mother"], source=row["source"], arm=arm, seed=seed,
        cap=cap, cpu=cpu, feasible=bool(history), wall_s=result["wall_s"], audit=audit,
        terminal_score=terminal_score, constructor_cutoff=result.get("constructor_cutoff", False),
        construct_stats=result.get("construct_stats"), search=result.get("search"), history=history))
    print(row["case"], seed, cap, arm, history[-1]["U"] if history else "NO_FEASIBLE_INCUMBENT", flush=True)
    return history[0] if history else None


def worker(cells, cpu):
    os.sched_setaffinity(0, {cpu})
    sys.path.insert(0, str(run.REF))
    import trial
    import v2_arms
    import references

    references.external.torch.set_num_threads(1)
    references.external.torch.set_num_interop_threads(1)
    run.install(trial, v2_arms)
    trial.sized_evaluator(1000)
    normal, fast = run.kernel(1000)
    combined = run.load("current_combined", ROOT / "round165_combined/main01/recipe.py")
    run_cells(cells, cpu, normal, fast, combined, trial)


def run_cells(cells, cpu, normal, fast, combined, trial):
    from native_size import ProjectionTask, specialize

    frozen = trial.solve.__globals__["economic"]
    faster = partial(acceleration.economic, guard=run.guard, price_slots=frozen.__globals__["price_slots"])
    faster_init = specialize(ProjectionTask.__init__, [
        ("[[math.dist(a, b) for b in points] for a in points]", "symmetric_distances(points)")],
        dict(ProjectionTask.__init__.__globals__, symmetric_distances=acceleration.symmetric_distances))
    for row, seed, base_first, parity in cells:
        if parity:
            validate_constructor(row, ProjectionTask, faster_init, frozen, faster, cpu, base_first)
        for cap in BUDGETS:
            openings = [evaluate(row, arm, seed, cap, cpu, normal, fast, combined,
                                 ProjectionTask, faster_init, faster, trial)
                        for arm in (ARMS if base_first else ARMS[::-1])]
            if all(openings) and (openings[0]["routes"] != openings[1]["routes"]
                                  or openings[0]["U"] != openings[1]["U"]):
                raise ValueError(f"Paired first fleets diverged for {row['case']}/{seed}/{cap}")


def assigned_cells(inputs, panel_path):
    established = set(inputs["eligible"])
    panel = [row for row in json.loads(panel_path.read_text(encoding="utf-8")) if row["case"] in established]
    if len(panel) != len(established):
        raise ValueError("Missing or duplicate source instance")
    items = [(row, seed, (index + s) % 2 == 0, s == 0)
             for index, row in enumerate(panel) for s, seed in enumerate(SEEDS)]
    Random(74821).shuffle(items)
    return items


def main():
    inputs = json.loads((HERE / "inputs.json").read_text(encoding="utf-8"))
    items = assigned_cells(inputs, ROOT / "quick_first_holdout_20261210/holdout_panel.json")
    cores = inputs["cores"]
    if len(sys.argv) > 1:
        index = int(sys.argv[1])
        worker(items[index::len(cores)], cores[index])
        return

    def launch(index):
        with (HERE / f"lane{index}.log").open("x", encoding="utf-8") as log:
            return subprocess.run([sys.executable, "-B", __file__, str(index)], stdout=log,
                                  stderr=subprocess.STDOUT).returncode

    with ThreadPoolExecutor(max_workers=len(cores)) as pool:
        codes = list(pool.map(launch, range(min(len(cores), len(items)))))
    expected = len(inputs["eligible"]) + len(items) * len(BUDGETS) * len(ARMS)
    raise SystemExit(int(any(codes) or len(list(HERE.glob("*.json.gz"))) != expected))


if __name__ == "__main__":
    main()
