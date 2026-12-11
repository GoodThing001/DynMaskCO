"""Run same-parent replay and fixed-time development comparisons."""
from concurrent.futures import ThreadPoolExecutor
import csv
import gzip
import json
import os
from pathlib import Path
from random import Random
import subprocess
import sys
from time import perf_counter, sleep
from types import SimpleNamespace

HERE = Path(__file__).resolve().parent
SEEDS = (73931, 73932)


def get_kernels(n, factors=False):
    import trial
    library = trial.search_kernel(n)
    library.granular_reuse.argtypes = library.granular_step.argtypes
    library.granular_reuse.restype = None
    cached = SimpleNamespace(granular_step=library.granular_reuse,
                             repair_exact_cached=library.repair_exact_cached)
    choices = {"original": library, "reuse": cached}
    if factors:
        for arm in ("buffers", "buffers_source", "buffers_skip"):
            op = getattr(library, f"granular_{arm}")
            op.argtypes = library.granular_step.argtypes
            op.restype = None
            choices[arm] = SimpleNamespace(granular_step=op)
    return choices


def equivalence(row, factors=False):
    import numpy as np
    import trial

    n = row["N"]
    kernels = get_kernels(n, factors)
    task = trial.ProjectionTask(row)
    nodes = np.asarray(task.ins["nodes"], np.float64)
    distance = np.asarray(task.ins["distance"], np.float64)
    c, m = task.c, task.model
    params = np.array([c["routing"]["speed_km_per_min"], m.rate, m.minimum, m.price,
                       c["money"]["distance_U_per_km"], m.cold, c["routing"]["capacity_kg"]])
    ranked = np.argsort(distance, axis=1, kind="stable")
    peers = np.array([a[(a != i) & (a != 0)][:16] for i,a in enumerate(ranked)], dtype=np.int32)
    archive = HERE.parent.parent / "round163_from_raw/candidate01/candidate01"
    with gzip.open(archive / f"{row['case']}_73811_economic_candidate.json.gz", "rt") as stream:
        trajectory = json.load(stream)["history"]
    rng = np.random.default_rng(73930)
    records = []
    for t in (0, 15, 45, 60):
        event = next((e for e in reversed(trajectory) if e["elapsed_s"] <= t), trajectory[0])
        parent = trial.packed(event["routes"], n)
        for rep in range(4):
            order = rng.permutation(np.arange(1, n+1, dtype=np.int32))
            reports, timing = {}, {}
            arms = list(kernels) if factors else ["reuse", "original"] if rep % 2 else ["original", "reuse"]
            if factors:
                Random(f"73933-{row['case']}-{t}-{rep}").shuffle(arms)
            for arm in arms:
                out = np.empty(2*n+1, np.int32)
                stats = np.zeros(2, np.int64)
                start = perf_counter()
                kernels[arm].granular_step(nodes, distance, params, peers, 16, order, parent, 5., out, stats)
                timing[arm] = perf_counter() - start
                if timing[arm] > 4.95:
                    raise RuntimeError("Single-step time limit bound the equivalence test")
                reports[arm] = (tuple(map(int, stats)), trial.unpacked(out) if stats[0] else ())
            if any(v != reports["original"] for v in reports.values()):
                raise ValueError(f"Strict moves differ for {row['case']} at {t}, repeat {rep}")
            (moved, trials), _ = reports["reuse"]
            records.append(dict(case=row["case"], N=n, source=row["source"], mother=row["mother"],
                                cutoff=t, parent_s=event["elapsed_s"], parent_U=event["U"],
                                rep=rep, moved=moved, trials=trials,
                                **{f"{a}_s":timing[a] for a in kernels}))
    return records


def open_rows(mode):
    import trial
    if mode == "factor01":
        return trial.panel()
    if mode.startswith("refs"):
        return open_rows("medium01") + open_rows("scales01")
    sizes = {500} if mode == "medium01" else {100, 1000}
    return [row for row in trial.panel() if row["N"] in sizes]


