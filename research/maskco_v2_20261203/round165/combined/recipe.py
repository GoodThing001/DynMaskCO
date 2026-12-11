"""Run a registered choice of strict pricing kernel and restart group on one raw projection."""
import ctypes
from functools import lru_cache
from importlib.util import module_from_spec, spec_from_file_location
from pathlib import Path
import sys
from time import perf_counter
from unittest.mock import patch

HERE = Path(__file__).resolve().parent
STUDIES = HERE.parents[1]
sys.path.insert(0, str(STUDIES / "round165_reference/main01"))
ARMS = ("economic", "reuse", "mixed18", "reuse_mixed18", "reuse_spatial18")


@lru_cache(maxsize=1)
def group_choices():
    spec = spec_from_file_location("strict_route_choices", STUDIES / "round165_route_online/main01/run.py")
    module = module_from_spec(spec)
    spec.loader.exec_module(module)
    return module.Choice


@lru_cache(maxsize=4)
def operators(n, reuse):
    import trial

    lib = trial.search_kernel(n)
    step = lib.granular_step
    if reuse:
        directory = STUDIES / "round165_kernel" / ("medium01" if n == 500 else "scales01")
        step = ctypes.CDLL(str(directory / f"strict{n}.so")).granular_reuse
        step.argtypes, step.restype = lib.granular_step.argtypes, None
    return step, lib.repair_exact_cached


class TimedOperators:
    def __init__(self, n, arm):
        self.step, self.repair = operators(n, arm.startswith("reuse"))
        self.choice = None
        if arm.endswith("18"):
            self.choice = group_choices()("mixed18" if arm.endswith("mixed18") else "spatial18")
        self.group_s = self.granular_s = self.repair_s = 0.
        self.group_calls = self.granular_calls = self.repair_calls = self.customers_removed = 0

    def choose(self, rng, near, peers, distance, parent):
        start = perf_counter()
        if self.choice is None:
            anchor = int(rng.integers(1, len(distance)))
            selected = [anchor, *map(int, peers[anchor, :int(rng.integers(3, 10))])]
        else:
            selected = self.choice(rng, near, peers, distance, parent)
        self.group_calls += 1
        self.customers_removed += len(selected)
        self.group_s += perf_counter() - start
        return selected

    def granular_step(self, *args):
        start = perf_counter()
        self.step(*args)
        self.granular_s += perf_counter() - start
        self.granular_calls += 1

    def repair_exact_cached(self, *args):
        start = perf_counter()
        result = self.repair(*args)
        self.repair_s += perf_counter() - start
        self.repair_calls += 1
        return result

    def costs(self):
        return dict(group_s=self.group_s, granular_s=self.granular_s, repair_s=self.repair_s,
                    group_calls=self.group_calls, granular_calls=self.granular_calls, repair_calls=self.repair_calls,
                    customers_selected=self.customers_removed, large_groups=self.choice.large if self.choice else 0)


def solve(row, arm, seed, cap=60, adaptive=None):
    import trial
    from native_size import specialize

    if arm not in ARMS or row["N"] not in (500, 1000):
        raise ValueError("Unsupported combination or scale")
    trial.sized_evaluator(row["N"])
    ops = TimedOperators(row["N"], arm)
    old = '            anchor = int(rng.integers(1, n + 1))\n            ids = [anchor, *map(int, peers[anchor, :int(rng.integers(3, 10))])]'
    new = '            ids = choose(rng, near, peers, distance, history[-1]["routes"])'
    improve = specialize(trial.improve, [(old, new)], dict(trial.improve.__globals__, choose=ops.choose))
    with patch.object(trial, "improve", improve):
        result = trial.solve(row, "economic", seed, cap, ops, None, adaptive=adaptive)
    result["search"].update(ops.costs())
    result.update(arm=arm, recipe="economic", time_policy="adaptive" if adaptive else "fixed")
    return result
