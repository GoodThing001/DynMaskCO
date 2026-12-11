"""Measure paired restart choices on archived 500-customer incumbents."""
from concurrent.futures import ThreadPoolExecutor
import gzip
import json
import os
from pathlib import Path
import subprocess
import sys
from time import perf_counter

import numpy as np

HERE = Path(__file__).resolve().parent
PRIOR = HERE.parents[1] / "round163_from_raw/candidate01"
sys.path.insert(0, str(PRIOR))
import trial


def evaluate_group(task, kernel, arrays, routes, members, orders):
    n = task.row["N"]
    nodes, distance, params, peers = arrays
    removed = set(members)
    partial = [tuple(i for i in route if i not in removed) for route in routes]
    state = np.empty(2*n+1, np.int32)
    stats = np.zeros(2, np.int64)
    begun = perf_counter()
    flag = kernel.repair_exact_cached(nodes, distance, params, trial.packed(partial, n),
                                      np.asarray(members, np.int32), len(members), True, 60., state, stats)
    if flag != 1:
        raise ValueError("Strict repair did not complete")
    repair_s = perf_counter() - begun
    repaired = trial.unpacked(state)
    score = task.evaluate(repaired, audit=True)["net_benefit_U"]
    steps = queries = 0
    out = np.empty_like(state)
    for order in orders:
        begun = perf_counter()
        kernel.granular_step(nodes, distance, params, peers, 16, order, state, 60., out, stats)
        if perf_counter() - begun >= 60.:
            raise TimeoutError("Fixed work exceeded the per-call guard")
        queries += int(stats[1])
        if not stats[0]:
            break
        state, out = out, state
        steps += 1
    terminal = trial.unpacked(state)
    final = task.evaluate(terminal, audit=True)["net_benefit_U"]
    if final + 1e-7 < score:
        raise ValueError("Improving descent lowered the score")
    return dict(ids=members, repaired_U=score, repaired_routes=repaired, final_U=final,
                final_routes=terminal, steps=steps, queries=queries, repair_s=repair_s)


def case_run(idx, row, target):
    task = trial.ProjectionTask(row)
    n = row["N"]
    nodes = np.asarray(task.ins["nodes"], np.float64)
    distance = np.asarray(task.ins["distance"], np.float64)
    model, cfg = task.model, task.c
    params = np.array([cfg["routing"]["speed_km_per_min"], model.rate, model.minimum, model.price,
                       cfg["money"]["distance_U_per_km"], model.cold, cfg["routing"]["capacity_kg"]])
    ordered = np.argsort(distance, axis=1, kind="stable")
    peers = np.array([line[(line != i) & (line != 0)][:16] for i, line in enumerate(ordered)], np.int32)
    arrays = (nodes, distance, params, peers)
    customers = np.arange(1, n+1, dtype=np.int32)
    kernel = trial.search_kernel(n)
    parents = []
    for seed in (73811, 73812):
        filename = f"{row['case']}_{seed}_economic_candidate.json.gz"
        with gzip.open(PRIOR / "candidate01" / filename, "rt", encoding="utf-8") as stream:
            record = json.load(stream)
        for at in (15, 45):
            h = next(x for x in reversed(record["history"]) if x["elapsed_s"] <= at)
            routes = tuple(map(tuple, h["routes"]))
            base = task.evaluate(routes, audit=True)["net_benefit_U"]
            if abs(base-h["U"]) > 1e-6:
                raise ValueError("Archived parent score failed independent replay")
            delta = np.zeros(n+1)
            for route in routes:
                for a, x, b in zip((0,)+route, route, route[1:]+(0,)):
                    delta[x] = distance[a,x] + distance[x,b] - distance[a,b]
            rng = np.random.default_rng([165, idx, seed, at])
            anchors = rng.choice(customers, size=8, replace=False)
            srng = np.random.default_rng([165, idx, seed, at, 1])
            orders = [srng.permutation(customers) for _ in range(12)]
            groups = []
            for j, anchor in enumerate(anchors):
                ids = [int(anchor), *map(int, peers[anchor, :6])]
                candidate = evaluate_group(task, kernel, arrays, routes, ids, orders)
                groups.append(dict(group=j, distance_score=float(delta[ids].sum()), **candidate))
            parents.append(dict(seed=seed, cutoff_s=at, source_file=filename, elapsed_s=h["elapsed_s"],
                                origin=h["origin"], U=base, routes=routes, groups=groups))
    trial.write_result(target / f"{row['case']}.json.gz",
                       dict(case=row["case"], source=row["source"], mother=row["mother"], N=n,
                            index=idx, parents=parents, cpu=sorted(os.sched_getaffinity(0))))


def main():
    if sys.argv[1] == "block":
        core, offset, stride = map(int, sys.argv[2:5])
        target = HERE / sys.argv[5]
        os.sched_setaffinity(0, {core})
        rows = sorted((r for r in trial.panel() if r["N"] == 500), key=lambda r: r["case"])
        if len(rows) != 8:
            raise ValueError("Expected the original eight development mothers")
        for idx in range(offset, len(rows), stride):
            case_run(idx, rows[idx], target)
        return
    name, *cores = sys.argv[1:]
    target = HERE / name
    target.mkdir()
    def run(pair):
        i, core = pair
        with (target / f"block{i:02}.log").open("w") as stream:
            subprocess.run([sys.executable, "-B", str(Path(__file__).resolve()), "block", core, str(i),
                            str(len(cores)), name], stdout=stream, stderr=subprocess.STDOUT, check=True)
    with ThreadPoolExecutor(max_workers=len(cores)) as workers:
        list(workers.map(run, enumerate(cores)))


if __name__ == "__main__":
    main()
