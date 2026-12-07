"""Collect extra-seed native regret traces using the qualified Round33 libraries."""

import argparse
from contextlib import redirect_stdout
import ctypes
import io
import json
from pathlib import Path
import sys
from time import perf_counter
from unittest.mock import patch

import numpy as np
import psutil

HERE = Path(__file__).resolve().parent
ROOT = HERE.parent
ROUND33 = ROOT / "round33"
sys.path.insert(0, str(ROUND33))
import collect_data
from collect_data import EPS, local_task, read, write
from collect_native import F64, I32, I64, pack, unpack

SEED = 72364
PARENT_SEEDS = (72318, 72320)
MODES = ("regret",)


def prepare(output):
    task_type, _ = local_task()
    study = read(ROOT / "round15/bundle02/development_inputs.json")
    cases = study["cases"]
    if read(ROOT / "round15/local_audit01.json")["status"] != "PASS" or study["confirmation_days_used"] or len(cases) != 10:
        raise ValueError("Expected the ten independently audited development days")
    pools, inputs = {}, {}
    ids = np.arange(1, 101)
    for case_num, (case, source) in enumerate(sorted(cases.items())):
        task = task_type(case)
        identity = task.identity()
        if source["identity"] != identity or source["source_node_ids"] != list(task.source_node_ids):
            raise ValueError("Original development source identity differs")
        distances = np.asarray(task.ins["distance"])
        model, config = task.model, task.c
        inputs[case] = {"nodes": np.asarray(task.ins["nodes"]).tolist(), "distance": distances.tolist(),
                        "params": [config["routing"]["speed_km_per_min"], model.rate, model.minimum, model.price,
                                   config["money"]["distance_U_per_km"], model.cold, config["routing"]["capacity_kg"]]}
        for seed in PARENT_SEEDS:
            path = ROOT / f"round15/batch_return01/matched90/{case}_{seed}/alns60.json"
            raw = read(path)
            phase = raw["phase_one"]
            if raw["seed"] != seed or raw["case"] != case or phase["task"] != identity or (
                phase["failure"] or not phase["selected_incumbent_in_budget"]
            ):
                raise ValueError("Expected the qualifying pure ALNS history")
            for cutoff in (10, 45):
                event_index, event = max(
                    ((i, row) for i, row in enumerate(phase["history"]) if row["global_elapsed_s"] <= cutoff),
                    key=lambda item: (item[1]["global_elapsed_s"], item[0]))
                routes = tuple(map(tuple, event["routes"]))
                score = task.evaluate(routes, audit=True)
                if not event["score"]["independently_audited"] or not score["independently_audited"] or (
                    abs(event["score"]["net_benefit_U"] - score["net_benefit_U"]) > EPS
                ):
                    raise ValueError("ALNS parent differs from its saved strict value")
                keys = [SEED, case_num, seed, cutoff]
                rng = np.random.default_rng(keys)
                ties, known = rng.permutation(100), set()
                for node in rng.permutation(ids):
                    anchor = int(node)
                    near = ids[np.lexsort((ties, distances[anchor, ids]))]
                    customers = tuple(sorted(map(int, [anchor, *near[near != anchor][:39]])))
                    if customers in known:
                        continue
                    pool_index = len(known)
                    known.add(customers)
                    pool_id = f"{case}_{seed}_{cutoff}_{pool_index}"
                    repair_seed = int(np.random.default_rng([*keys, pool_index, 19]).integers(2**32))
                    focal = np.random.default_rng([*keys, pool_index, 83]).integers(2**30, size=3).tolist()
                    pools[pool_id] = {"pool_id": pool_id, "case": case, "day": source["day"], "country": source["country"],
                        "seed": seed, "cutoff_s": cutoff, "pool_index": pool_index, "identity": identity,
                        "parent_routes": routes, "parent_U": score["net_benefit_U"],
                        "parent_route_values": [task.route(route).net_benefit for route in routes],
                        "customers": customers, "original_customer_ids": [task.source_node_ids[n] for n in customers],
                        "source_parent": path.relative_to(ROOT).as_posix(), "source_event_index": event_index,
                        "source_event_elapsed_s": event["global_elapsed_s"], "anchor": anchor,
                        "repair_seed": repair_seed, "regret_focal_indices": focal}
                    if len(known) == 2:
                        break
    if len(pools) != 80:
        raise ValueError("The registered extra-seed pool support is incomplete")
    write(output / "manifest.json", {"scope": "development", "acquisition_seed": SEED, "pools": pools})
    write(output / "inputs.json", inputs)
    return pools, inputs


