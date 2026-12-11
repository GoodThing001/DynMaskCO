"""Run paired supplementary controls with the previously audited engines."""
from concurrent.futures import ThreadPoolExecutor
from contextlib import nullcontext
from functools import partial
from inspect import getsource
import json
import os
from pathlib import Path
from random import Random
import subprocess
import sys
from time import perf_counter
from unittest.mock import patch

SEEDS = (73841, 73842)
SMOKE_SEED = 73831
REFS = ("v1", "current_v2", "ALNS+", "NDS-Econ", "PyVRP-HGS")
CORE_ARMS = ("candidate", "nearest_start", "heatmap_start", *REFS)
REGRET_ARMS = ("candidate", "no_regret_restart")
HERE = Path(__file__).resolve().parent


def arms(row, mode="main01"):
    if mode == "regret01":
        return REGRET_ARMS
    return (*CORE_ARMS, "single_start") if row["N"] == 100 else CORE_ARMS


def blocks(mode):
    panel = json.loads((HERE / "panel.json").read_text(encoding="utf-8"))
    if mode.startswith("smoke"):
        choices = {("XLTW1xxx", 1000), ("XLTW2xxx", 500), ("Solomon", 100), ("VRPPDL", 100)}
        keys = {}
        for row in panel:
            key = (row["source"], row["N"])
            if key in choices:
                keys.setdefault(key, row)
        return [(row, SMOKE_SEED) for row in keys.values()]
    return [(row, seed) for seed in SEEDS for row in panel]


def reference_setup(row):
    import numpy as np
    import v1_native
    from profit_neural import predict

    frozen = v1_native._ready()
    scope = frozen.access.Scope("round164-supplementary", frozenset({(0, "development", row["case"])}),
                                frozenset({"initialize", "infer", "search"}))
    with frozen.access.restricted_scope(scope):
        predict(frozen.model, dict(features=np.zeros((1, 51, 16), np.float32),
                adjacency=np.zeros((1, 51, 51), np.float32), timestep=np.zeros(1, np.float32)))
    import references
    return frozen, scope, references, references.warm(row)


def lane(mode, index):
    import trial
    from native_size import sized_evaluator, specialize

    row, seed = blocks(mode)[index]
    n = row["N"]
    start = perf_counter()
    kernel = trial.search_kernel(n)
    sized_evaluator(n)
    trial.nearest_constructor(n)
    recipe = "dual_economic" if n == 100 else "economic"
    if mode == "regret01":
        # After an unsuccessful pass, continue the same randomized granular search
        # within the same budget instead of applying spatial removal and regret repair.
        source = getsource(trial.improve)
        first = source.index("        if not stats[0]:\n            # Fixed spatial removal")
        last = source.index("        working = unpacked(out)", first)
        no_regret = specialize(trial.improve, [(source[first:last], "        if not stats[0]:\n            continue\n")],
                               trial.improve.__globals__.copy())
        model, access = None, nullcontext
    else:
        frozen, scope, references, warmed = reference_setup(row)
        model = frozen.model
        access = partial(frozen.access.restricted_scope, scope)
    setup_s = perf_counter() - start
    assigned = arms(row, mode)
    for arm in Random(73840 + index).sample(assigned, len(assigned)):
        if arm == "current_v2":
            tick = perf_counter()
            with references.four_neighbour(warmed[-1]) as graph:
                graph_setup = perf_counter() - tick
                result = references.run(row, seed, arm, warmed, graph=graph)
            result.update(graph_setup_s=graph_setup)
        elif arm in REFS:
            result = references.run(row, seed, arm, warmed)
        else:
            active_recipe = recipe
            if arm == "heatmap_start":
                active_recipe = "dual_heatmap" if n == 100 else "heatmap"
            elif arm == "single_start":
                active_recipe = "economic"
            elif arm == "nearest_start" and n != 100:
                active_recipe = "nearest"
            # Keep the prescribed second start at 100 while changing only its first fleet.
            def first_nearest(task, distance, model=None, **options):
                return trial.nearest(task), {}

            operator = nullcontext()
            if arm == "nearest_start" and n == 100:
                operator = patch.object(trial, "economic", first_nearest)
            elif arm == "no_regret_restart":
                operator = patch.object(trial, "improve", no_regret)
            with access(), operator:
                result = trial.solve(row, active_recipe, seed, 60, kernel, model)
            result.update(arm=arm, recipe=active_recipe)
        result.update(core=list(os.sched_getaffinity(0)), setup_s=setup_s, time_policy="fixed")
        trial.write_result(HERE / mode / f"{row['case']}_{seed}_{arm}.json.gz", result)
        print(row["case"], seed, arm, result["construct_s"], result["terminal_U"], flush=True)


def main():
    if sys.argv[1] == "lane":
        lane(sys.argv[2], int(sys.argv[3]))
        return
    import trial

    mode, *args = sys.argv[1:]
    cpus = list(map(int, args))
    trial.compile_kernels()
    out = HERE / mode
    out.mkdir()
    matrix = blocks(mode)

    def worker(slot):
        failed = []
        for i in range(slot, len(matrix), len(cpus)):
            with (out / f"block{i:03d}.log").open("x") as log:
                command = ["taskset", "-c", str(cpus[slot]), sys.executable, "-B", str(Path(__file__).resolve()),
                           "lane", mode, str(i)]
                child = subprocess.run(command, stdout=log, stderr=subprocess.STDOUT)
            if child.returncode:
                failed.append(i)
        return failed

    with ThreadPoolExecutor(len(cpus)) as pool:
        failures = [i for failed in pool.map(worker, range(len(cpus))) for i in failed]
    expected = sum(len(arms(row, mode)) for row, _ in matrix)
    if failures or len(list(out.glob("*.json.gz"))) != expected:
        raise RuntimeError(f"Incomplete matched matrix, failed block indexes: {failures}")


if __name__ == "__main__":
    main()
