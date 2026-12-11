"""Label alternative route groups at true restart points of the original solver."""
from concurrent.futures import ProcessPoolExecutor
import importlib.util
import os
from pathlib import Path
import sys
from time import perf_counter
from unittest.mock import patch
import numpy as np

HERE = Path(__file__).resolve().parent
spec = importlib.util.spec_from_file_location("groups", HERE.parents[1] / "round165_route_groups/batch02/run.py")
groups = importlib.util.module_from_spec(spec)
spec.loader.exec_module(groups)
trial = groups.trial
from native_size import specialize

SEEDS = (73961, 73962, 73963)
CHECKS = (8, 16, 28, 42, 52)


def run_case(row, index, seed, output):
    n = row["N"]
    kernel = trial.search_kernel(n)
    parents = []
    seen = set()
    next_cut = 0
    def record(parent, started):
        nonlocal next_cut
        t = perf_counter() - started
        if next_cut >= len(CHECKS) or t < CHECKS[next_cut]:
            return
        key = parent["routes"]
        if key in seen:
            return
        seen.add(key)
        parents.append(dict(routes=key, U=parent["U"], observed_s=t, accepted_s=parent["elapsed_s"]))
        while next_cut < len(CHECKS) and t >= CHECKS[next_cut]:
            next_cut += 1
    anchor = "            anchor = int(rng.integers(1, n + 1))"
    updated = specialize(trial.improve, [(anchor, '            record(history[-1], started)\n' + anchor)],
                         dict(trial.improve.__globals__, record=record))
    with patch.object(trial, "improve", updated):
        baseline = trial.solve(row, "economic", seed, 60, kernel, None)
    task = trial.ProjectionTask(row)
    nodes = np.asarray(task.ins["nodes"], np.float64)
    distance = np.array(task.ins["distance"])
    model, cfg = task.model, task.c
    params = np.array([cfg["routing"]["speed_km_per_min"], model.rate, model.minimum, model.price,
                       cfg["money"]["distance_U_per_km"], model.cold, cfg["routing"]["capacity_kg"]])
    ordered = np.argsort(distance, axis=1, kind="stable")
    peers = np.array([rs[(rs != i) & (rs != 0)][:16] for i, rs in enumerate(ordered)], np.int32)
    clients = np.arange(1, n + 1, dtype=np.int32)
    for p, parent in enumerate(parents):
        routes = parent["routes"]
        if abs(task.evaluate(routes, audit=True)["net_benefit_U"] - parent["U"]) > 1e-6:
            raise ValueError("Captured restart parent failed strict replay")
        owner = {i: ri for ri, route in enumerate(routes) for i in route}
        rng = np.random.default_rng([166, index, seed, p])
        anchors = rng.choice(clients, size=8, replace=False)
        orders = [rng.permutation(clients) for _ in range(48)]
        parent["groups"] = []
        for j, a in enumerate(anchors):
            ids = groups.route_group(int(a), routes, owner, distance)
            result = groups.previous.evaluate_group(task, kernel, (nodes, distance, params, peers), routes, ids, orders)
            parent["groups"].append(dict(group=j, **result))
    trial.write_result(output / f"{row['case']}_{seed}.json.gz",
                       dict(case=row["case"], source=row["source"], mother=row["mother"], seed=seed,
                            opening=baseline["history"][0], parents=parents, terminal_U=baseline["terminal_U"]))


def lane(args):
    lane_id, cores, output = args
    os.sched_setaffinity(0, {cores[lane_id]})
    panel = sorted((r for r in trial.panel() if r["N"] == 500), key=lambda r: r["case"])
    jobs = [(row, i, s) for s in SEEDS for i, row in enumerate(panel)]
    for row, i, seed in jobs[lane_id::len(cores)]:
        run_case(row, i, seed, output)
        print(row["case"], seed, flush=True)


if __name__ == "__main__":
    name, *cores = sys.argv[1:]
    cores = list(map(int, cores))
    output = HERE / name
    output.mkdir()
    with ProcessPoolExecutor(len(cores)) as pool:
        list(pool.map(lane, ((i, cores, output) for i in range(len(cores)))))
