"""Time paired learned and random group selection on raw development instances."""
from concurrent.futures import ThreadPoolExecutor
from contextlib import contextmanager
from importlib.util import module_from_spec, spec_from_file_location
import json
from pathlib import Path
from random import Random
import subprocess
import sys
from unittest.mock import patch
import numpy as np

HERE = Path(__file__).resolve().parent
STUDIES = HERE.parents[1]
sys.path.insert(0, str(STUDIES / "round163_from_raw/candidate01"))
import trial
from native_size import specialize
from numba import njit
from policy_model import Selector, ensemble


class Policy:
    def __init__(self, case):
        self.evaluator = njit(ensemble)
        models = json.loads((HERE / "trees.json").read_text())
        self.spec = models[case]
        self.evaluator(np.zeros((8,8)), np.array(self.spec["trees"]), self.spec["base"])
        self.choice = None

    @contextmanager
    def active(self, arm):
        old = '            anchor = int(rng.integers(1, n + 1))\n            ids = [anchor, *map(int, peers[anchor, :int(rng.integers(3, 10))])]'
        self.choice = None
        def choose(task, rng, near, peers, distance, parent):
            if self.choice is None:
                self.choice = Selector(task, self.spec, self.evaluator, arm)
            return self.choice.choose(rng, near, peers, distance, parent)
        if arm == "random_route18":
            path = STUDIES / "round165_route_online/main01/run.py"
            spec = spec_from_file_location("bare_route_groups", path)
            route = module_from_spec(spec)
            spec.loader.exec_module(route)
            self.choice = route.Choice("route18")
            def choose(task, rng, near, peers, distance, parent):
                return self.choice(rng, near, peers, distance, parent)
        if arm == "economic":
            yield
            return
        replacement = '            ids = choose(task, rng, near, peers, distance, history[-1]["routes"])'
        fn = specialize(trial.improve, [(old, replacement)], dict(trial.improve.__globals__, choose=choose))
        with patch.object(trial, "improve", fn):
            yield


ARMS = ("economic", "random_route18", "matched_first", "economic_policy")
SEEDS = (73971, 73972)


def matrix():
    return [(r,s) for r in trial.panel() if r["N"] == 500 for s in SEEDS]


def lane(index):
    row, seed = matrix()[index]
    kernel = trial.search_kernel(500)
    trial.sized_evaluator(500)
    policy = Policy(row["case"])
    for arm in Random(73970+index).sample(ARMS,len(ARMS)):
        with policy.active(arm):
            r = trial.solve(row, "economic", seed, 60, kernel, None)
        r.update(arm=arm, recipe="economic", time_policy="fixed")
        r["search"].update(selection_calls=getattr(policy.choice,"calls",0),
                           selection_s=getattr(policy.choice,"seconds",0))
        trial.write_result(HERE / "learn01" / f"{row['case']}_{seed}_{arm}.json.gz", r)
        print(row["case"],seed,arm,r["terminal_U"],flush=True)


if __name__ == "__main__":
    if sys.argv[1] == "lane":
        lane(int(sys.argv[2]))
    else:
        name,*cores = sys.argv[1:]
        out = HERE / name
        out.mkdir()
        def worker(slot):
            for i in range(slot,len(matrix()),len(cores)):
                with (out / f"block{i:02d}.log").open("x") as f:
                    subprocess.run(["taskset","-c",cores[slot],sys.executable,"-B",str(Path(__file__).resolve()),
                                    "lane",str(i)],stdout=f,stderr=subprocess.STDOUT,check=True)
        with ThreadPoolExecutor(len(cores)) as pool:
            list(pool.map(worker, range(len(cores))))
        if len(list(out.glob("*.json.gz"))) != len(ARMS) * len(matrix()):
            raise ValueError("Incomplete online comparison")
