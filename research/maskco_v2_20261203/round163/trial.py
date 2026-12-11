"""Run the from-instance three-arm construction comparison on CPU."""
from concurrent.futures import ThreadPoolExecutor
from contextlib import nullcontext
from copy import copy
import ctypes
import gzip
import json
import os
from pathlib import Path
from random import Random
import subprocess
import sys
from time import perf_counter

import numpy as np

HERE = Path(__file__).resolve().parent
PROJECT = HERE.parent.parent / "round142_round157/bundle"
V2 = PROJECT / "research/maskco_v2_20261203"
EXT = PROJECT / "C-VRP_Cold-chainVehicleRoutingProblem"
sys.path[:0] = [str(V2 / "round142"), str(V2 / "round153"), str(EXT / "scripts/static_profit")]
from construct import continuation_peers, economic, nearest, nearest_constructor
from convergence import Plateau
from native_size import ProjectionTask, replace, sized_evaluator
import v1_native

ARMS = ("nearest", "economic", "heatmap")
SCREEN_ARMS = ("screen_economic", "screen_heatmap", "screen_sparse")
CONTEXT_ARMS = ("screen_heatmap", "screen_visible")
ENGINE_ARMS = ("economic_step", "economic_batch")
PORTFOLIO_ARMS = ("economic", "portfolio_economic", "portfolio_heatmap")
TAIL_ARMS = ("tail_distance", "tail_heatmap")
EXCHANGE_ARMS = ("tail_distance", "tail_swap", "tail_swap_heatmap")
DUAL_ARMS = ("dual_economic", "dual_heatmap")
EXPAND_ARMS = ("economic", "distance18", "heatmap18")
REFERENCE_ARMS = ("v1", "current_v2", "ALNS+", "NDS-Econ", "PyVRP-HGS")
SEEDS = (73701, 73702)
RAW_FIELDS = ("case", "source", "mother", "N", "nodes", "config", "condition")
F64 = np.ctypeslib.ndpointer(dtype=np.float64, flags="C_CONTIGUOUS")
I32 = np.ctypeslib.ndpointer(dtype=np.int32, flags="C_CONTIGUOUS")
I64 = np.ctypeslib.ndpointer(dtype=np.int64, flags="C_CONTIGUOUS")


def panel():
    archived = json.loads((HERE.parent.parent / "external_scale01/panel.json").read_text())
    return [{key: row[key] for key in RAW_FIELDS} for row in archived]


def write_result(path, result):
    tmp = path.with_suffix(".tmp")
    with gzip.open(tmp, "wt", encoding="utf-8", compresslevel=2) as stream:
        json.dump(result, stream, allow_nan=False, separators=(",", ":"))
    tmp.replace(path)


def compile_kernels():
    base = (v1_native.ASSETS / "masked_repair.cpp").read_text()
    additions = "\n".join((HERE / name).read_text() for name in ("neighborhood.cpp", "regret.cpp", "descent.cpp", "exchange.cpp"))
    for n in (100, 500, 1000):
        filename = HERE / f"strict{n}.so"
        source = replace(base, [("constexpr int customers = 100;", f"constexpr int customers = {n};"),
                                ("101", "(customers + 1)")])
        subprocess.run(["g++", "-x", "c++", "-O3", "-std=c++17", "-fPIC", "-shared", "-",
                        "-o", str(filename)], input=source + "\n" + additions, text=True, check=True)


def search_kernel(n):
    native = ctypes.CDLL(str(HERE / f"strict{n}.so"))
    native.granular_step.argtypes = [F64, F64, F64, I32, ctypes.c_int, I32, I32,
                                    ctypes.c_double, I32, I64]
    native.granular_step.restype = None
    native.swap_reinsert.argtypes = native.granular_step.argtypes
    native.swap_reinsert.restype = None
    native.granular_descent.argtypes = [F64, F64, F64, I32, ctypes.c_int, I32, I32,
                                       ctypes.c_uint, ctypes.c_int, ctypes.c_double, I32, I64]
    native.granular_descent.restype = None
    native.repair_exact_cached.argtypes = [F64, F64, F64, I32, I32, ctypes.c_int, ctypes.c_bool,
                                         ctypes.c_double, I32, I64]
    native.repair_exact_cached.restype = ctypes.c_int
    return native