def lane(mode, index):
    import trial
    rows = open_rows(mode)
    row, seed = rows[index % len(rows)], SEEDS[index // len(rows)]
    if mode.startswith("refs"):
        tick = perf_counter()
        from profit_neural import predict
        import numpy as np
        frozen = trial.v1_native._ready()
        scope = frozen.access.Scope("round165-comparators", frozenset({(0, "development", row["case"])}),
                                    frozenset({"initialize", "infer", "search"}))
        with frozen.access.restricted_scope(scope):
            predict(frozen.model, dict(features=np.zeros((1,51,16), np.float32), adjacency=np.zeros((1,51,51), np.float32),
                                       timestep=np.zeros(1, np.float32)))
        import references
        ready = references.warm(row)
        setup = perf_counter() - tick
        controls = ["v1", "current_v2", "ALNS+", "NDS-Econ", "PyVRP-HGS"]
        for arm in Random(index + 73930).sample(controls, len(controls)):
            if arm == "current_v2":
                tick = perf_counter()
                with references.four_neighbour(ready[-1]) as graph:
                    graph_setup = perf_counter() - tick
                    result = references.run(row, seed, arm, ready, graph=graph)
                result["graph_setup_s"] = graph_setup
            else:
                result = references.run(row, seed, arm, ready)
            result.update(core=list(os.sched_getaffinity(0)), setup_s=setup, time_policy="fixed")
            trial.write_result(HERE / mode / f"{row['case']}_{seed}_{arm}.json.gz", result)
            print(row["case"], seed, arm, result["terminal_U"], flush=True)
        return
    kernels = get_kernels(row["N"])
    trial.sized_evaluator(row["N"])
    trial.nearest_constructor(row["N"])
    recipe = "dual_economic" if row["N"] == 100 else "economic"
    for arm in Random(index + 73930).sample(list(kernels), 2):
        result = trial.solve(row, recipe, seed, 60., kernels[arm], None)
        result.update(arm=arm, recipe=recipe)
        trial.write_result(HERE / mode / f"{row['case']}_{seed}_{arm}.json.gz", result)
        print(row["case"], seed, arm, result["terminal_U"], flush=True)


def run(mode, cpus):
    import trial
    from native_size import replace
    import v1_native

    rows = open_rows(mode)
    source = (v1_native.ASSETS / "masked_repair.cpp").read_text()
    modules = ("neighborhood.cpp", "regret.cpp", "descent.cpp", "exchange.cpp", "reuse.cpp")
    sizes = (100, 500, 1000) if mode in ("scales01", "factor01") else (500,) if mode == "medium01" else ()
    for n in sizes:
        base = replace(source, [("constexpr int customers = 100;", f"constexpr int customers = {n};"),
                                ("101", "(customers + 1)")])
        native = "\n".join([base, *((HERE / f).read_text() for f in modules)])
        if mode == "factor01":
            full = (HERE / "reuse.cpp").read_text()
            for name in ("buffers", "buffers_source", "buffers_skip"):
                variant = full.replace("void granular_reuse(", f"void granular_{name}(")
                if name != "buffers_source":
                    variant = replace(variant, [("removed_value = economy.value(removed);", ""),
                                                ("test(removed, removed_value);", "test(removed, economy.value(removed));")])
                if name != "buffers_skip":
                    variant = replace(variant, [("if (!std::isfinite(value)) return;", "")])
                native += "\n" + variant
        subprocess.run(["g++", "-x", "c++", "-O3", "-std=c++17", "-fPIC", "-shared", "-",
                        "-o", str(HERE / f"strict{n}.so")], input=native, text=True, check=True)
    output = HERE / mode
    output.mkdir()
    if mode.startswith("refs"):
        import psutil
        lanes = json.loads((HERE / "lanes.json").read_text())
        siblings = {r["cpu"]:r["siblings"] for r in lanes}
        cli_cpu = min(lanes, key=lambda r:r["max_sibling_load"])["cpu"]
    if not mode.startswith("refs"):
        with (output / "equivalence.csv").open("x", newline="") as f:
            writer = None
            for row in rows:
                values = equivalence(row, factors=mode == "factor01")
                if writer is None:
                    writer = csv.DictWriter(f, list(values[0]))
                    writer.writeheader()
                writer.writerows(values)
                f.flush()
        print(f"Matched parent moves for {len(rows)} projected instances.", flush=True)
    if mode == "factor01":
        return
    def worker(slot):
        cpu = cpus[slot]
        def wait_for_core():
            while True:
                load = psutil.cpu_percent(interval=2, percpu=True)
                if max(load[i] for i in siblings[cpu]) < 40:
                    return
                sleep(20)
        indices = list(range(slot, len(rows)*len(SEEDS), len(cpus)))
        if mode.startswith("refs"):
            indices.sort(key=lambda i: (rows[i % len(rows)]["N"] != 500, -rows[i % len(rows)]["N"], i))
            if cpu == cli_cpu and mode == "refs01":
                wait_for_core()
                cli = HERE.parent / "scales01/solve_instance.py"
                panel = HERE.parent.parent / "external_scale01/panel.json"
                subprocess.run(["taskset", "-c", str(cpu), sys.executable, "-B", str(cli),
                                str(panel), str(HERE / "single_instance.json.gz"),
                                "--case", "C1_10_1_p500", "--seed", "73941"], check=True)
        for index in indices:
            if mode.startswith("refs"):
                wait_for_core()
            cmd = ["taskset", "-c", str(cpu), sys.executable, "-B", str(HERE / "run.py"), "lane", mode, str(index)]
            with (output / f"block{index:03d}.log").open("x") as stream:
                subprocess.run(cmd, stdout=stream, stderr=subprocess.STDOUT, check=True)
    with ThreadPoolExecutor(len(cpus)) as pool:
        list(pool.map(worker, range(len(cpus))))
    arms = 5 if mode.startswith("refs") else 2
    if len(list(output.glob("*.json.gz"))) != len(rows) * len(SEEDS) * arms:
        raise RuntimeError("Incomplete paired comparison")


if __name__ == "__main__":
    if sys.argv[1] == "lane":
        lane(sys.argv[2], int(sys.argv[3]))
    else:
        run(sys.argv[1], list(map(int, sys.argv[2:])))
