"""Run final MASKCO and the registered strong external methods on the same cores."""
import argparse
from concurrent.futures import ThreadPoolExecutor
import ctypes
import importlib.util
import json
import os
from pathlib import Path
from random import Random
import subprocess
import sys
from types import SimpleNamespace
from unittest.mock import patch


HERE = Path(__file__).resolve().parent
RUNTIME = HERE.parent
REFERENCES = RUNTIME / "round165_reference/main01"
ARMS = ("MASKCO_V2", "ALNS_cached", "ALNS_plus", "NDS_Econ", "PyVRP_HGS", "OR_Tools_economic")
SEED = 74701


def load(name, path):
    spec = importlib.util.spec_from_file_location(name, path)
    result = importlib.util.module_from_spec(spec)
    spec.loader.exec_module(result)
    return result


def cases(pilot):
    with (HERE / "panel.json").open(encoding="utf-8") as f:
        rows = json.load(f)
    if pilot:
        return [next(r for r in rows if r["group"] == "XLTW" and r["N"] == n) for n in (100, 500, 1000)]
    Random(SEED).shuffle(rows)
    return rows


def run_block(row, core, out, cap, policy):
    import numpy as np
    import references
    import trial
    import v2_arms
    from native_size import ProjectionTask

    strong = load("cached_reference", REFERENCES / "run.py")
    combined = load("combined", RUNTIME / "round165_combined/main01/recipe.py")
    or_ref = load("economic_or", HERE / "economic_or.py")
    n = row["N"]
    normal = trial.search_kernel(n)
    trial.sized_evaluator(n)
    trial.nearest_constructor(n)
    directory = "medium01" if n == 500 else "scales01"
    dynamic = ctypes.CDLL(str(RUNTIME / f"round165_kernel/{directory}/strict{n}.so"))
    fast_step = dynamic.granular_reuse
    fast_step.argtypes, fast_step.restype = normal.granular_step.argtypes, None
    reused = SimpleNamespace(granular_step=fast_step, repair_exact_cached=normal.repair_exact_cached)
    task = ProjectionTask(row)
    certificate = []
    if row["group"] == "Solomon":
        certificate = [i for i in range(1, n + 1) if not task.route((i,)).feasible]
    raw = {key: row[key] for key in trial.RAW_FIELDS}
    ready = (None, None, policy, None)
    arm_order = list(ARMS)
    Random(SEED + sum((i + 1) * ord(c) for i, c in enumerate(row["case"]))).shuffle(arm_order)
    for order, arm in enumerate(arm_order):
        # The registered hundred-customer dual restart has a fixed 30 s first phase.
        arm_cap = 60 if n == 100 and arm == "MASKCO_V2" else cap
        if certificate:
            record = dict(history=[], wall_s=0, terminal_U=None, certificate_customers=certificate)
        elif arm == "MASKCO_V2":
            if n == 100:
                record = trial.solve(raw, "dual_economic", SEED, arm_cap, reused, None)
            else:
                with patch.object(combined, "operators", return_value=(fast_step, normal.repair_exact_cached)):
                    record = combined.solve(raw, "reuse_spatial18", SEED, cap=cap)
        elif arm == "ALNS_cached":
            cache = strong.ExactRepair(normal)
            search = v2_arms.core.staged.jit_alns.profit_search
            with patch.object(search, "repair", cache):
                record = references.run(row, SEED, "ALNS+", ready, cap=cap)
            record["search"].update(cache_calls=cache.calls, cache_prices=cache.prices)
        elif arm == "OR_Tools_economic":
            record = or_ref.ortools_run(row, cap, seed=SEED, cold_on_warm_rejection=True)
        else:
            name = {"ALNS_plus": "ALNS+", "NDS_Econ": "NDS-Econ", "PyVRP_HGS": "PyVRP-HGS"}[arm]
            record = references.run(row, SEED, name, ready, cap=cap)

        history = [r for r in record["history"] if r["elapsed_s"] <= arm_cap]
        status = "CERTIFIED_INFEASIBLE" if certificate else "FEASIBLE" if history else "NO_FEASIBLE_INCUMBENT"
        record.update(history=history, terminal_U=history[-1]["U"] if history else None, status=status,
                      case=row["case"], source=row["source"], mother=row["mother"], N=n, group=row["group"],
                      family=row.get("family"), arm=arm, seed=SEED, cpu=core, order=order, budget_s=arm_cap)
        if history:
            record["audit"] = trial.replay(row, history, arm_cap)
            terminal = history[-1]
            record["terminal_score"] = task.evaluate(terminal["routes"], audit=True)
            routes = [task.route(tuple(route)) for route in terminal["routes"]]
            stops = [s for route in routes for s in route.stops]
            weight = np.asarray([row["nodes"][s["customer"]][3] for s in stops])
            quality = np.asarray([s["quality"] for s in stops])
            km = sum(r.distance for r in routes)
            record["route_metrics"] = dict(
                km=km, vehicles=len(routes), weighted_quality=float(np.average(quality, weights=weight)),
                min_quality=float(quality.min()), p05_quality=float(np.quantile(quality, .05)),
                waiting_min=sum(s["wait"] for s in stops), drive_min=km / task.c["routing"]["speed_km_per_min"],
                route_min=sum(r.returned-r.departure for r in routes),
                mean_load=weight.sum()/(len(routes)*task.c["routing"]["capacity_kg"]))
        trial.write_result(out / f"{row['case']}_{arm}.json.gz", record)
        print(row["group"], row["case"], arm, status, record["terminal_U"], flush=True)


def lane(rows, core, output, cap):
    os.sched_setaffinity(0, {core})
    sys.path.insert(0, str(REFERENCES))
    import trial  # Registers the original bundle's evaluation and constructor paths.
    import references
    import v2_arms

    torch = references.external.torch
    torch.set_num_threads(1)
    torch.set_num_interop_threads(1)
    v2_arms.load_pinned_alns()
    policy = references.external.scaled_policy()
    for row in rows:
        run_block(row, core, output, cap, policy)


def main():
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument("mode", choices=("qualification", "run01"))
    parser.add_argument("cores", nargs="+", type=int)
    parser.add_argument("--lane", type=int)
    args = parser.parse_args()
    pilot = args.mode == "qualification"
    cap = 12 if pilot else 60
    rows = cases(pilot)
    out = HERE / args.mode
    if args.lane is not None:
        lane(rows[args.lane::len(args.cores)], args.cores[args.lane], out, cap)
        return
    out.mkdir()

    def launch(i):
        with (out / f"lane{i}.log").open("x", encoding="utf-8") as stream:
            p = subprocess.run([sys.executable, "-B", __file__, args.mode, *map(str, args.cores), "--lane", str(i)],
                               stdout=stream, stderr=subprocess.STDOUT)
        return p.returncode

    with ThreadPoolExecutor(len(args.cores)) as executor:
        statuses = list(executor.map(launch, range(len(args.cores))))
    cells = len(list(out.glob("*.json.gz")))
    expected = len(rows) * len(ARMS)
    success = not any(statuses) and cells == expected
    (out / "receipt.json").write_text(json.dumps(dict(success=success, cases=len(rows), cells=cells,
                                                       expected=expected, statuses=statuses, cores=args.cores)))
    raise SystemExit(0 if success else 1)


if __name__ == "__main__":
    main()