def packed(routes, n):
    sequence = []
    for route in routes:
        if route:
            if sequence:
                sequence.append(0)
            sequence.extend(route)
    out = np.full(2 * n + 1, -1, dtype=np.int32)
    out[:len(sequence)] = sequence
    return out


def unpacked(buffer):
    # The sentinel can be at the last position for the all-singleton fleet.
    items = buffer.tolist()
    end = items.index(-1)
    cuts = [-1, *[j for j in range(end) if items[j] == 0], end]
    return tuple(tuple(items[a + 1:b]) for a, b in zip(cuts, cuts[1:]))


def improve(task, distance, kernel, history, seed, started, cap, *, batch_moves=1, stall=None,
            tail_model=None, exchange=False):
    """Apply identical fixed economic neighborhoods and restarts to all three constructions."""
    end = started + cap
    n = task.row["N"]
    width = 16
    nodes = np.asarray(task.ins["nodes"], dtype=np.float64)
    config, model = task.c, task.model
    params = np.array([config["routing"]["speed_km_per_min"], model.rate, model.minimum, model.price,
                       config["money"]["distance_U_per_km"], model.cold, config["routing"]["capacity_kg"]])
    near = np.argsort(distance, axis=1, kind="stable")
    peers = np.array([row[(row != i) & (row != 0)][:width] for i, row in enumerate(near)], dtype=np.int32)
    supplement, extra = None, {}
    if tail_model is not None:
        supplement, extra = continuation_peers(task, distance, history[-1]["routes"], peers, tail_model, end - .5)
    rng = np.random.default_rng(seed)
    customers = np.arange(1, n + 1, dtype=np.int32)
    out = np.empty(2 * n + 1, np.int32)
    stats = np.zeros(2, np.int64)
    working = history[-1]["routes"]
    state = packed(working, n)
    queries = prices = kicks = passes = moves = extra_passes = exchange_moves = exchange_prices = 0
    while (left := end - perf_counter()) > 0.01:
        if stall is not None and stall.check(perf_counter() - started, history):
            break
        order = rng.permutation(customers)
        if batch_moves == 1:
            kernel.granular_step(nodes, distance, params, peers, width, order, state,
                                 min(0.25, left - 0.008), out, stats)
        else:
            kernel.granular_descent(nodes, distance, params, peers, width, order, state,
                                    int(rng.integers(2**32)), batch_moves, min(0.10, left - 0.008), out, stats)
        queries += int(stats[1])
        moves += int(stats[0])
        passes += 1
        stage = "granular"
        left = end - perf_counter()
        if not stats[0] and exchange and left > .01:
            kernel.swap_reinsert(nodes, distance, params, peers, width, order, state,
                                 min(.15, left - .008), out, stats)
            exchange_prices += int(stats[1])
            exchange_moves += int(stats[0])
            stage = "swap_reinsert"
        left = end - perf_counter()
        if not stats[0] and supplement is not None and left > .01:
            extra_operator = kernel.swap_reinsert if exchange else kernel.granular_step
            extra_operator(nodes, distance, params, supplement, width, order, state,
                           min(.15 if exchange else .25, left - .008), out, stats)
            queries += int(stats[1])
            moves += int(stats[0])
            extra_passes += 1
            stage = "heatmap_swap" if exchange else "heatmap_granular"
        if not stats[0]:
            # Fixed spatial removal followed by the cached strict regret rule.
            # The temporary fleet starts from the incumbent and has no ALNS state.
            anchor = int(rng.integers(1, n + 1))
            ids = [anchor, *map(int, peers[anchor, :int(rng.integers(3, 10))])]
            removed = set(ids)
            partial = [tuple(i for i in route if i not in removed) for route in history[-1]["routes"]]
            left = end - perf_counter()
            if left <= 0.01:
                break
            flag = kernel.repair_exact_cached(nodes, distance, params, packed(partial, n),
                                              np.asarray(ids, np.int32), len(ids), True,
                                              min(0.25, left - 0.008), out, stats)
            if flag < 0:
                raise ValueError("Strict repair did not return a feasible completion")
            if not flag:
                continue
            prices += int(stats[0])
            kicks += 1
            stage = "regret_restart"
        working = unpacked(out)
        score = task.evaluate(working)
        elapsed = perf_counter() - started
        if elapsed > cap or (stall is not None and stall.check(elapsed, history)):
            break
        if score["net_benefit_U"] > history[-1]["U"] + 1e-7:
            history.append(dict(routes=working, U=score["net_benefit_U"], elapsed_s=elapsed, origin=stage))
        state = out.copy()
    return dict(granular_passes=passes, granular_moves=moves, granular_queries=queries,
                restart_prices=prices, restarts=kicks, tail_heatmap_passes=extra_passes,
                exchange_moves=exchange_moves, exchange_prices=exchange_prices, **extra)


