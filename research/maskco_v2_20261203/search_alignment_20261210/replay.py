"""Trace the same strict search from each archived opening on the Windows host."""
from concurrent.futures import ThreadPoolExecutor
from functools import partial
import gzip
import json
import os
from pathlib import Path
import subprocess
import sys
from time import perf_counter
from unittest.mock import patch

import numpy as np

HERE = Path(__file__).resolve().parent
ROOT = HERE.parent
SPEED = ROOT / "economic_constructor_speed_20261210"
sys.path.insert(0, str(SPEED))
import bench
from acceleration import economic, symmetric_distances

CELLS = (("n2821", 74821, 6), ("n2821", 74822, 6), ("n8766", 74821, 4), ("n8766", 74822, 2))


def fleet_bytes(state):
    packed = state.tobytes()
    end = packed.index(b"\xff\xff\xff\xff")
    return packed[:end + 4]


class Trace:
    def __init__(self, operators, fixed):
        self.operators = operators
        self.fixed = fixed
        self.rows = []

    def begin(self, left, state):
        row = dict(iteration=len(self.rows) + 1, start_left=left, calls=[], raw=[])
        self.rows.append(row)
        row["entry"] = fleet_bytes(state)

    def call(self, kind, operator, args, identity, input_fleet):
        row = self.rows[-1]
        seconds, out, stats = args[-3:]
        effective = 10.0 if self.fixed else seconds
        before = perf_counter()
        flag = operator(*args[:-3], effective, out, stats)
        elapsed = perf_counter() - before
        success = stats[0] != 0 if kind == "granular" else flag == 1
        row["calls"].append(dict(kind=kind, budget=effective, elapsed=elapsed, flag=flag,
                                 stats=list(map(int, stats)) if kind == "granular" or success else None))
        row["raw"].append((identity.tobytes(), fleet_bytes(input_fleet) if kind == "repair" else None,
                           fleet_bytes(out) if success else None))
        return flag

    def granular_step(self, *args):
        self.call("granular", self.operators.granular_step, args, args[5], args[6])

    def repair_exact_cached(self, *args):
        return self.call("repair", self.operators.repair_exact_cached, args, args[4], args[3])

    def scored(self, elapsed, score, cap):
        self.rows[-1].update(score=score["net_benefit_U"], score_at=elapsed, delivered=elapsed <= cap)


def first_difference(left, right):
    for a,b in zip(left, right):
        if (a["entry"] != b["entry"] or a["raw"] != b["raw"]
                or a.get("score") != b.get("score") or a.get("delivered") != b.get("delivered")):
            return a["iteration"]
    return None


