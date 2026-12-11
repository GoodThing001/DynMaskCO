"""Keep the registered internal and external comparators on the raw-instance clock."""
from contextlib import contextmanager, nullcontext
from copy import copy
from inspect import unwrap
from pathlib import Path
import sys
from time import perf_counter
from types import SimpleNamespace
from unittest.mock import patch

from construct import nearest
from convergence import Plateau
from native_size import ProjectionTask, SizedProvider, prepare, specialize
import v1_native

HERE = Path(__file__).resolve().parent
ROOT = HERE.parent.parent
PRIOR = ROOT / "external_scale01"
V2 = ROOT / "round142_round157/bundle/research/maskco_v2_20261203"
sys.path[:0] = [str(PRIOR), str(V2 / "round155"), str(V2 / "round154")]
import compact_graph
import handoff
import worker as external
import v2_arms

STATIC_LOOP = "while seconds-clock.elapsed() > .004:"
OBSERVED_LOOP = "while clock.deadline-time.perf_counter() > .004:"


@contextmanager
def four_neighbour(row):
    original = handoff.GraphProcess.propose

    def bounded(process, parent, started, deadline):
        return original(process, parent, started, min(deadline, perf_counter() + .15))

    with (patch.object(handoff, "graph_worker", compact_graph.graph_worker),
          patch.object(handoff.GraphProcess, "propose", bounded),
          handoff.GraphProcess(row) as graph):
        yield graph


def warm(row):
    """Use the previously qualified sized runtime and compile the shared pricing kernels."""
    external.torch.set_num_threads(1)
    external.torch.set_num_interop_threads(1)
    policy = external.scaled_policy()
    native_dir = PRIOR / "model_native" / f"n{row['N']}"
    task = external.Task(row)
    fleet = nearest(task)
    packed_row = dict(row, initial_routes=fleet)
    raw_warm = ProjectionTask(packed_row)
    fixed = prepare(raw_warm, native_dir, False)
    split = v2_arms.prepare(raw_warm, fleet)
    return fixed, split, policy, packed_row


@contextmanager
def alns_plateau(task, stall, initial):
    import alns

    seen = [initial]
    evaluate = task.evaluate
    iterate = alns.ALNS.iterate

    def record(routes, *, audit=False):
        score = evaluate(routes, audit=audit)
        u, elapsed = score["net_benefit_U"], perf_counter() - stall.started
        if audit and elapsed <= stall.hard_cap and u > seen[-1]["U"] + 1e-7:
            seen.append(dict(U=u, elapsed_s=elapsed))
        return score

    def observed_iteration(engine, initial_solution, op_select, accept, stop, **kwargs):
        def observed_stop(rng, best, current):
            return stall.check(perf_counter() - stall.started, seen) or stop(rng, best, current)

        return iterate(engine, initial_solution, op_select, accept, observed_stop, **kwargs)

    with patch.object(task, "evaluate", record), patch.object(alns.ALNS, "iterate", observed_iteration):
        yield