def replay(row, history, cap):
    fresh = ProjectionTask(row)
    last_u, last_t = -float("inf"), -float("inf")
    count = 0
    for event in history:
        value = fresh.evaluate(event["routes"], audit=True)["net_benefit_U"]
        t = event["elapsed_s"]
        if abs(event["U"] - value) > 1e-6 or not last_t <= t <= cap or not last_u < value:
            raise ValueError(f"Accepted trace failed independent replay for {row['case']}")
        count += len(event["routes"])
        last_t, last_u = t, value
    return dict(states=len(history), routes=count)


def solve(row, arm, seed, cap, kernel, model, *, search_enabled=True, batch_moves=None, adaptive=None):
    started = perf_counter()
    task = ProjectionTask(row)
    distance = np.asarray(task.ins["distance"], dtype=np.float64)
    portfolio = arm in PORTFOLIO_ARMS[1:]
    if arm == "nearest":
        routes, stats = nearest(task), {}
    else:
        options = dict(screened=portfolio or arm in SCREEN_ARMS + ENGINE_ARMS + CONTEXT_ARMS)
        if arm == "screen_sparse":
            options.update(width=25, protected=9)
        if arm == "screen_visible":
            options.update(visible_quota=25)
        if arm == "prefix_probe":
            options.update(probe=True)
        if arm in EXPAND_ARMS[1:]:
            options.update(priced=18, protected=12)
        learned = arm in ("heatmap", *SCREEN_ARMS[1:], "screen_visible", "dual_heatmap", "prefix_probe", "heatmap18")
        routes, stats = economic(task, distance, model if learned else None, **options)
    score = task.evaluate(routes)
    constructed = perf_counter() - started
    if constructed > cap:
        raise ValueError(f"{arm} did not construct a feasible fleet in {cap} s")
    history = [dict(routes=routes, U=score["net_benefit_U"], elapsed_s=constructed, origin="construct")]
    first_s, first_u = constructed, score["net_benefit_U"]
    if portfolio:
        options = dict(screened=True, time_band=60)
        second_model = model if arm == "portfolio_heatmap" else None
        if second_model is not None:
            options.update(width=25, protected=9)
        alternate, stats2 = economic(task, distance, second_model, **options)
        alternate_score = task.evaluate(alternate)
        constructed = perf_counter() - started
        if constructed > cap:
            raise ValueError(f"{arm} exceeded the wall clock during its second construction")
        if alternate_score["net_benefit_U"] > score["net_benefit_U"] + 1e-7:
            score = alternate_score
            history.append(dict(routes=alternate, U=score["net_benefit_U"], elapsed_s=constructed,
                                origin="second_construct"))
        for key in ("candidates", "feasible", "necessary_slots"):
            stats2[key] += stats[key]
        stats = dict(stats2, second_construct_U=alternate_score["net_benefit_U"],
                     used_second=len(history) == 2)
    if batch_moves is None:
        batch_moves = 32 if arm == "economic_batch" else 1
    stall = (Plateau(started, cap, row["N"] * adaptive["U_per_customer"], width=adaptive["window_s"],
                     minimum=adaptive["minimum_s"], consecutive=adaptive["consecutive"])
             if adaptive else None)
    dual = arm in DUAL_ARMS
    search = improve(task, distance, kernel, history, seed, started, 30 if dual else cap,
                     batch_moves=batch_moves, stall=stall) if search_enabled else {}
    restart_history = []
    if dual:
        second = nearest(task)
        second_score = task.evaluate(second)
        restart_history.append(dict(routes=second, U=second_score["net_benefit_U"],
                                    elapsed_s=perf_counter()-started, origin="nearest_restart"))
        more = improve(task, distance, kernel, restart_history, seed + 1000000, started, cap)
        search = {key: search[key] + more[key] for key in search}
        first_incumbent = history[-1]["U"]
        history.extend(e for e in restart_history if e["U"] > first_incumbent + 1e-7)
    wall = perf_counter() - started
    eligible = stall.stop_s if stall and stall.stop_s is not None else cap
    snapshots = {str(t): next((event["U"] for event in reversed(history) if event["elapsed_s"] <= t), None)
                 for t in (5, 10, 15, 30, 45, 60, 90, 120, 150, 180) if t <= eligible and search_enabled}
    score["independently_audited"] = True
    audit = replay(row, history, cap)
    if dual:
        audit["restart"] = replay(row, restart_history, cap)
    prefix_effects = stats.pop("prefix_effects", None)
    return dict(**{k: row[k] for k in ("case", "source", "mother", "N")}, arm=arm, seed=seed,
                core=list(os.sched_getaffinity(0)), cap_s=cap, wall_s=wall, construct_s=constructed,
                first_fleet_s=first_s, first_fleet_U=first_u,
                construct_score=score, construct_stats=stats, snapshots=snapshots, search=search,
                first_gain_s=history[1]["elapsed_s"] if len(history) > 1 else None, history=history,
                restart_history=restart_history, prefix_effects=prefix_effects,
                terminal_U=history[-1]["U"], terminal_score=task.evaluate(history[-1]["routes"], audit=True),
                audit=audit, convergence=stall.result() if stall else None)


