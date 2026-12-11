"""The round142 enhanced ALNS and late two-layer economic search arms."""

import ctypes
from pathlib import Path
import sys
from time import perf_counter
from unittest.mock import patch

HERE = Path(__file__).resolve().parent
V2 = HERE.parent
sys.path[:0] = [str(V2 / name) for name in ('round137', 'round68')]

from actual_cycles import call_tail, core, cycles, load_pinned_alns, np, proposals
from actual_online import search_for_size
from paid_graph_reuse import EPS, first_layer, second_layer
from sized_split import F64, I32, I64, evaluate as evaluate_partition


ARMS = ('v2', 'alns60')
FORMAL_SECONDS = 60.0
ALNS_CUTOFF = 45.0
SINGLE_CUTOFF = 56.0
PAIR_CUTOFF = 58.0
GRAPH_ALLOWANCE = 0.8


def load_split():
    name = V2 / 'round47/size01/sized_split.dll' if sys.platform == 'win32' else HERE / 'sized_split.so'
    library = ctypes.CDLL(str(name))
    solve = library.split_order_sized
    solve.argtypes = [F64, F64, F64, I32, ctypes.c_int, ctypes.c_int, ctypes.c_int, I32, I64]
    solve.restype = ctypes.c_double
    return solve


def exact_for(solve, task, insertion):
    args = (insertion.nodes, insertion.distances, insertion.params)

    def exact(target, order):
        if target is not task:
            raise ValueError('Exact Split inputs differ from the active task')
        result = evaluate_partition(solve, args, tuple(order), 1)
        audited = task.evaluate(result['routes'], audit=True)
        error = abs(audited['net_benefit_U'] - result['U'])
        if not audited['independently_audited'] or error > EPS:
            raise ValueError('Native economic Split differs from the original strict evaluator')
        return dict(strict_U=audited['net_benefit_U'], routes=result['routes'], audit_error_U=error)

    return exact


def prepare(task, initial):
    """Load the pinned libraries and warm executable kernels before either clock."""
    load_pinned_alns()
    solve = load_split()
    initial = tuple(map(tuple, initial))
    insertion = core.JitOptions(task)
    with core.operation_scope(task):
        insertion(task, ((2,),), 1)
        core.local_split_value(insertion.nodes, insertion.distances, insertion.params,
                               np.asarray([1, 2], dtype=np.int32))
        for frontier in (proposals, cycles):
            next(frontier(task, initial, 'tail_economic'), None)
        first = first_layer(task, initial)
        order, certificate, _, _ = second_layer('cached', first)
        warm_result = exact_for(solve, task, insertion)(task, order)
        if warm_result['strict_U'] < certificate - EPS:
            raise ValueError('Strict Split falls below the prepared graph certificate')
    task.route.cache_clear()
    return solve


def event(routes, utility, elapsed, origin):
    return dict(routes=[list(route) for route in routes], U=utility, elapsed_s=elapsed, origin=origin)


def suffix_event(row, stage):
    return event(row['routes'], row['U'], row['global_elapsed_s'], stage)


def graph_step(task, parent, exact, started, deadline):
    opened = perf_counter()
    stages = dict(started_s=opened - started, attempted=opened < deadline, timely=False, accepted=False)
    if not stages['attempted']:
        return parent, [], stages
    first = first_layer(task, tuple(map(tuple, parent['routes'])))
    first_done = perf_counter()
    stages.update(first_ready_s=first_done - started, first_certificate_U=first[-1])
    if first_done >= deadline:
        return parent, [], stages
    order, certificate, pairs, reused = second_layer('cached', first)
    built = perf_counter()
    stages.update(graph_ready_s=built - started, certificate_U=certificate,
                  pairs=pairs, reused_positive_edges=reused)
    if built >= deadline:
        return parent, [], stages
    candidate = exact(task, order)
    evaluated = perf_counter()
    value = candidate['strict_U']
    if value < certificate - EPS:
        raise ValueError('Strict Split falls below the paid two-layer graph certificate')
    gain = value - parent['U']
    timely = evaluated <= deadline
    stages.update(evaluated_s=evaluated - started, strict_gain_U=gain, strict_U=value,
                  audit_error_U=candidate['audit_error_U'], timely=timely, accepted=timely and gain > EPS)
    if not stages['accepted']:
        return parent, [], stages
    selected = dict(U=value, routes=candidate['routes'], global_elapsed_s=evaluated - started, origin='two_layer')
    return selected, [selected], stages


def stage_schedule(seconds):
    if seconds == FORMAL_SECONDS:
        return ALNS_CUTOFF, SINGLE_CUTOFF, PAIR_CUTOFF, GRAPH_ALLOWANCE
    # Functional runs use the proportions of the existing four-second Linux smoke.
    scale = seconds / 4.0
    return 2.4 * scale, 2.9 * scale, 3.2 * scale, 0.35 * scale