def run(row, seed, arm, ready, graph=None, cap=60, adaptive=None):
    from trial import replay

    fixed, split, policy, _ = ready
    external.torch.manual_seed(seed)
    external.np.random.seed(seed)
    external.random.seed(seed)
    started = perf_counter()
    deadline = started + cap
    task = external.Task(row)
    stall = (Plateau(started, cap, row["N"] * adaptive["U_per_customer"], width=adaptive["window_s"],
                     minimum=adaptive["minimum_s"], consecutive=adaptive["consecutive"])
             if adaptive else None)
    fleet = nearest(task)
    task.initial = lambda: fleet
    from_raw = task.evaluate(fleet, audit=True)
    constructed = perf_counter() - started
    initial = dict(routes=fleet, U=from_raw["net_benefit_U"], elapsed_s=constructed, origin="construct")
    walk = []
    if arm in ("v1", "current_v2"):
        import run_dev72_clock

        make_clock = run_dev72_clock.clock_type
        observe = (patch.object(run_dev72_clock, "clock_type", lambda base: stall.observed_clock(make_clock(base)))
                   if stall else nullcontext())
        native_variant = fixed
        adaptive_handoff = nullcontext()
        if stall and arm == "v1":
            # The frozen loop previously used the original seconds value at the epoch boundary.
            # Only the stop predicate changes. Cooling and candidate accounting use the original budget.
            loop = specialize(fixed.pool.solve, [(STATIC_LOOP, OBSERVED_LOOP)], vars(fixed.pool).copy())
            native_variant = copy(fixed)
            native_variant.pool = SimpleNamespace(solve=loop)
        elif stall:
            # This loop is injected by the existing V2 instrumentation. Preserve its anchor
            # and change only the predicate in the replacement text.
            source = unwrap(handoff.old.instrument)
            loop = specialize(source, [(f"\n    {STATIC_LOOP}\n", f"\n    {OBSERVED_LOOP}\n")],
                              source.__globals__.copy())
            adaptive_handoff = patch.object(handoff.old, "instrument", loop)
        remaining = deadline - perf_counter()
        with patch.object(v1_native, "RepairProvider", SizedProvider), observe, adaptive_handoff:
            if arm == "v1":
                native = v1_native.run(task, fleet, seed, remaining, native_variant)
            else:
                native = handoff.run(task, fleet, seed, remaining, "economic_first", split, fixed, graph)
        offset = native["clock_start_perf_counter"] - started
        events = [dict(routes=e["routes"], U=e["U"], elapsed_s=offset + e["elapsed_s"], origin=e["source"])
                  for e in native["history"]]
        info = dict(forwards=native["forwards"], iterations=native["iterations"], native_offset_s=offset)
    elif arm == "ALNS+":
        context = alns_plateau(task, stall, initial) if stall else nullcontext()
        with context:
            out = v2_arms.run(task, fleet, seed, cap, "alns60", None, started=started)
        events, walk, info = out["history"], out["accepted_current"], out["telemetry"]
    else:
        clock_class = stall.observed_clock(external.SearchClock) if stall else external.SearchClock
        clock = clock_class(task, cap)
        clock.start, clock.deadline = started, deadline
        if arm == "NDS-Econ":
            with (v2_arms.core.operation_scope(task),
                  patch.object(external.profit_search, "insertion_options", v2_arms.core.JitOptions(task))):
                out = external.nds_economic.search(policy, task, clock, seed)
            info = {k: out.get(k) for k in ("iterations", "learned_proposals")}
        else:
            clock.initialize()
            info = external.hgs(task, clock, seed)
        events = [dict(routes=e["routes"], U=e["score"]["net_benefit_U"],
                       elapsed_s=e["elapsed_s"], origin=arm) for e in clock.events]
    wall = perf_counter() - started
    eligible = stall.stop_s if stall and stall.stop_s is not None else cap
    history = [initial, *(e for e in events if e["elapsed_s"] <= eligible and e["U"] > initial["U"] + 1e-7)]
    audited = replay(row, history, eligible)
    fresh = ProjectionTask(row)
    for event in walk:
        u = fresh.evaluate(event["routes"], audit=True)["net_benefit_U"]
        if abs(u - event["U"]) > 1e-6 or not 0 <= event["elapsed_s"] <= cap:
            raise ValueError("ALNS accepted walk replay mismatch")
    audited["alns_walk_states"] = len(walk)
    snapshots = {str(t): next((e["U"] for e in reversed(history) if e["elapsed_s"] <= t), None)
                 for t in (5, 10, 15, 30, 45, 60, 90, 120, 150, 180) if t <= eligible}
    return dict(**task.identity(), seed=seed, arm=arm, cap_s=cap, wall_s=wall, construct_s=constructed,
                construct_score=from_raw, construct_stats={}, snapshots=snapshots, history=history,
                terminal_U=history[-1]["U"], terminal_score=fresh.evaluate(history[-1]["routes"], audit=True),
                first_gain_s=history[1]["elapsed_s"] if len(history) > 1 else None,
                audit=audited, search=info, alns_walk=walk, convergence=stall.result() if stall else None)
