"""P0-1: paired search objectives over one strict economic parent per instance."""
from argparse import ArgumentParser
from concurrent.futures import ThreadPoolExecutor
from functools import partial
import gzip
import importlib.util
import json
import os
from pathlib import Path
import subprocess
import sys
from time import perf_counter

import numpy as np

HERE = Path(__file__).resolve().parent
LINUX = os.name != "nt"
ROOT = HERE.parents[1]
WEIGHTS = {
    "A_FULL": (True, True),
    "B_NO_SPOILAGE": (False, True),
    "C_NO_COOLING": (True, False),
    "D_DISTANCE": (False, False),
}


def module(name, path):
    spec = importlib.util.spec_from_file_location(name, path)
    result = importlib.util.module_from_spec(spec)
    spec.loader.exec_module(result)
    return result


def runtime():
    if LINUX:
        sys.path.insert(0, str(ROOT / "round165_reference/main01"))
        import trial
        group = module("p01_spatial_restart", ROOT / "round165_route_online/main01/run.py")
    else:
        trial = module("p01_solver", ROOT / "round165/solve.py").trial
        group = module("p01_spatial_restart", ROOT / "round165/route_online/run.py")
    from native_size import ProjectionTask, specialize
    return trial, group.Choice, ProjectionTask, specialize


def bind(cpu):
    if LINUX:
        os.sched_setaffinity(0, {cpu})
    else:
        import psutil
        psutil.Process().cpu_affinity([cpu])


def write(path, value):
    temporary = path.with_suffix(".part")
    with gzip.open(temporary, "xt", encoding="utf-8", compresslevel=2) as dst:
        json.dump(value, dst, allow_nan=False, separators=(",", ":"))
    temporary.replace(path)


def read(path):
    open_file = gzip.open if path.suffix == ".gz" else open
    with open_file(path, "rt", encoding="utf-8") as src:
        return json.load(src)


def load_kernel(n, trial):
    import ctypes
    suffix = ".so" if LINUX else ".dll"
    lib = ctypes.CDLL(str(HERE / f"objective{n}{suffix}"))
    step = lib.granular_reuse
    repair = lib.repair_exact_cached
    step.argtypes = [trial.F64, trial.F64, trial.F64, trial.I32, ctypes.c_int,
                     trial.I32, trial.I32, ctypes.c_double, trial.I32, trial.I64]
    step.restype = None
    repair.argtypes = [trial.F64, trial.F64, trial.F64, trial.I32, trial.I32,
                       ctypes.c_int, ctypes.c_bool, ctypes.c_double, trial.I32, trial.I64]
    repair.restype = ctypes.c_int
    lib.p01_score_route.argtypes = [trial.F64, trial.F64, trial.F64, trial.I32, ctypes.c_int]
    lib.p01_score_route.restype = ctypes.c_double
    return lib


def coefficients(params, arm):
    spoilage, refrigeration = WEIGHTS[arm]
    result = np.append(params, float(spoilage))
    if not refrigeration:
        result[5] = 0
    return result


def search_utility(score, arm):
    spoilage, refrigeration = WEIGHTS[arm]
    value = score["net_benefit_U"]
    if not spoilage:
        value += score["quality_loss_value_U"]
    if not refrigeration:
        value += score["refrigeration_cost_U"]
    return value


def full_score(task, fleet):
    if len(fleet) > task.row["K"]:
        raise ValueError("Fleet exceeds the registered vehicle bound")
    score = task.evaluate(fleet, audit=True)
    score["transport_cost_U"] = score["distance_km"] * task.c["money"]["distance_U_per_km"]
    total = sum(score[key] for key in ("quality_loss_value_U", "refrigeration_cost_U", "transport_cost_U"))
    if abs(total - score["equivalent_loss_cost_U"]) > 1e-6:
        raise ValueError("Full-objective cost decomposition disagrees with the strict evaluator")
    return score


