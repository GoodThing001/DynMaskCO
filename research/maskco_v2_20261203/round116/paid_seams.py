"""Compare four and all exact oriented cyclic seams under the same 0.8s budget."""

import argparse
from pathlib import Path
import sys
from time import perf_counter

ROOT = Path(__file__).resolve().parents[1]
sys.path[:0] = [str(ROOT / name) for name in ('round114', 'round110', 'round111')]
from fused_seams import block_values, cyclic_family, pack_variants, price_graph, proposal
from cyclic_matching import select_four
from timed_orientation import BUDGET, EPS, call_tail, core, new_exact, np, pack, proposals, run

MODES = ('four', 'all_seams')


def graph_order(task, routes, mode, pricer=price_graph):
    args = pack(task, routes)
    nodes, roads, params, _, _, refs = args
    families = tuple(cyclic_family(r) for r in routes)
    if mode == 'four':
        order, cuts, base, starts = pack_variants(families, refs)
        prefix, _, _ = block_values(nodes, roads, params, order, cuts)
        solo = prefix[np.arange(len(base)), np.diff(cuts)] - base
        families = select_four(families, routes, solo, starts)
    graph = pricer(args, families, 'incremental')
    giant, certificate = proposal(families, graph)
    return giant, certificate, sum(map(len, families))


def endpoint(task, state, mode, construct=graph_order):
    task.route.cache_clear()
    exact = new_exact()
    with core.operation_scope(task):
        t = perf_counter()
        deadline = t + BUDGET
        order, certificate, variants = construct(task, state['routes'], mode)
        built = perf_counter()
        candidate = dict(timely=False, certificate_U=certificate, variants=variants)
        history = []
        incumbent = state
        if built < deadline:
            record = exact(task, order)
            elapsed = perf_counter() - t
            gain = record['strict_U'] - state['U']
            if gain + EPS < certificate:
                raise ValueError('Strict economic Split fell below the graph certificate')
            candidate.update(timely=elapsed <= BUDGET, strict_gain_U=gain,
                             elapsed_s=elapsed, audit_error_U=record['audit_error_U'])
            if candidate['timely'] and gain > EPS:
                incumbent = dict(U=record['strict_U'], routes=record['routes'], global_elapsed_s=elapsed)
                history.append(incumbent)
        best, trace, calls, late = call_tail(task, incumbent, exact, t, deadline, proposals)
        wall_s = perf_counter() - t
    return dict(gain_U=best['U'] - state['U'], graph_gain_U=incumbent['U'] - state['U'],
                graph_s=built - t, graph_candidate=candidate, history=history + trace, best=best,
                calls=calls, late=late + (not candidate['timely']), wall_s=wall_s)


if __name__ == '__main__':
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument('--output', type=Path, required=True)
    parser.add_argument('--cpu', type=int, default=1)
    parser.add_argument('--smoke', action='store_true')
    a = parser.parse_args()
    run(a.output, a.cpu, a.smoke, endpoint, MODES)