def anytime_config():
    return json.loads((HERE / "adaptive.json").read_text(encoding="utf-8"))


def continue_tail(row, parent, arm, seed, kernel, model):
    started = perf_counter() - 45
    task = ProjectionTask(row)
    distance = np.asarray(task.ins["distance"], dtype=np.float64)
    history = list(parent["history"])
    baseline = history[-1]["U"]
    search = improve(task, distance, kernel, history, seed, started, 60,
                     tail_model=model if arm.endswith("heatmap") else None, exchange=arm in EXCHANGE_ARMS[1:])
    wall = perf_counter() - started
    audit = replay(row, history, 60)
    score = task.evaluate(history[-1]["routes"], audit=True)
    return dict(parent, arm=arm, seed=seed, cap_s=60, wall_s=wall, history=history,
                snapshots=dict(parent["snapshots"], **{"60": score["net_benefit_U"]}),
                terminal_U=score["net_benefit_U"], terminal_score=score, search=search,
                parent_U=baseline, tail_gain_U=score["net_benefit_U"] - baseline, audit=audit)


def blocks(mode):
    rows = panel()
    if mode.startswith("prefix"):
        return [(r, 73801) for r in rows]
    if mode.startswith("expand"):
        return [(r, 73821) for r in rows if r["N"] == 1000]
    if mode.startswith(("adaptcheck", "adaptive")):
        config = anytime_config()
        choices = [r for r in rows if r["N"] in (500, 1000)]
        if mode.startswith("adaptcheck"):
            choices = [r for r in choices if r["mother"] == "XLTW-Test-n1421"]
        return [(r, seed) for seed in config["seeds"] for r in choices]
    if mode.startswith(("smoke", "enginecheck")):
        return [(r, SEEDS[0]) for r in rows if r["mother"] in {"C1_10_1", "XLTW-Test-n1421"}]
    if mode.startswith("refcheck"):
        return [(r, 73711) for r in rows if r["mother"] == "XLTW-Test-n1421"]
    if mode.startswith(("screen", "context")):
        return [(r, SEEDS[0]) for r in rows]
    if mode.startswith("engine"):
        return [(r, 73721) for r in rows]
    if mode.startswith("portfolio"):
        return [(r, 73731) for r in rows]
    if mode.startswith("tail"):
        return [(r, 73741) for r in rows]
    if mode.startswith("exchange"):
        return [(r, 73761) for r in rows]
    if mode.startswith("reference"):
        return [(r, s) for s in (73711, 73712) for r in rows]
    if mode.startswith("candidate"):
        return [(r, s) for s in (73811, 73812) for r in rows]
    if mode.startswith("hundredrep"):
        return [(r, s) for s in (73791, 73792, 73793, 73794) for r in rows if r["N"] == 100]
    if mode.startswith("hundred"):
        return [(r, s) for s in (73771, 73772) for r in rows if r["N"] == 100]
    if mode.startswith("attribution"):
        return [(r, 73781) for r in rows if r["N"] in (500, 1000)]
    return [(r, seed) for seed in SEEDS for r in rows]