def make_parent(row, cpu, trial, task_type):
    trial.sized_evaluator(row["N"])
    started = perf_counter()
    task = task_type(row)
    distance = np.asarray(task.ins["distance"], dtype=np.float64)
    fleet, stats = trial.economic(task, distance)
    value = task.evaluate(fleet)
    elapsed = perf_counter() - started
    verified = full_score(task, fleet)
    if elapsed >= 60 or verified["net_benefit_U"] != value["net_benefit_U"]:
        raise ValueError(f"Common economic parent did not pass: {row['case']}")
    return dict(case=row["case"], mother=row["mother"], N=row["N"], cpu=cpu,
                construction_s=elapsed, routes=fleet, full=verified,
                candidates=stats["candidates"], feasible_candidates=stats["feasible"])


class Operators:
    def __init__(self, kernel):
        self.kernel = kernel
        self.local_s = 0.0
        self.repair_s = 0.0
        self.local_calls = 0
        self.repair_calls = 0

    def granular_step(self, *args):
        t = perf_counter()
        self.kernel.granular_reuse(*args)
        self.local_s += perf_counter() - t
        self.local_calls += 1

    def repair_exact_cached(self, *args):
        t = perf_counter()
        flag = self.kernel.repair_exact_cached(*args)
        self.repair_s += perf_counter() - t
        self.repair_calls += 1
        return flag


def search(row, cell, parent, task, distance, kernel, trial, choice_type, specialize, cpu, cap):
    arm = cell["arm"]
    operators = Operators(kernel)
    choice = choice_type("spatial18")
    charged = parent["construction_s"]
    if charged >= cap:
        raise ValueError(f"Budget for search is already exhausted: {row['case']}")
    score = partial(search_utility, arm=arm)
    modify = [
        ('    near = np.argsort(distance, axis=1, kind="stable")',
         '    params = coefficients(params)\n    near = np.argsort(distance, axis=1, kind="stable")'),
        ('            anchor = int(rng.integers(1, n + 1))\n            ids = [anchor, *map(int, peers[anchor, :int(rng.integers(3, 10))])]',
         '            ids = choose(rng, near, peers, distance, history[-1]["routes"])'),
        ('        score = task.evaluate(working)',
         '        score = task.evaluate(working)\n        active_U = active_value(score)'),
        ('if score["net_benefit_U"] > history[-1]["U"] + 1e-7:',
         'if active_U > history[-1]["U"] + 1e-7:'),
        ('U=score["net_benefit_U"], elapsed_s=elapsed, origin=stage',
         'U=active_U, full_U=score["net_benefit_U"], elapsed_s=elapsed, origin=stage'),
    ]
    improve = specialize(trial.improve, modify, dict(trial.improve.__globals__, choose=choice,
                         coefficients=partial(coefficients, arm=arm), active_value=score))
    fleet = tuple(map(tuple, parent["routes"]))
    parent_full = parent["full"]
    history = [dict(routes=fleet, U=score(parent_full), full_U=parent_full["net_benefit_U"],
                    elapsed_s=charged, origin="shared_construction")]
    task.route.cache_clear()
    mark = perf_counter()
    telemetry = improve(task, distance, operators, history, int(cell["seed"]), mark-charged, cap)
    search_s = perf_counter()-mark
    chosen = history[-1]
    task.route.cache_clear()
    audit_mark = perf_counter()
    end = full_score(task, chosen["routes"])
    audit_s = perf_counter()-audit_mark
    if (abs(score(end)-chosen["U"]) > 1e-6 or abs(end["net_benefit_U"]-chosen["full_U"]) > 1e-6
            or any(x["elapsed_s"] > cap for x in history)):
        raise ValueError(f"Accepted endpoint cannot be reproduced for {cell['cell_id']}")
    return dict(cell_id=cell["cell_id"], case=row["case"], mother=row["mother"], N=row["N"],
                seed=int(cell["seed"]), arm=arm, order=int(cell["order_in_block"]), cpu=cpu,
                status="FEASIBLE", cap_s=cap, charged_construction_s=charged, search_s=search_s,
                audit_s=audit_s, initial_U=parent_full["net_benefit_U"], initial_search_U=history[0]["U"],
                last_s=chosen["elapsed_s"], terminal_search_U=chosen["U"], terminal=end,
                routes=chosen["routes"], history=[{k:v for k,v in event.items() if k != "routes"} for event in history],
                search=dict(**telemetry, local_s=operators.local_s, repair_s=operators.repair_s,
                            local_calls=operators.local_calls, repair_calls=operators.repair_calls))


