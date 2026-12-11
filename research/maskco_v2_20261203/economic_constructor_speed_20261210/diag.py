"""Time the complete nearest opening of each historical five-second miss."""
from concurrent.futures import ThreadPoolExecutor
import gzip
import json
import os
from pathlib import Path
import subprocess
import sys
from time import perf_counter

HERE = Path(__file__).resolve().parent
ROOT = HERE.parents[1]
CAP = 5


def measure(row, miss, cpu):
    sys.path.insert(0, str(ROOT / "round165_reference/main01"))
    import trial
    from native_size import ProjectionTask

    trial.sized_evaluator(row["N"])
    trial.nearest_constructor(row["N"])
    clock_overrun_stage = None
    route_s = solution_s = 0.0
    route_calls = solution_route_calls = 0
    in_solution = False
    started = perf_counter()
    task = ProjectionTask(row)
    model_end = perf_counter()
    price = task.model.route
    check = task.model.solution

    def timed_route(*args, **kwargs):
        nonlocal route_s, solution_s, route_calls, solution_route_calls, clock_overrun_stage
        before = perf_counter()
        if clock_overrun_stage is None and model_end - started < CAP <= before - started:
            clock_overrun_stage = "nearest_witness_check" if in_solution else "nearest_ordering"
        result = price(*args, **kwargs)
        after = perf_counter()
        if in_solution:
            solution_s += after - before
            solution_route_calls += 1
        else:
            route_s += after - before
            route_calls += 1
        if clock_overrun_stage is None and before - started < CAP <= after - started:
            clock_overrun_stage = "nearest_witness_check" if in_solution else "nearest_route_pricing"
        return result

    def timed_solution(*args, **kwargs):
        nonlocal in_solution
        in_solution = True
        try:
            return check(*args, **kwargs)
        finally:
            in_solution = False

    if model_end - started >= CAP:
        clock_overrun_stage = "modeling"
    task.model.route = timed_route
    task.model.solution = timed_solution
    fleet = trial.nearest(task)
    nearest_end = perf_counter()
    task.model.route = price
    task.model.solution = check
    if len(fleet) > row["K"]:
        raise ValueError(f"Nearest replay exceeds the archived vehicle limit for {row['case']}")
    score = task.evaluate(fleet, audit=True)
    audit_end = perf_counter()
    if clock_overrun_stage is None:
        if nearest_end - started >= CAP:
            clock_overrun_stage = "nearest_ordering"
        elif audit_end - started >= CAP:
            clock_overrun_stage = "independent_fleet_audit"
        else:
            clock_overrun_stage = "nearest_opening_delivered"
    return dict(case=row["case"], mother=row["mother"], seed=miss["seed"], historical_cpu=miss["cpu"],
                historical_wall_s=miss["wall_s"], historical_constructor_cutoff=miss["cutoff"], replay_cpu=cpu,
                model_s=model_end-started, nearest_s=nearest_end-model_end, nearest_route_pricing_s=route_s,
                nearest_witness_route_check_s=solution_s, route_calls=route_calls,
                witness_route_calls=solution_route_calls, strict_fleet_audit_s=audit_end-nearest_end,
                nearest_sort_and_bookkeeping_s=nearest_end-model_end-route_s-solution_s,
                first_s=audit_end-started, stage_at_5=clock_overrun_stage,
                first_U=score["net_benefit_U"], vehicles=len(fleet), K=row["K"])


def main():
    inputs = json.loads((HERE / "inputs.json").read_text(encoding="utf-8"))
    cores = inputs["cores"]
    misses = inputs["misses"]
    if len(sys.argv) == 1:
        by_core = {k: [] for k in cores}
        for index, miss in enumerate(misses):
            if miss["cpu"] in by_core:
                by_core[miss["cpu"]].append(index)
        for index, miss in enumerate(misses):
            if miss["cpu"] not in by_core:
                by_core[min(by_core, key=lambda k: len(by_core[k]))].append(index)

        def launch(item):
            cpu, positions = item
            if not positions:
                return 0
            with (HERE / f"cpu{cpu}.log").open("x", encoding="utf-8") as log:
                return subprocess.run([sys.executable, "-B", __file__, str(cpu), *map(str, positions)],
                                      stdout=log, stderr=subprocess.STDOUT).returncode

        with ThreadPoolExecutor(max_workers=len(cores)) as pool:
            codes = list(pool.map(launch, by_core.items()))
        raise SystemExit(int(any(codes) or len(list(HERE.glob("miss_*.json.gz"))) != len(misses)))
    cpu = int(sys.argv[1])
    os.sched_setaffinity(0, {cpu})
    rows = {row["case"]: row for row in json.loads(
        (ROOT / "quick_first_holdout_20261210/holdout_panel.json").read_text(encoding="utf-8"))}
    for index in map(int, sys.argv[2:]):
        miss = misses[index]
        record = measure(rows[miss["case"]], miss, cpu)
        with gzip.open(HERE / f"miss_{index:02}.json.gz", "xt", encoding="utf-8") as out:
            json.dump(record, out, allow_nan=False)


if __name__ == "__main__":
    main()
