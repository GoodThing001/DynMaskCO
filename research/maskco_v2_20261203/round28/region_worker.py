"""Run native full-time search with optional spatial eligibility-pool ranking."""

import argparse
import os
from pathlib import Path
from time import perf_counter
from unittest.mock import patch

HERE = Path(__file__).resolve().parent
POLICIES = ("native", "spatial_random", "compactness", "quality_exposure")


def main():
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument("--project", type=Path, default=Path("/home/hzeng/project/MASKCO-Main"))
    parser.add_argument("--case", required=True)
    parser.add_argument("--cpu", type=int, required=True)
    parser.add_argument("--seed", type=int, choices=(72319,), default=72319)
    parser.add_argument("--smoke", action="store_true")
    parser.add_argument("--output", type=Path, required=True)
    args = parser.parse_args()
    os.sched_setaffinity(0, {args.cpu})
    from v1_v2_matched import read, write, runtime
    inputs = read(HERE / "development_inputs.json")
    if args.case not in inputs["cases"]:
        parser.error("Unknown development day")
    args.output.mkdir(parents=True, exist_ok=False)
    before = perf_counter()
    core, access, locked, pool, library, factory, scope, predictor, load = runtime(args.project, args.output, inputs)
    from region_search import RegionSelector, configured_solve, np
    import run_dev72_clock
    row = inputs["cases"][args.case]
    with access.restricted_scope(scope):
        task = factory(args.case)
        initial = task.initial()
        initial_audit = task.evaluate(initial, audit=True)
        if initial != tuple(map(tuple, row["initial_routes"])) or abs(initial_audit["net_benefit_U"] - row["initial_audit"]["net_benefit_U"]) > 1e-6:
            raise ValueError("Initial source or strict value changed")
        route_checks = pool.audit_kernel(library, task)
    seconds = 4.0 if args.smoke else 60.0
    order = np.random.default_rng(72353 + sorted(inputs["cases"]).index(args.case)).permutation(len(POLICIES))
    write(args.output / "plan.json", dict(case=args.case, seed=72319, cpu=[args.cpu], seconds=seconds,
                                          identity=row["identity"], initial_routes=initial, initial_audit=initial_audit,
                                          policies=[POLICIES[i] for i in order], smoke=args.smoke,
                                          native_route_checks=route_checks, setup_s=perf_counter() - before, **load))
    for index in order:
        policy = POLICIES[index]
        selector = None if policy == "native" else RegionSelector(policy)
        search, invariant = (pool.solve, dict(original_statements_unchanged=True)) if selector is None else configured_solve(pool, selector)
        original = run_dev72_clock.clock_type
        observed = []

        def wrap(base):
            constructor = original(base)
            def construct(*a, **kw):
                clock = constructor(*a, **kw)
                observed.append((kw["start"], clock))
                return clock
            return construct

        with access.restricted_scope(scope), patch.object(run_dev72_clock, "clock_type", wrap):
            result = search(library, core, locked, predictor, args.case, "development", 72319, "ORDER_SPLIT", seconds)
        if len(observed) != 1 or observed[0][0] != observed[0][1].start or observed[0][1].deadline != observed[0][0] + seconds:
            raise ValueError("Native official acceptance-clock origin changed")
        clock = observed[0][1]
        with access.restricted_scope(scope):
            audit = factory(args.case).evaluate(result["routes"], audit=True)
        if result["status"] != "AUDITED" or result["selected_s"] > seconds or abs(audit["net_benefit_U"] - result["U"]) > 1e-6:
            raise ValueError("Strict native endpoint or deadline changed")
        result.update(policy=policy, seconds=seconds, cpu=[args.cpu], clock_start_perf_counter=clock.start,
                      global_deadline_perf_counter=clock.deadline, independent_final_audit=audit,
                      accepted_history=clock.events,
                      native_loop_invariant=invariant, region_calls=selector.records if selector else [],
                      region_timing=dict(construction_and_features_s=selector.construction_and_features_s,
                                         prediction_s=selector.prediction_s, selection_s=selector.selection_s) if selector else {})
        write(args.output / f"{policy}.json", result)
        print(args.case, policy, result["U"], "region_calls", len(result["region_calls"]), flush=True)
    write(args.output / "complete.json", dict(status="COMPLETE", endpoints=4))


if __name__ == "__main__":
    main()