def arms_for(mode):
    if mode.startswith("candidate"):
        return ("economic_candidate", *REFERENCE_ARMS)
    if mode.startswith("expand"):
        return EXPAND_ARMS
    if mode.startswith("prefix"):
        return ("prefix_probe",)
    if mode.startswith("attribution"):
        return ("nearest", "economic", "ALNS+")
    if mode.startswith("hundredrep"):
        return ("economic", *DUAL_ARMS, "ALNS+")
    if mode.startswith("hundred"):
        return ("nearest", "economic", *DUAL_ARMS, *REFERENCE_ARMS)
    if mode.startswith("exchange"):
        return EXCHANGE_ARMS
    if mode.startswith("tail"):
        return TAIL_ARMS
    if mode.startswith("portfolio"):
        return PORTFOLIO_ARMS
    if mode.startswith("context"):
        return CONTEXT_ARMS
    if mode == "adaptcheck02":
        return ("v1", "current_v2")
    if mode == "adaptcheck03":
        return ("current_v2",)
    if mode.startswith(("adaptcheck", "adaptive")):
        return tuple(anytime_config()["arms"])
    if mode.startswith("engine"):
        return ENGINE_ARMS
    if mode.startswith("screen"):
        return SCREEN_ARMS
    if mode.startswith(("refcheck", "reference")):
        # Do not import the registered external adapters in the three-arm experiment.
        return ("economic", "heatmap", *REFERENCE_ARMS)
    return ARMS


