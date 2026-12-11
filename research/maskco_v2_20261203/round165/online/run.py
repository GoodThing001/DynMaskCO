"""Run the fixed-time three-arm group-choice experiment on the open development panel."""
from concurrent.futures import ThreadPoolExecutor
from contextlib import nullcontext
import os
from pathlib import Path
from random import Random
import subprocess
import sys
from time import perf_counter
from unittest.mock import patch

import numpy as np

HERE = Path(__file__).resolve().parent
ARMS = ("economic", "spatial7", "saving7")
SEEDS = (73811, 73812)


class GroupChoice:
    def __init__(self, weighted):
        self.weighted = weighted
        self.parent = None
        self.distance_savings = None
        self.choices = 0
        self.nonfirst_maxima = 0

    def __call__(self, rng, peers, distance, parent):
        n = len(peers) - 1
        if parent is not self.parent:
            predecessor = np.zeros(n + 1, dtype=np.int32)
            successor = np.zeros(n + 1, dtype=np.int32)
            for route in parent:
                predecessor[list(route)] = (0, *route[:-1])
                successor[list(route)] = (*route[1:], 0)
            ids = np.arange(n + 1)
            self.distance_savings = distance[predecessor, ids] + distance[ids, successor] - distance[predecessor, successor]
            self.parent = parent
        anchors = rng.choice(n, size=8, replace=False) + 1
        groups = np.column_stack((anchors, peers[anchors, :6]))
        best = int(np.argmax(self.distance_savings[groups].sum(axis=1)))
        self.choices += 1
        self.nonfirst_maxima += best != 0
        return groups[best if self.weighted else 0].tolist()


def blocks():
    import trial

    return [(row, seed) for seed in SEEDS for row in trial.panel() if row["N"] == 500]


def lane(index):
    import trial
    from native_size import sized_evaluator, specialize

    row, seed = blocks()[index]
    kernel = trial.search_kernel(500)
    sized_evaluator(500)
    old = '            anchor = int(rng.integers(1, n + 1))\n            ids = [anchor, *map(int, peers[anchor, :int(rng.integers(3, 10))])]'
    new = '            ids = choose_group(rng, peers, distance, history[-1]["routes"])'
    for arm in Random(73860 + index).sample(ARMS, len(ARMS)):
        modifier = nullcontext()
        if arm != "economic":
            choice = GroupChoice(weighted=arm == "saving7")
            improved = specialize(trial.improve, [(old, new)], dict(trial.improve.__globals__, choose_group=choice))
            modifier = patch.object(trial, "improve", improved)
        with modifier:
            result = trial.solve(row, "economic", seed, 60, kernel, None)
        if arm != "economic":
            result["search"].update(group_choices=choice.choices, nonfirst_maxima=choice.nonfirst_maxima)
        result.update(arm=arm, recipe="economic", time_policy="fixed")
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
        failures = [index for index in pool.map(worker, range(len(cpus))) if index is not None]
    if failures or len(list(out.glob("*.json.gz"))) != count * len(ARMS):
        raise RuntimeError(f"Incomplete matrix, failed blocks {failures}")


if __name__ == "__main__":
    main()