def qualify(rows, cpu, components):
    bind(cpu)
    trial, choice_type, task_type, specialize = components
    checks = []
    for n in (500, 1000):
        row = next(row for row in rows.values() if row["N"] == n)
        parent = make_parent(row, cpu, trial, task_type)
        task = task_type(row)
        distance = np.asarray(task.ins["distance"], dtype=np.float64)
        nodes = np.asarray(task.ins["nodes"], dtype=np.float64)
        model = task.model
        rate = task.c["money"]["distance_U_per_km"]
        baseline = np.array([task.c["routing"]["speed_km_per_min"], model.rate, model.minimum,
                             model.price, rate, model.cold, task.c["routing"]["capacity_kg"]])
        kernel = load_kernel(n, trial)
        if LINUX:
            import ctypes
            tag = "medium01" if n == 500 else "scales01"
            frozen = ctypes.CDLL(str(ROOT / "round165_kernel" / tag / f"strict{n}.so")).granular_reuse
            frozen.argtypes = kernel.granular_reuse.argtypes
            frozen.restype = None
            frozen_repair = trial.search_kernel(n).repair_exact_cached
        else:
            local = module("p01_original", ROOT / "round165/solve.py")
            frozen_ops = local.kernel(local.binary(n), True)
            frozen, frozen_repair = frozen_ops.granular_step, frozen_ops.repair_exact_cached

        fleet = tuple(map(tuple, parent["routes"]))
        check_routes = [*fleet, (1,)]
        for route in check_routes:
            merit = task.route(route)
            if not merit.feasible:
                raise ValueError("Qualification route was expected to be lawful")
            for arm in WEIGHTS:
                expected = search_utility(dict(net_benefit_U=merit.net_benefit,
                    quality_loss_value_U=merit.quality_loss_value, refrigeration_cost_U=merit.refrigeration_cost), arm)
                ids = np.asarray(route, dtype=np.int32)
                p = coefficients(baseline, arm)
                if abs(kernel.p01_score_route(nodes, distance, p, ids, len(ids))-expected) > 1e-7:
                    raise ValueError(f"Native route objective differs: {n}/{arm}")
                p[2] = (merit.min_quality + 1) / 2
                if np.isfinite(kernel.p01_score_route(nodes, distance, p, ids, len(ids))):
                    raise ValueError(f"Hard quality constraint was relaxed: {n}/{arm}")
        peers = np.argsort(distance, axis=1, kind="stable")
        peers = np.array([r[(r != i) & (r != 0)][:16] for i, r in enumerate(peers)], dtype=np.int32)
        order = np.random.default_rng(75101).permutation(np.arange(1, n+1, dtype=np.int32))
        a, b = (np.full(2*n+1, -1, dtype=np.int32) for _ in range(2))
        x, y = (np.zeros(2, dtype=np.int64) for _ in range(2))
        packed = trial.packed(fleet, n)
        frozen(nodes, distance, baseline, peers, 16, order, packed, 3., a, x)
        full = coefficients(baseline, "A_FULL")
        kernel.granular_reuse(nodes, distance, full, peers, 16, order, packed, 3., b, y)
        if not np.array_equal(x, y) or (x[0] and trial.unpacked(a) != trial.unpacked(b)):
            raise ValueError(f"Full objective changed the frozen local operator: {n}")
        removed = np.asarray(order[:18], dtype=np.int32)
        selected = set(map(int, removed))
        partial_fleet = trial.packed([tuple(i for i in r if i not in selected) for r in fleet], n)
        a.fill(-1)
        b.fill(-1)
        f = frozen_repair(nodes, distance, baseline, partial_fleet, removed, len(removed), True, 3., a, x)
        g = kernel.repair_exact_cached(nodes, distance, full, partial_fleet, removed, len(removed), True, 3., b, y)
        if f != 1 or g != 1 or x[0] != y[0] or trial.unpacked(a) != trial.unpacked(b):
            raise ValueError(f"Full objective changed the frozen repair operator: {n}")
        for arm in WEIGHTS:
            cell = dict(arm=arm, seed=75101, order_in_block=0, cell_id=f"qualification/{row['case']}/{arm}")
            tested = search(row, cell, parent, task, distance, kernel, trial, choice_type, specialize, cpu,
                            parent["construction_s"]+4)
            if tested["search"]["local_calls"] < 1:
                raise ValueError(f"No timed local search in qualification for {arm}/{n}")
        checks.append(dict(case=row["case"], customers=n, pricing_routes=len(check_routes),
                           hardness_checks=len(check_routes)*4,
                           frozen_local_agreement=True, frozen_cached_repair_agreement=True,
                           timed_arms=list(WEIGHTS)))
    (HERE / "qualification.json").write_text(json.dumps(dict(checks=checks, cpu=cpu)), encoding="utf-8")


