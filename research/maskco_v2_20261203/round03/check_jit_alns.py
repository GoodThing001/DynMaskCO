"""Qualify all JIT insertions and smoke the pinned ALNS on development days."""

import argparse
from collections import Counter
import json
from pathlib import Path
from time import perf_counter
from unittest.mock import patch

from jit_alns import FreightDevTask, JitOptions, profit_search, search_scope, solve

import numpy as np
import psutil
import numba


HERE = Path(__file__).resolve().parent
CHECKS = tuple(f"vrppdl_{country}_{weekday}_2_f_p100" for country in ("be", "nl") for weekday in ("mo", "fr"))
SMOKE = (CHECKS[0], CHECKS[2])
TOLERANCE_U = 1e-7
SMOKE_SECONDS = 2.0
SMOKE_SEED = 72322


def compare_options(task, oracle, routes, customer):
    reference = profit_search.insertion_options(task, routes, customer)
    candidate = oracle(task, routes, customer)
    if [row[1:] for row in reference] != [row[1:] for row in candidate]:
        raise ValueError(f"JIT membership or priority order differs for {task.ins['name']} customer {customer}")
    return max((abs(left[0] - right[0]) for left, right in zip(reference, candidate)), default=0.0), len(reference)


def check(case, index, admitted):
    with search_scope(case):
        task = FreightDevTask(case)
        if task.identity() != admitted["case_identity"]:
            raise ValueError("Original task identity differs from the admission")
        routes = tuple(tuple(route) for route in admitted["initial_routes"])
        oracle = JitOptions(task)
        started = perf_counter()
        error, total_options = compare_options(task, oracle, (), 1)
        empty_oracle_bootstrap_s = perf_counter() - started
        reasons = Counter()
        repairs = []
        for repetition in range(2):
            rng = np.random.default_rng([68300, index, repetition])
            removed = tuple(map(int, rng.choice(np.arange(1, 101), 10, replace=False)))
            partial = profit_search.remove_customers(routes, removed)
            for node in removed:
                difference, options = compare_options(task, oracle, partial, node)
                error = max(error, difference)
                total_options += options
                for route in partial:
                    for pos in range(len(route) + 1):
                        reasons[task.route(route[:pos] + (node,) + route[pos:]).reason] += 1
            for regret in (False, True):
                reference = profit_search.repair(task, partial, removed, regret=regret)
                with patch.object(profit_search, "insertion_options", oracle):
                    candidate = profit_search.repair(task, partial, removed, regret=regret)
                previous = task.evaluate(reference, audit=True)["net_benefit_U"]
                actual = task.evaluate(candidate, audit=True)["net_benefit_U"]
                if candidate != reference or abs(actual - previous) > TOLERANCE_U:
                    raise ValueError(f"JIT repair differs from the unmodified strict repair for {case}")
                repairs.append(dict(repetition=repetition, regret=regret, U=actual))
        if error > TOLERANCE_U:
            raise ValueError(f"JIT insertion amounts differ from the strict reference for {case}")
        return {"insertion_sets": 20, "empty_route_set_checks": 1, "feasible_options": total_options,
                "max_error_U": error, "strict_route_reasons": reasons,
                "empty_oracle_bootstrap_s": empty_oracle_bootstrap_s, "repairs": repairs}


def main():
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument("--output", type=Path, required=True)
    args = parser.parse_args()
    psutil.Process().cpu_affinity([7])
    admission = json.loads((HERE.parent / "data/admission_dev01.json").read_text(encoding="utf-8"))
    if admission["status"] != "PASS":
        raise ValueError("VRPPDL development admission is required")
    args.output.mkdir(parents=True, exist_ok=False)
    started = perf_counter()
    qualified = {}
    for index, case in enumerate(CHECKS):
        qualified[case] = check(case, index, admission["cases"][case])
        print(f"{case}: exact insertion options and both repairs agree", flush=True)
    (args.output / "qualification.json").write_text(json.dumps(qualified, indent=2) + "\n", encoding="utf-8")
    endpoints = {}
    for case in SMOKE:
        common = admission["cases"][case]
        initial = tuple(tuple(route) for route in common["initial_routes"])
        row = solve(case, initial, SMOKE_SECONDS, SMOKE_SEED)
        if row["selected_s"] > SMOKE_SECONDS or row["jit_insertion_calls"] < 1 or (
            abs(row["initial_U"] - common["initial_audit"]["net_benefit_U"]) > TOLERANCE_U
        ):
            raise ValueError("JIT ALNS smoke did not use the common start and complete an in-budget repair")
        (args.output / f"{case}.json").write_text(json.dumps(row, indent=2) + "\n", encoding="utf-8")
        endpoints[case] = {key: row[key] for key in ("U", "initial_U", "setup_s", "iterations",
                                                     "selected_s", "jit_insertion_calls", "jit_route_requests")}
        print(f"{case}: U={row['U']:.6f}, {row['iterations']} ALNS iterations", flush=True)
    summary = {"status": "PASS", "evidence_role": "development oracle qualification and short functional smoke",
               "numba_version": numba.__version__, "logical_cpus": psutil.Process().cpu_affinity(),
               "insertion_sets": sum(row["insertion_sets"] for row in qualified.values()),
               "empty_route_set_checks": sum(row["empty_route_set_checks"] for row in qualified.values()),
               "feasible_options": sum(row["feasible_options"] for row in qualified.values()),
               "repair_checks": sum(len(row["repairs"]) for row in qualified.values()),
               "max_error_U": max(row["max_error_U"] for row in qualified.values()),
               "smoke_seconds": SMOKE_SECONDS, "seed": SMOKE_SEED, "endpoints": endpoints,
               "elapsed_s": perf_counter() - started}
    (args.output / "summary.json").write_text(json.dumps(summary, indent=2) + "\n", encoding="utf-8")
    print(json.dumps(summary, indent=2))


if __name__ == "__main__":
    main()
