"""Compare cached strict ALNS with the from-instance economic candidate."""
from concurrent.futures import ThreadPoolExecutor
import json
import os
from pathlib import Path
from random import Random
import subprocess
import sys
from time import perf_counter
from unittest.mock import patch

import numpy as np

HERE = Path(__file__).resolve().parent
ARMS = ("economic_candidate", "cached_ALNS")
SEEDS = (73811, 73812)


class ExactRepair:
    """Use the round160 native repair with the active customer count and raw-clock inputs."""
    def __init__(self, kernel):
        self.kernel = kernel
        self.task = None
        self.calls = self.prices = 0

    def __call__(self, task, partial, removed, *, regret, deadline):
        import trial
        import v2_arms

        expired = v2_arms.core.staged.jit_alns.profit_search.BudgetExpired
        if perf_counter() >= deadline:
            raise expired
        if self.task is not task:
            self.task = task
            config, model = task.c, task.model
            self.nodes = np.asarray(task.ins["nodes"], np.float64)
            self.distance = np.asarray(task.ins["distance"], np.float64)
            self.params = np.array([config["routing"]["speed_km_per_min"], model.rate, model.minimum, model.price,
                                    config["money"]["distance_U_per_km"], model.cold, config["routing"]["capacity_kg"]])
            self.out = np.empty(2 * task.row["N"] + 1, np.int32)
            self.stats = np.zeros(1, np.int64)
        pending = np.array(sorted(removed), dtype=np.int32)
        flag = self.kernel.repair_exact_cached(self.nodes, self.distance, self.params, trial.packed(partial, task.row["N"]),
                                               pending, len(pending), regret, deadline - perf_counter(), self.out, self.stats)
        self.calls += 1
        if not flag or perf_counter() >= deadline:
            raise expired
        if flag != 1:
            raise ValueError("Strict cache rejected a covered partial fleet")
        self.prices += int(self.stats[0])
        return trial.unpacked(self.out)


def blocks():
    import trial

    panel = trial.panel()
    return [(r, seed) for n in (1000, 500, 100) for seed in SEEDS for r in panel if r["N"] == n]


def qualification(row, kernel, index):
    import references
    import trial
    import v2_arms

    task = references.external.Task(row)
    fleet = trial.nearest(task)
    search = v2_arms.core.staged.jit_alns.profit_search
    jit = v2_arms.core.JitOptions(task)
    rng = np.random.default_rng(73865 + index)
    removed = tuple(map(int, rng.choice(row["N"], size=10, replace=False) + 1))
    partial = search.remove_customers(fleet, removed)
    cached = ExactRepair(kernel)
    matched = []
    with v2_arms.core.operation_scope(task), patch.object(search, "insertion_options", jit):
        jit(task, ((2,),), 1)
        for regret in (False, True):
            baseline = search.repair(task, partial, removed, regret=regret, deadline=perf_counter() + 60)
            result = cached(task, partial, removed, regret=regret, deadline=perf_counter() + 60)
            baseline = tuple(map(tuple, baseline))
            a, b = (task.evaluate(v, audit=True)["net_benefit_U"] for v in (baseline, result))
            if a != b or result != baseline:
                raise ValueError(f"Different strict repairs for {row['case']} regret={regret}, delta={b-a}")
            matched.append(dict(regret=regret, U=a, routes_match=True))
    return dict(case=row["case"], removed=removed, paired=matched)


def lane(index):
    import trial
    import references
    import v2_arms

    row, seed = blocks()[index]
    n = row["N"]
    kernel = trial.search_kernel(n)
    trial.sized_evaluator(n)
    trial.nearest_constructor(n)
    v2_arms.load_pinned_alns()
    references.external.torch.set_num_threads(1)
    references.external.torch.set_num_interop_threads(1)
    if seed == SEEDS[0]:
        gate = qualification(row, kernel, index)
        (HERE / "main01" / f"{row['case']}.qualification.json").write_text(json.dumps(gate))
    for arm in Random(73866 + index).sample(ARMS, len(ARMS)):
        if arm == "economic_candidate":
            recipe = "dual_economic" if n == 100 else "economic"
            result = trial.solve(row, recipe, seed, 60, kernel, None)
            result.update(recipe=recipe)
        else:
            cache = ExactRepair(kernel)
            search = v2_arms.core.staged.jit_alns.profit_search
            with patch.object(search, "repair", cache):
                result = references.run(row, seed, "ALNS+", (None, None, None, None))
            if not cache.calls or not cache.prices:
                raise ValueError("ALNS did not use the exact cached repair")
            result["search"].update(cached_repair_calls=cache.calls, cached_prices=cache.prices)
            result.update(recipe="round160_cached_from_raw")
        result.update(arm=arm, core=list(os.sched_getaffinity(0)), time_policy="fixed")
        trial.write_result(HERE / "main01" / f"{row['case']}_{seed}_{arm}.json.gz", result)
        print(row["case"], seed, arm, result["terminal_U"], flush=True)


def main():
    if sys.argv[1] == "lane":
        lane(int(sys.argv[2]))
        return
    import trial

    cpus = list(map(int, sys.argv[1:]))
    trial.compile_kernels()
    out = HERE / "main01"
    out.mkdir()
    count = len(blocks())

    def worker(slot):
        for index in range(slot, count, len(cpus)):
            with (out / f"block{index:02d}.log").open("x") as log:
                command = ["taskset", "-c", str(cpus[slot]), sys.executable, "-B", str(HERE / "run.py"), "lane", str(index)]
                result = subprocess.run(command, stdout=log, stderr=subprocess.STDOUT)
            if result.returncode:
                return index
        return None

    with ThreadPoolExecutor(len(cpus)) as pool:
        failures = [i for i in pool.map(worker, range(len(cpus))) if i is not None]
    if failures or len(list(out.glob("*.json.gz"))) != count * len(ARMS):
        raise RuntimeError(f"Incomplete paired matrix, failed blocks {failures}")


if __name__ == "__main__":
    main()
