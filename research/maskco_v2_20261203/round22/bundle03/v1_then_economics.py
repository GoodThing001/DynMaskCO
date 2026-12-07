"""Compare frozen native ORDER_SPLIT against a native prefix plus exact refinement."""

import argparse
import os
from pathlib import Path
import sys
from time import perf_counter
from unittest.mock import patch


HERE = Path(__file__).resolve().parent
EPS = 1e-6
ARMS = (("v1_native60", "ORDER_SPLIT", False), ("v1_native45_bound", "ORDER_SPLIT", True),
        ("v1_native_D60", "ORDER_SPLIT_D", False), ("v1_native_D45_bound", "ORDER_SPLIT_D", True))
SEARCH_SEEDS = (72318, 72319, 72320)
ARM_ORDER_SEED = 72346


def partition_candidates(base_type, score_moves, np):
    """Use the established 8-distance/8-local-bound exact frontier."""
    class PartitionCandidates(base_type):
        def __init__(self, task, routes, model, policy, timing, rng):
            super().__init__(task, routes, None, "distance", timing, rng)
            self.policy = "hybrid"
            if self.moves:
                started = perf_counter()
                bounds, _ = score_moves(task, routes, self.moves)
                timing["features_s"] += perf_counter() - started
                started = perf_counter()
                self.ranks["neural"] = np.argsort(-bounds, kind="stable")
                self.cursors["neural"] = 0
                timing["ranking_s"] += perf_counter() - started

    return PartitionCandidates


def run_arm(runtime, staged, candidate_type, case, seed, initial, initial_u, arm, seconds, first):
    import run_dev72_clock

    core, access, locked, pool, library, factory, scope, predictor, _ = runtime
    label, method, refine = arm
    model = predictor if method == "ORDER_SPLIT" else None
    prefix = first if refine else seconds
    original_clock_type = run_dev72_clock.clock_type
    observed = None

    def observe_clock(base):
        original = original_clock_type(base)

        def construct(*args, **kwargs):
            nonlocal observed
            clock = original(*args, **kwargs)
            observed = kwargs["start"], clock
            return clock

        return construct

    with access.restricted_scope(scope), patch.object(run_dev72_clock, "clock_type", observe_clock):
        raw = pool.solve(library, core, locked, model, case, "development", seed, method, prefix)
        returned_at = perf_counter()
    if observed is None:
        raise ValueError("Frozen native solver did not expose its original acceptance clock")
    supplied_start, clock = observed
    started = getattr(clock, "start", supplied_start)
    native_returned = returned_at - started
    last_raw = clock.events[-1]
    if (started != supplied_start or clock.deadline != started + prefix
        or not 0 <= raw["selected_s"] <= min(prefix, native_returned)
        or raw["status"] != "AUDITED"
        or not raw["endpoint"]["independently_audited"] or raw["selected_s"] != last_raw["elapsed_s"]
        or raw["routes"] != last_raw["routes"] or abs(raw["U"] - last_raw["score"]["net_benefit_U"]) > EPS
        or tuple(map(tuple, raw["initial_routes"])) != initial or abs(raw["initial_U"] - initial_u) > EPS
        or (method.endswith("_D") and raw["forwards"] != 0)):
        raise ValueError("Frozen native phase clock, audit, initializer or model identity differs")

    handoff = {"routes": tuple(map(tuple, raw["routes"])), "U": raw["U"], "global_elapsed_s": raw["selected_s"]}
    selected, phase_two = handoff, None
    staged.SEED = seed
    with access.restricted_scope(scope):
        if refine:
            task = factory(case)
            if perf_counter() < started + seconds:
                with patch.object(staged, "StateCandidates", candidate_type):
                    phase_two = staged.refine(task, handoff["routes"], handoff["U"], None, "hybrid",
                                              started, started + seconds)
                if phase_two["started_global_s"] < native_returned:
                    raise ValueError("Refinement began before the original native phase returned")
                if phase_two["history"]:
                    selected = phase_two["history"][-1]
        search_finished = perf_counter() - started
        independent = factory(case)
        audited_handoff = independent.evaluate(handoff["routes"], audit=True)
        final = independent.evaluate(selected["routes"], audit=True)
        if not (audited_handoff["independently_audited"] and final["independently_audited"]
                and abs(audited_handoff["net_benefit_U"] - handoff["U"]) <= EPS
                and abs(final["net_benefit_U"] - selected["U"]) <= EPS
                and 0 <= handoff["global_elapsed_s"] <= selected["global_elapsed_s"] <= seconds
                and selected["U"] >= handoff["U"] - EPS):
            raise ValueError("Handoff or terminal strict cutoff/utility audit failed")
    return {"arm": label, "case": case, "seed": seed,
            "cpu": sorted(os.sched_getaffinity(0)), "seconds": seconds, "native_requested_s": prefix,
            "clock_start_perf_counter": started, "global_deadline_perf_counter": started + seconds,
            "native_deadline_perf_counter": clock.deadline,
            "initial_routes": initial, "initial_U": initial_u, "native": raw,
            "native_returned_global_s": native_returned, "native_accepts": len(clock.events),
            "handoff": handoff, "handoff_audit": audited_handoff, "refinement": phase_two,
            "selected_s": selected["global_elapsed_s"], "U": selected["U"], "routes": selected["routes"],
            "terminal_audit": final, "search_finished_global_s": search_finished}