def lane(mode, index):
    row, seed = blocks(mode)[index]
    n = row["N"]
    arms = arms_for(mode)
    setup_start = perf_counter()
    kernel = search_kernel(n)
    sized_evaluator(n)
    nearest_constructor(n)
    model, setup, context = None, {}, nullcontext
    if not mode.startswith("engine"):
        from profit_neural import predict

        fixed = copy(v1_native._ready())
        model, setup = fixed.model, fixed.setup
        scope = fixed.access.Scope("round163-development", frozenset({(0, "development", row["case"])}),
                                   frozenset({"initialize", "infer", "search"}))
        context = lambda: fixed.access.restricted_scope(scope)
        with context():
            sizes = (26, 51) if {"screen_sparse", "portfolio_heatmap"}.intersection(arms) else (51,)
            for width in sizes:
                predict(model, dict(features=np.zeros((1, width, 16), np.float32),
                        adjacency=np.zeros((1, width, width), np.float32), timestep=np.zeros(1, np.float32)))
    setup_s = perf_counter() - setup_start
    cap = 15 if mode.startswith(("smoke", "enginecheck")) else 60
    anytime = mode.startswith(("adaptcheck", "adaptive"))
    runs = [(a, "adaptive" if anytime else "fixed") for a in arms]
    if mode.startswith("adaptive"):
        runs += [(a, "fixed_long") for a in arms]
    config = anytime_config() if anytime else None
    candidate_arms = (ARMS + SCREEN_ARMS + ENGINE_ARMS + CONTEXT_ARMS + PORTFOLIO_ARMS + TAIL_ARMS +
                      EXCHANGE_ARMS + DUAL_ARMS + EXPAND_ARMS + ("prefix_probe", "economic_candidate"))
    if any(arm not in candidate_arms for arm in arms):
        import references
        tick = perf_counter()
        ready = references.warm(row)
        reference_setup_s = perf_counter() - tick
    if mode.startswith(("tail", "exchange")):
        parent = solve(row, "economic", seed, 45, kernel, None)
    for arm, policy in Random(73700 + index).sample(runs, len(runs)):
        convergence = config if policy == "adaptive" else None
        if anytime:
            cap = config["hard_cap_s"]
        if arm in TAIL_ARMS + EXCHANGE_ARMS:
            with context():
                result = continue_tail(row, parent, arm, seed, kernel, model)
            result.update(setup_s=setup_s, setup=setup)
        elif arm in candidate_arms:
            recipe = arm
            if arm == "economic_candidate":
                recipe = "dual_economic" if n == 100 else "economic"
            with context():
                result = solve(row, recipe, seed, cap, kernel, model,
                               search_enabled=not mode.startswith(("screen", "context", "prefix")), adaptive=convergence,
                               batch_moves=config["native_batch_moves"] if anytime else None)
            result.update(arm=arm, recipe=recipe, setup_s=setup_s, setup=setup)
        elif arm == "current_v2":
            tick = perf_counter()
            with references.four_neighbour(ready[-1]) as graph:
                graph_setup_s = perf_counter() - tick
                result = references.run(row, seed, arm, ready, graph=graph, cap=cap, adaptive=convergence)
            result.update(setup_s=reference_setup_s + graph_setup_s, graph_setup_s=graph_setup_s)
        else:
            result = references.run(row, seed, arm, ready, cap=cap, adaptive=convergence)
            result.update(setup_s=reference_setup_s)
        result.update(core=list(os.sched_getaffinity(0)), time_policy=policy)
        suffix = f"_{policy}" if anytime else ""
        write_result(HERE / mode / f"{row['case']}_{seed}_{arm}{suffix}.json.gz", result)
        print(row["case"], seed, arm, result["construct_s"], result["terminal_U"], flush=True)


def main():
    if sys.argv[1] == "lane":
        lane(sys.argv[2], int(sys.argv[3]))
        return
    mode, *args = sys.argv[1:]
    cpus = list(map(int, args))
    compile_kernels()
    out = HERE / mode
    out.mkdir()
    total = len(blocks(mode))

    def worker(slot):
        for i in range(slot, total, len(cpus)):
            with (out / f"block{i:02d}.log").open("x") as log:
                call = ["taskset", "-c", str(cpus[slot]), sys.executable, "-B", str(Path(__file__).resolve()),
                        "lane", mode, str(i)]
                result = subprocess.run(call, stdout=log, stderr=subprocess.STDOUT)
            if result.returncode:
                return result.returncode
        return 0

    with ThreadPoolExecutor(len(cpus)) as pool:
        codes = list(pool.map(worker, range(len(cpus))))
    policies = 2 if mode.startswith("adaptive") else 1
    if any(codes) or len(list(out.glob("*.json.gz"))) != total * len(arms_for(mode)) * policies:
        raise RuntimeError(f"Incomplete matched matrix: {codes}")


if __name__ == "__main__":
    main()