def run_cell(index, folder):
    stem, seed, cpu = CELLS[index]
    frozen = bench.run.load("windows_frozen", ROOT / "round165/solve.py")
    import v2_arms
    from native_size import ProjectionTask, specialize
    trial = frozen.trial
    panel = json.loads((ROOT / "quick_first_holdout_20261210/holdout_panel.json").read_text(encoding="utf-8"))
    row = next(r for r in panel if r["case"].endswith(stem))
    old = {}
    for arm in bench.ARMS:
        with gzip.open(SPEED / "local02" / f"{row['case']}_{seed}_60_{arm}.json.gz", "rt", encoding="utf-8") as src:
            old[arm] = json.load(src)
    opening = tuple(map(tuple, old["frozen"]["history"][0]["routes"]))
    if opening != tuple(map(tuple, old["accelerated"]["history"][0]["routes"])):
        raise ValueError("Archived first fleets differ")
    groups = frozen.load_module("spatial_restarts", frozen.HERE / "route_online/run.py")
    with frozen.on_cpu(cpu), patch.object(v2_arms, "run", v2_arms.run):
        bench.run.install(trial, v2_arms)
        trial.sized_evaluator(1000)
        constructor = trial.solve.__globals__["economic"]
        faster = partial(economic, guard=bench.run.guard, price_slots=constructor.__globals__["price_slots"])
        fast_init = specialize(ProjectionTask.__init__, [
            ("[[math.dist(a, b) for b in points] for a in points]", "symmetric_distances(points)")],
            dict(ProjectionTask.__init__.__globals__, symmetric_distances=symmetric_distances))
        lib = frozen.kernel(frozen.binary(1000), True)

        def attempt(arm, steps=None):
            fixed = steps is not None
            trace = Trace(lib, fixed)
            cap = 3600 if fixed else 60
            choose = groups.Choice("spatial18")
            improvement = specialize(trial.improve, [
                ('            anchor = int(rng.integers(1, n + 1))\n            ids = [anchor, *map(int, peers[anchor, :int(rng.integers(3, 10))])]',
                 '            ids = choose(rng, near, peers, distance, history[-1]["routes"])'),
                ('        order = rng.permutation(customers)', '        if max_steps is not None and len(trace.rows) >= max_steps: break\n        trace.begin(left, state)\n        order = rng.permutation(customers)'),
                ('        if elapsed > cap or', '        trace.scored(elapsed, score, cap)\n        if elapsed > cap or')],
                dict(trial.improve.__globals__, trace=trace, choose=choose, max_steps=steps))
            started = perf_counter()
            if arm == "frozen":
                task = ProjectionTask(row)
                builder = constructor
            else:
                task = ProjectionTask.__new__(ProjectionTask)
                fast_init(task, row)
                builder = faster
            distance = np.asarray(task.ins["distance"], dtype=np.float64)
            task.budget_started, task.budget_deadline = started, started + cap
            proposed, _ = builder(task, distance, None, screened=False)
            score = task.evaluate(opening)
            first = perf_counter() - started
            if proposed != opening or score["net_benefit_U"] != old[arm]["history"][0]["U"]:
                raise ValueError("First fleet failed equality with archived opening")
            history = [dict(routes=opening, U=score["net_benefit_U"], elapsed_s=first, iteration=0)]
            search = improvement(task, distance, trace, history, seed, started, cap)
            for event in history[1:]:
                event["iteration"] = next(r["iteration"] for r in trace.rows
                                          if r.get("score_at") == event["elapsed_s"])
            audit = trial.replay(row, history, cap)
            return dict(trace=trace.rows, first=first, history=history, search=search, audit=audit)

        order = bench.ARMS if seed == 74821 else bench.ARMS[::-1]
        clock = {arm: attempt(arm) for arm in order}
        left,right = (clock[arm]["trace"] for arm in bench.ARMS)
        difference = first_difference(left, right)
        limit = min(len(left),len(right), (difference + 8) if difference else 1_000_000)
        fixed = {arm: attempt(arm, limit) for arm in order[::-1]}
        distinct_fixed = first_difference(*(fixed[arm]["trace"] for arm in bench.ARMS))
        result = dict(mother=row["mother"],seed=seed,cpu=cpu,clock_first_difference=difference,
                      fixed_first_difference=distinct_fixed,fixed_limit=limit, wall=clock,fixed=fixed,
                      archived={arm:dict(first=r["history"][0]["elapsed_s"], end=r["history"][-1]["U"],
                                         passes=r["search"]["granular_passes"]) for arm,r in old.items()})
        with gzip.open(folder / f"{stem}_{seed}.json.gz","xt",encoding="utf-8",compresslevel=2) as out:
            json.dump(result,out,default=lambda raw:raw.hex(),allow_nan=False)


def main():
    folder = HERE / "run01"
    if len(sys.argv)>1:
        run_cell(int(sys.argv[1]),folder)
        return
    folder.mkdir()
    lanes=((0,1),(2,),(3,))
    env=dict(os.environ,OMP_NUM_THREADS="1",OPENBLAS_NUM_THREADS="1",MKL_NUM_THREADS="1",
             NUMBA_NUM_THREADS="1",CUDA_VISIBLE_DEVICES="")

    def drive(lane):
        for index in lane:
            with (folder / f"cell{index}.log").open("x",encoding="utf-8") as log:
                code=subprocess.run([sys.executable,"-X","utf8","-B",__file__,str(index)],
                                    stdout=log,stderr=subprocess.STDOUT,env=env).returncode
            if code:
                return code
        return 0

    with ThreadPoolExecutor(max_workers=len(lanes)) as workers:
        codes=list(workers.map(drive,lanes))
    raise SystemExit(int(any(codes)))


if __name__=="__main__":
    main()
