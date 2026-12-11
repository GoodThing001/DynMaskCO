"""Qualify N-aware JIT ALNS on the frozen P10 scale projections."""

import argparse
import inspect
import json
from pathlib import Path
import sys
from time import perf_counter, process_time
from unittest.mock import patch

HERE = Path(__file__).resolve().parent
sys.path[:0] = [str(HERE.parent / "round03"), str(HERE.parent / "round02")]
from jit_alns import (COOLING, REMOVE_COUNT, JitOptions, Scope, load_pinned_alns, np,
                      profit_search, restricted_scope, timed_search)
from check_incremental_p10 import ROOT, STUDY, KnownP10Prototype, load_size_adapter, read

import numba
import psutil


METHOD = "ALNS_JIT_V2_SIZED"
MOTHERS = ("xtw_n716_p100", "xtw_n819_p100", "xtw_n979_p100")
ADMITTED_SIZES = (50, 100, 200, 500)
SMOKE_SIZES = (200, 500)
SMOKE_SEED = 72315
SMOKE_SECONDS = 2
EPS = 1e-6


def write(path, contents):
    path.write_text(json.dumps(contents, indent=2, allow_nan=False) + "\n", encoding="utf-8")


class ExposedP10:
    def __init__(self):
        projections = read(STUDY / "instances.json")
        self.registrations = {}
        self.prototypes = {}
        self.adapter = load_size_adapter()
        for index, placement in enumerate(read(STUDY / "panel.json")):
            record = projections[placement["instance"]]
            case, size = record["case"], record["N"]
            if record["panel"] != "P10" or placement["replicate"] != 0 or case not in MOTHERS or size not in ADMITTED_SIZES:
                continue
            self.registrations[case, size] = record, index, placement
            if size == 100:
                self.prototypes[case] = record
        if len(self.registrations) != len(MOTHERS) * len(ADMITTED_SIZES):
            raise ValueError("The frozen, previously exposed P10 registration differs")

    def task(self, case, size):
        if (case, size) not in self.registrations:
            raise ValueError("Unregistered P10 scale request")
        record, index, placement = self.registrations[case, size]
        path = STUDY / "outputs" / f"{index}_ORDER_SPLIT_D.json"
        endpoint = read(path)
        if (endpoint["case"] != case or endpoint["N"] != size or endpoint["instance"] != placement["instance"]
                or endpoint["seed"] != placement["seed"]):
            raise ValueError("Frozen P10 common-initial endpoint identity differs")
        prototype = KnownP10Prototype(self.prototypes[case])

        def original(requested, *, fold, role):
            if requested != case or fold != prototype.fold or role != prototype.role:
                raise ValueError("P10 evaluator requested a different exposed case")
            return prototype

        factory, _ = self.adapter(None, original, record)
        task = factory(case, fold=0, role="external_test")
        task.role = "exposed_development"
        identity = {"case": case, "N": size, "source": record["source"], "role": task.role,
                    "condition": task.condition,
                    "original_customer_ids": record["customer_ids"],
                    "archived_instance_index_zero_based": placement["instance"],
                    "projection_registry": (STUDY / "instances.json").relative_to(ROOT).as_posix(),
                    "common_initial_endpoint": path.relative_to(ROOT).as_posix()}
        task.identity = lambda: identity
        initial = tuple(tuple(route) for route in endpoint["initial_routes"])
        initial_score = task.evaluate(initial, audit=True)
        if abs(initial_score["net_benefit_U"] - endpoint["initial_U"]) > EPS:
            raise ValueError("Frozen P10 common initial differs under the size-aware evaluator")
        return task, initial, initial_score


def dimension_adjusted(function, replacements, extra=None):
    code = inspect.getsource(function)
    for old, new, expected in replacements:
        if code.count(old) != expected:
            raise ValueError(f"Unexpected frozen ALNS source expression: {old}")
        code = code.replace(old, new)
    namespace = dict(function.__globals__)
    namespace.update(extra or {})
    exec(compile(code, str(HERE / "jit_sized.py"), "exec"), namespace)
    return namespace[function.__name__]


def operation_scope(task):
    case = task.ins["name"]
    return restricted_scope(Scope("maskco_v2_jit_sized_p10", frozenset({(0, task.role, case)}),
                                  frozenset({"search", "initialize"})))


def oracle_gate(panel, size):
    task, initial, _ = panel.task(MOTHERS[0], size)
    try:
        reference = dimension_adjusted(profit_search.insertion_options,
                                       (("len(routes) < 100", f"len(routes) < {size}", 1),))
        jit = JitOptions(task)
        sets = []
        with operation_scope(task):
            for repetition in range(2):
                rng = np.random.default_rng([72320, size, repetition])
                removed = tuple(map(int, rng.choice(np.arange(1, size + 1), REMOVE_COUNT, replace=False)))
                if max(removed) <= 100:
                    raise ValueError("Numeric qualification must cover customer indices beyond 100")
                partial = profit_search.remove_customers(initial, removed)
                max_error = 0.0
                option_count = 0
                for customer in removed:
                    old, new = reference(task, partial, customer), jit(task, partial, customer)
                    if [x[1:] for x in old] != [x[1:] for x in new]:
                        raise ValueError("N-aware JIT changed the feasible insertion set or tie order")
                    max_error = max(max_error, max((abs(a[0] - b[0]) for a, b in zip(old, new)), default=0.0))
                    option_count += len(old)
                repairs = []
                for regret in (False, True):
                    with patch.object(profit_search, "insertion_options", reference):
                        old = profit_search.repair(task, partial, removed, regret=regret)
                    with patch.object(profit_search, "insertion_options", jit):
                        new = profit_search.repair(task, partial, removed, regret=regret)
                    audit = task.evaluate(new, audit=True)
                    if old != new:
                        raise ValueError("N-aware JIT changed a complete strict repair")
                    repairs.append({"regret": regret, "U": audit["net_benefit_U"]})
                if max_error > EPS:
                    raise ValueError("N-aware JIT changed the strict insertion gains")
                sets.append({"removed": removed, "insertion_sets": len(removed), "feasible_options": option_count,
                             "max_error_U": max_error, "repairs": repairs})
        return {"identity": task.identity(), "qualification_sets": sets}
    finally:
        task.route.cache_clear()