def worker(stage, slot, inputs, rows, components):
    cpu = inputs["cores"][slot]
    bind(cpu)
    trial, choice_type, task_type, specialize = components
    if stage == "parents":
        for key in list(rows)[slot::len(inputs["cores"])]:
            write(HERE / "parents" / f"{key}.json.gz", make_parent(rows[key], cpu, trial, task_type))
        return
    kernels = {}
    for cells in inputs["blocks"][slot::len(inputs["cores"])]:
        row = rows[cells[0]["case_id"]]
        n = row["N"]
        trial.sized_evaluator(n)
        if n not in kernels:
            kernels[n] = load_kernel(n, trial)
        parent = read(HERE / "parents" / f"{row['case']}.json.gz")
        task = task_type(row)
        distance = np.asarray(task.ins["distance"], dtype=np.float64)
        for cell in cells:
            record = search(row, cell, parent, task, distance, kernels[n], trial, choice_type, specialize, cpu, 60)
            write(HERE / "cells" / f"{row['case']}_{cell['seed']}_{cell['arm']}.json.gz", record)
            print(row["case"], cell["seed"], cell["arm"], record["terminal"]["net_benefit_U"], flush=True)


def dispatch(stage, lanes):
    def child(slot):
        with (HERE / f"{stage}_{slot:02}.log").open("x", encoding="utf-8") as log:
            return subprocess.run([sys.executable, "-B", __file__, "--stage", stage, "--slot", str(slot)],
                                  stdout=log, stderr=subprocess.STDOUT).returncode
    with ThreadPoolExecutor(max_workers=lanes) as pool:
        codes = list(pool.map(child, range(lanes)))
    if any(codes):
        raise RuntimeError(f"{stage} lane failed: {codes}")


def main():
    parser = ArgumentParser(description=__doc__)
    parser.add_argument("--stage", choices=("parents", "cells"))
    parser.add_argument("--slot", type=int)
    parser.add_argument("--qualify-only", action="store_true")
    args = parser.parse_args()
    inputs = read(HERE/"inputs.json")
    rows = {r["case"]: r for r in read(HERE/"panel.json")}
    if args.stage:
        worker(args.stage, args.slot, inputs, rows, runtime())
        return
    qualification_rows = {r["case"]: r for r in read(HERE/"qualification_panel.json")}
    qualify(qualification_rows, inputs["cores"][0], runtime())
    if args.qualify_only:
        return
    (HERE/"parents").mkdir()
    (HERE/"cells").mkdir()
    dispatch("parents", min(len(rows), len(inputs["cores"])))
    dispatch("cells", len(inputs["cores"]))
    count = len(list((HERE/"cells").glob("*.json.gz")))
    if count != 456:
        raise ValueError(f"Expected 456 registered endpoints, obtained {count}")
    (HERE/"complete.json").write_text(json.dumps(dict(parents=len(rows), endpoints=count)),
                                     encoding="utf-8")


if __name__ == "__main__":
    main()