def acquire(output, pools, inputs, cpu):
    build = ROUND33 / "collect_data01/native_build"
    original, kernel = [ctypes.CDLL(str(build / f"{name}.dll")) for name in ("original", "instrumented")]
    original.repair_batch.argtypes = [F64, F64, F64, F64, I32, ctypes.c_int, I32, I32, ctypes.c_uint,
                                      ctypes.c_double, ctypes.c_double, ctypes.c_int, ctypes.c_int, ctypes.c_int, I64]
    original.repair_batch.restype = None
    kernel.collect_repair.argtypes = [F64, F64, F64, F64, I32, I32, ctypes.c_uint, ctypes.c_int,
                                     I32, I32, I32, I32, I64]
    kernel.collect_repair.restype = ctypes.c_char_p
    kernel.route_score.argtypes = [F64, F64, F64, I32, ctypes.c_int]
    kernel.route_score.restype = ctypes.c_double
    arrays = {case: tuple(np.ascontiguousarray(item[k], dtype=np.float64) for k in ("nodes", "distance", "params"))
              for case, item in inputs.items()}
    heats = {case: np.ascontiguousarray(-args[1]) for case, args in arrays.items()}
    traces = []
    started = perf_counter()
    for pool_id, pool in pools.items():
        args, heat = arrays[pool["case"]], heats[pool["case"]]
        group = np.asarray(pool["customers"], dtype=np.int32)
        initial = pack(pool["parent_routes"])
        focal = np.asarray(pool["regret_focal_indices"], dtype=np.int32)
        current, best, rebuilt = (np.full(201, -1, dtype=np.int32) for _ in range(3))
        stats = np.zeros(3, dtype=np.int64)
        contexts = json.loads(kernel.collect_repair(*args, heat, group, initial, pool["repair_seed"], 1,
                                                    focal, current, best, rebuilt, stats))
        if len(contexts) != 3:
            raise ValueError(f"Did not observe the registered regret reconstruction for {pool_id}")
        if not traces:
            plain, plain_best = initial.copy(), initial.copy()
            original_stats = np.zeros_like(stats)
            original.repair_batch(*args, heat, group, len(group), plain, plain_best, pool["repair_seed"],
                                  20., 1.5, 0, 1, int(stats[0]), original_stats)
            if unpack(plain) != unpack(current) or unpack(plain_best) != unpack(best) or not np.array_equal(stats, original_stats):
                raise ValueError("Instrumented regret trace differs from the original compiled repair")
        routes = unpack(rebuilt)
        value = sum(kernel.route_score(*args, np.asarray(r, np.int32), len(r)) for r in routes)
        traces.append({"pool_id": pool_id, "mode": "regret", "draws": int(stats[0]), "native_route_calls": int(stats[2]),
                       "contexts": contexts, "reconstructed_routes": routes, "reconstructed_U": value})
    write(output / "native.json", {"cpu": cpu, "platform": sys.platform, "compile_s": 0.0,
                                   "library_source": "round33/collect_data01/native_build",
                                   "original_kernel_parity_checks": 1, "trace_s": perf_counter() - started,
                                   "trajectories": traces})


def audit(output, pools):
    def write_receipt(path, receipt):
        if receipt["trajectories"] != 80 or receipt["contexts"] != 240:
            raise ValueError("Expected all eighty native regret trajectories and their three contexts")
        contexts = [json.loads(line) for line in (output / "contexts.jsonl").read_text(encoding="utf-8").splitlines()]
        competing = sum(len(row["pending"]) > 1 for row in contexts)
        if competing != 160:
            raise ValueError("Expected first and middle context to have remaining regret competition")
        write(path, dict(receipt, parent_audits=len({(p["case"], p["seed"], p["cutoff_s"]) for p in pools.values()}),
                         pools=len(pools), competing_contexts=competing, acquisition_seed=SEED))

    with patch.object(collect_data, "MODES", MODES), patch.object(collect_data, "write", write_receipt), redirect_stdout(io.StringIO()):
        collect_data.audit(output)


if __name__ == "__main__":
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument("--output", type=Path, required=True)
    parser.add_argument("--cpu", type=int, default=7)
    opts = parser.parse_args()
    psutil.Process().cpu_affinity([opts.cpu])
    opts.output.mkdir(parents=True, exist_ok=False)
    pools, inputs = prepare(opts.output)
    acquire(opts.output, pools, inputs, opts.cpu)
    audit(opts.output, pools)
    print(read(opts.output / "summary.json"))