def main():
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument("--project", type=Path, default=Path("/home/hzeng/project/MASKCO-Main"))
    parser.add_argument("--case", required=True)
    parser.add_argument("--seed", type=int, choices=SEARCH_SEEDS, required=True)
    parser.add_argument("--cpu", type=int, required=True)
    parser.add_argument("--smoke", action="store_true")
    parser.add_argument("--output", type=Path, required=True)
    args = parser.parse_args()
    os.sched_setaffinity(0, {args.cpu})
    from v1_v2_matched import read, runtime, v2_modules, write

    inputs = read(HERE / "development_inputs.json")
    if args.case not in inputs["cases"]:
        parser.error("Case lies outside the ten registered v2 development days")
    row = inputs["cases"][args.case]
    seconds, first = (4.0, 2.0) if args.smoke else (60.0, 45.0)
    args.output.mkdir(parents=True, exist_ok=False)
    setup = perf_counter()
    bridge = runtime(args.project, args.output, inputs)
    _, access, _, pool, library, factory, scope, _, native_setup = bridge
    staged, _ = v2_modules(factory, inputs)
    sys.path.insert(0, str(HERE / "v2/round16"))
    from local_bound import JitOptions, local_split_value, np, score_moves

    with access.restricted_scope(scope):
        task = factory(args.case)
        initial = task.initial()
        value = task.evaluate(initial, audit=True)
        if (task.identity() != row["identity"] or initial != tuple(map(tuple, row["initial_routes"]))
            or not value["independently_audited"] or abs(value["net_benefit_U"] - row["initial_audit"]["net_benefit_U"]) > EPS):
            raise ValueError("Portable inputs differ from the enrolled development day")
        route_checks = pool.audit_kernel(library, task)
        jit = JitOptions(task)
        local_split_value(jit.nodes, jit.distances, jit.params, np.asarray([1, 2], dtype=np.int32))
    provider = partition_candidates(staged.StateCandidates, score_moves, np)
    block_index = sorted(inputs["cases"]).index(args.case) * len(SEARCH_SEEDS) + SEARCH_SEEDS.index(args.seed)
    order = np.random.default_rng(ARM_ORDER_SEED + block_index).permutation(len(ARMS))
    write(args.output / "plan.json", {"case": args.case, "identity": row["identity"], "seed": args.seed,
                                      "source_node_ids": row["source_node_ids"], "cpu": [args.cpu], "seconds": seconds,
                                      "native_prefix_s": first, "smoke": args.smoke,
                                      "order": [ARMS[i][0] for i in order], "initial_routes": initial,
                                      "initial_U": value["net_benefit_U"], "setup_outside_clock_s": perf_counter() - setup,
                                      "native_route_price_checks": route_checks, **native_setup})
    for i in order:
        arm = ARMS[i]
        result = run_arm(bridge, staged, provider, args.case, args.seed, initial, value["net_benefit_U"], arm, seconds, first)
        write(args.output / f"{arm[0]}.json", result)
        print(arm[0], args.case, f"{result['U']:.6f}", flush=True)
    write(args.output / "complete.json", {"status": "COMPLETE", "endpoints": len(ARMS)})


if __name__ == "__main__":
    main()
