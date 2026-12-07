"""Collect the fixed distance-repair labels on pinned Linux workers."""

import argparse
from concurrent.futures import ThreadPoolExecutor
import json
import os
from pathlib import Path
import subprocess
import sys
from time import perf_counter

import numpy as np

HERE = Path(__file__).resolve().parent
PROJECT = Path("/home/hzeng/project/MASKCO-Main")
EPS = 1e-6
sys.path[:0] = [str(HERE / "frozen_solver"), str(PROJECT / "_maskco_cross_dataset_20261119")]


def read(path):
    return json.loads(path.read_text(encoding="utf-8"))


def write(path, data):
    temporary = path.with_suffix(".tmp")
    temporary.write_text(json.dumps(data, allow_nan=False) + "\n", encoding="utf-8")
    temporary.replace(path)


def preflight(library, split_fn, block_split, pool, plan, inputs):
    checks, buffers = {}, {}
    for parent_id, parent in plan["parents"].items():
        task = inputs[parent["case"]]
        args = tuple(np.ascontiguousarray(task[key], dtype=np.float64) for key in ("nodes", "distance", "params"))
        initial = pool.pack(parent["parent_routes"])
        routes = pool.unpack(initial)
        if routes != tuple(map(tuple, parent["parent_routes"])):
            raise ValueError(f"Native parent route representation differs for {parent_id}")
        values = [library.route_score(*args, np.asarray(route, np.int32), len(route)) for route in routes]
        discrepancy = max(abs(v - ref) for v, ref in zip(values, parent["parent_route_values"]))
        score, _, count = block_split.split(split_fn, args, tuple(n for route in routes for n in route))
        if discrepancy > EPS or abs(score - parent["reference_U"]) > EPS:
            raise ValueError(f"Native preflight disagrees with original exact scoring for {parent_id}")
        checks[parent_id] = {"route_max_error_U": discrepancy, "native_reference_U": score,
                             "route_prices_checked": len(values), "reference_split_route_calls": count}
        buffers[parent_id] = args, initial, np.ascontiguousarray(-args[1])
    return checks, buffers


def label(parent, buffer, library, split_fn, block_split, pool, seconds, temperature):
    args, initial, heat = buffer
    rows = []
    for pool_index, stream_index in parent["execution_order"]:
        members = np.asarray(parent["masks"][pool_index]["customers"], dtype=np.int32)
        repair_seed = parent["repair_seeds"][stream_index]
        current, best = initial.copy(), initial.copy()
        stats = np.zeros(3, dtype=np.int64)
        start = perf_counter()
        library.repair_batch(*args, heat, members, len(members), current, best, repair_seed, seconds,
                             temperature, 0, 0, 0, stats)
        repair_s = perf_counter() - start
        repaired = pool.unpack(best)
        order = tuple(n for r in repaired for n in r)
        if sorted(order) != list(range(1, 101)) or not stats[0]:
            raise ValueError("Native batch did not execute or failed customer coverage")
        start = perf_counter()
        score, routes, calls = block_split.split(split_fn, args, order)
        split_s = perf_counter() - start
        rows.append({"pool_index": pool_index, "stream_index": stream_index, "repair_seed": repair_seed,
                     "repair_s": repair_s, "split_s": split_s, "repair_iterations": int(stats[0]),
                     "repair_improvements": int(stats[1]), "repair_route_calls": int(stats[2]), "split_route_calls": calls,
                     "native_repair_routes": repaired, "routes": routes, "split_U": score})
    return rows


def worker(index):
    import block_split
    import pool_search as pool

    cpus = read(HERE / "dispatch.json")["cpus"]
    cpu = cpus[index]
    if os.sched_getaffinity(0) != {cpu}:
        raise ValueError("Worker must stay on the allocated logical core")
    plan, inputs = read(HERE / "plan.json"), read(HERE / "inputs.json")
    began = perf_counter()
    library, split_fn = pool.library(), block_split.library()
    setup_s = perf_counter() - began
    parents = {parent_id: plan["parents"][parent_id] for parent_id in list(plan["parents"])[index::len(cpus)]}
    checks, buffers = preflight(library, split_fn, block_split, pool, {"parents": parents}, inputs)
    for parent_id, parent in parents.items():
        rows = label(parent, buffers[parent_id], library, split_fn, block_split, pool, plan["seconds"], plan["temperature"])
        write(HERE / "native" / f"{parent_id}.json", {"parent_id": parent_id, "cpu": cpu, **checks[parent_id], "rows": rows})
        print(parent_id, len(rows), flush=True)
    write(HERE / f"worker{index}_complete.json", {"cpu": cpu, "compile_and_load_s": setup_s})


def call_worker(index, cpu):
    cmd = ["taskset", "-c", str(cpu), sys.executable, "-B", str(Path(__file__).resolve()), "--worker", str(index)]
    with (HERE / f"worker{index}.log").open("w", encoding="utf-8") as log:
        subprocess.run(cmd, stdout=log, stderr=subprocess.STDOUT, check=True)


def batch():
    cpus = read(HERE / "dispatch.json")["cpus"]
    (HERE / "native").mkdir(exist_ok=False)
    started = perf_counter()
    write(HERE / "state.json", {"state": "RUNNING", "pid": os.getpid(), "cpus": cpus})
    try:
        with ThreadPoolExecutor(max_workers=len(cpus)) as executor:
            tasks = [executor.submit(call_worker, index, cpu) for index, cpu in enumerate(cpus)]
            for task in tasks:
                task.result()
        parents = len(list((HERE / "native").glob("*.json")))
        if parents != 30:
            raise ValueError("Incomplete frozen-parent dataset")
    except Exception:
        write(HERE / "state.json", {"state": "FAILED", "elapsed_s": perf_counter() - started})
        raise
    write(HERE / "state.json", {"state": "COMPLETE", "parents": parents, "elapsed_s": perf_counter() - started})


if __name__ == "__main__":
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument("--worker", type=int)
    args = parser.parse_args()
    if args.worker is None:
        batch()
    else:
        worker(args.worker)