def solve(panel, case, size, seconds, seed):
    task, initial, initial_score = panel.task(case, size)
    prepare_started = perf_counter()
    load_pinned_alns()
    insertion = JitOptions(task)
    insertion(task, ((2,),), 1)
    insertion.calls = insertion.route_requests = 0
    removed_summary = {"first_destroy_ids": None, "maximum_removed_customer_id": 0, "destroy_sets": 0,
                       "destroy_sets_with_customer_above_100": 0}

    def checked_removals(routes, removed):
        indices = tuple(removed)
        largest = max(indices)
        if largest > size or min(indices) < 1:
            raise ValueError("ALNS generated a customer outside the projected size")
        if removed_summary["first_destroy_ids"] is None:
            removed_summary["first_destroy_ids"] = indices
        removed_summary["maximum_removed_customer_id"] = max(removed_summary["maximum_removed_customer_id"], largest)
        removed_summary["destroy_sets"] += 1
        removed_summary["destroy_sets_with_customer_above_100"] += int(largest > 100)
        return profit_search.remove_customers(routes, indices)

    configured = dimension_adjusted(profit_search.alns_search, (
        ("1,101", f"1,{size + 1}", 3),
        ("SimulatedAnnealing(temperature,0.01,0.98)", f"SimulatedAnnealing(temperature,0.01,{COOLING})", 1),
    ), {"remove_customers": checked_removals})

    def search(task, **kwargs):
        return configured(task, remove_count=REMOVE_COUNT, **kwargs)

    setup_s = perf_counter() - prepare_started
    cpu_started = process_time()
    task.route.cache_clear()
    with operation_scope(task), patch.object(task, "initial", lambda: initial), \
            patch.object(profit_search, "alns_search", search), patch.object(profit_search, "insertion_options", insertion):
        row = timed_search.classical_search(task, "alns", seconds=seconds, iterations=1000000, seed=seed)
    cpu_s = process_time() - cpu_started
    if row["failure"] or not row["selected_incumbent_in_budget"] or not row["iterations"]:
        raise ValueError(f"ALNS did not finish a complete in-budget {size}-customer smoke: {row['failure']}")
    selected = row["history"][-1]
    times = [event["elapsed_s"] for event in row["history"]]
    scores = [event["score"]["net_benefit_U"] for event in row["history"]]
    if (max(times) > seconds or times != sorted(times) or (size > 100 and removed_summary["maximum_removed_customer_id"] <= 100)
            or any(after <= before + 1e-7 for before, after in zip(scores, scores[1:]))):
        raise ValueError("Timed strict incumbent or size-aware ALNS action evidence differs")
    task.route.cache_clear()
    independent = task.evaluate(row["routes"], audit=True)
    if abs(independent["net_benefit_U"] - selected["score"]["net_benefit_U"]) > EPS:
        raise ValueError("Fresh N-aware strict audit disagrees with the selected incumbent")
    return dict(row, method=METHOD, N=size, case=case, seed=seed, selected_s=selected["elapsed_s"],
                seconds=seconds, U=independent["net_benefit_U"], initial_routes=initial,
                initial_U=initial_score["net_benefit_U"], cpu_s=cpu_s, setup_s=setup_s,
                final_audit=independent, remove_count=REMOVE_COUNT, cooling=COOLING, removal_trace=removed_summary,
                jit_insertion_calls=insertion.calls, jit_route_requests=insertion.route_requests)


def main():
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument("--output", type=Path, required=True)
    args = parser.parse_args()
    psutil.Process().cpu_affinity([6])
    args.output.mkdir(exist_ok=False)
    panel = ExposedP10()
    source = next(item for item in read(ROOT /
                  "C-VRP_Cold-chainVehicleRoutingProblem/comparisons/static_coldchain/SOURCE_PINS.json")
                  if item["name"] == "ALNS")
    write(args.output / "plan.json", {"method": METHOD, "source_pin": source, "numba_version": numba.__version__,
                                      "cases": MOTHERS, "sizes": SMOKE_SIZES, "seed": SMOKE_SEED,
                                      "seconds_per_smoke": SMOKE_SECONDS, "logical_cpus": [6],
                                      "role": "functional smoke on previously exposed archived P10 cases only"})
    qualification = {size: oracle_gate(panel, size) for size in SMOKE_SIZES}
    write(args.output / "qualification.json", qualification)
    print("N200/N500 exact insertion and repair checks passed", flush=True)
    output = []
    for size in SMOKE_SIZES:
        for case in MOTHERS:
            row = solve(panel, case, size, SMOKE_SECONDS, SMOKE_SEED)
            write(args.output / f"{case}_N{size}.json", row)
            output.append({key: row[key] for key in ("case", "N", "U", "initial_U", "setup_s", "iterations", "selected_s",
                                                     "removal_trace", "jit_insertion_calls", "jit_route_requests")})
            print(f"{case}, N={size}: U={row['U']:.6f}, {row['iterations']} completed iterations", flush=True)
    write(args.output / "summary.json", {"status": "PASS", "endpoints": output, "checked": len(output)})


if __name__ == "__main__":
    main()