def run(task, initial, seed, seconds, arm, prepared, *, started=None):
    """Run one arm on one absolute wall clock and retain every strict incumbent."""
    if arm not in ARMS:
        raise ValueError(f'Unknown arm: {arm}')
    if not np.isfinite(seconds) or seconds <= 0:
        raise ValueError('Online budget must be finite and positive')
    started = perf_counter() if started is None else started
    deadline = started + seconds
    initial = tuple(map(tuple, initial))
    task.route.cache_clear()
    initial_score = task.evaluate(initial, audit=True)
    if not initial_score['independently_audited']:
        raise ValueError('The common initial fleet did not pass strict validation')
    initial_U = initial_score['net_benefit_U']
    core.staged.SEED = seed
    insertion = core.JitOptions(task)
    configured = search_for_size(len(task.ins['nodes']) - 1)
    alns_cut, single_cut, pair_cut, graph_span = stage_schedule(seconds)
    phase_cut = seconds if arm == 'alns60' else alns_cut
    phase_deadline = started + phase_cut
    import alns as pinned_alns

    nominal_value = task.model.price * sum(node[3] for node in task.ins['nodes'])
    current_walk = []
    rejected_late_walk = 0

    def record_current(candidate, _rng):
        nonlocal rejected_late_walk
        now = perf_counter()
        if now <= phase_deadline:
            current_walk.append((candidate.routes, nominal_value - candidate.value, now - started))
        else:
            rejected_late_walk += 1

    class RecordingALNS(pinned_alns.ALNS):
        def __init__(self, rng):
            super().__init__(rng)
            self.on_best(record_current)
            self.on_better(record_current)
            self.on_accept(record_current)

    with (patch.object(core.staged.jit_alns, 'search_scope', lambda _: core.operation_scope(task)),
          patch.object(pinned_alns, 'ALNS', RecordingALNS)):
        phase = core.staged.alns_phase(task, initial, insertion, configured, started + phase_cut, started)
    if (phase.get('failure') or not phase['history'] or not phase['selected_incumbent_in_budget']
            or not phase['iterations'] or phase['history'][-1]['global_elapsed_s'] > phase_cut):
        raise ValueError('Enhanced ALNS returned no valid in-budget search trajectory')
    history = [event(entry['routes'], entry['score']['net_benefit_U'], entry['global_elapsed_s'],
                     'initial' if entry['iteration'] == 0 else 'alns') for entry in phase['history']]
    first = history[0]
    if tuple(map(tuple, first['routes'])) != initial or abs(first['U'] - initial_U) > EPS:
        raise ValueError('ALNS began from a different initial fleet')
    selected = history[-1]
    stages = dict(alns_return_s=phase['global_elapsed_s'], alns_cutoff_s=phase_cut,
                  alns_iterations=phase['iterations'], alns_rejected_late=phase['timing']['rejected_late_candidates'],
                  alns_walk_rejected_late=rejected_late_walk)
    graph = None

    if arm == 'v2':
        state = dict(routes=selected['routes'], U=selected['U'], global_elapsed_s=selected['elapsed_s'])
        exact = exact_for(prepared, task, insertion)
        generator = core.SparseNeighborhood(task, seed)
        with (core.operation_scope(task), patch.object(core.state_search, 'neighborhood', generator),
              patch.object(core.staged, 'StateCandidates', core.PartitionCandidates),
              patch.object(core.staged, 'exact', exact)):
            single = core.staged.refine(task, tuple(map(tuple, state['routes'])), state['U'], None,
                                        'hybrid', started, started + single_cut)
            if single['history']:
                state = single['history'][-1]
            history.extend(suffix_event(row, 'single') for row in single['history'])
            stages.update(single_cutoff_s=single_cut, single_return_s=perf_counter() - started,
                          single_calls=single['calls'], single_U=state['U'])
            state, accepted, calls, late = call_tail(task, state, exact, started, started + pair_cut, proposals)
            history.extend(suffix_event(row, 'pair') for row in accepted)
            stages.update(pair_cutoff_s=pair_cut, pair_return_s=perf_counter() - started, pair_calls=calls,
                          pair_rejected_late=late, pair_U=state['U'])
            state, accepted, calls, late = call_tail(task, state, exact, started, deadline - graph_span, cycles)
            history.extend(suffix_event(row, 'triple') for row in accepted)
            stages.update(triple_cutoff_s=seconds - graph_span, triple_return_s=perf_counter() - started,
                          triple_calls=calls, triple_rejected_late=late, triple_U=state['U'])
            state, accepted, graph = graph_step(task, state, exact, started, deadline)
            history.extend(suffix_event(row, 'two_layer') for row in accepted)
            state, accepted, calls, late = call_tail(task, state, exact, started, deadline, proposals)
            history.extend(suffix_event(row, 'continued_pair') for row in accepted)
            stages.update(continued_calls=calls, continued_rejected_late=late)
        selected = history[-1]

    finished = perf_counter() - started
    if selected['elapsed_s'] > seconds:
        raise ValueError('The selected incumbent missed the absolute deadline')
    return dict(initial_routes=[list(route) for route in initial], initial_U=initial_U,
                routes=selected['routes'], U=selected['U'], selected_s=selected['elapsed_s'],
                elapsed_s=finished, history=history, online_budget_s=seconds, seed=seed,
                accepted_current=[event(routes, value, elapsed, 'alns_walk')
                                  for routes, value, elapsed in current_walk],
                graph=graph, telemetry=stages, clock_start_perf_counter=started, clock_deadline_perf_counter=deadline)
