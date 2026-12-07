"""Verify exact economic upper bounds for cyclic block bridge prices."""

import argparse
from pathlib import Path
from statistics import fmean, median
import sys
from time import perf_counter, process_time

ROOT = Path(__file__).resolve().parents[1]
sys.path.insert(0, str(ROOT / 'round114'))
from fused_seams import (EPS, append_customer, block_values, core, cyclic_family, fused_edges,
                         new_exact, njit, np, pack, pack_variants, proposal, registered_states)

MODES = ('incremental', 'economic_screen')


@njit
def waiting_limits(nodes, roads, params, order, offsets):
    result = np.zeros((len(offsets) - 1, 2))
    for i in range(len(result)):
        a, b = offsets[i], offsets[i + 1]
        for k in range(a, b):
            previous = 0
            current = (0., 0., 0., 0., nodes[0, 5], -np.inf)
            for last in range(k, b):
                node = order[last]
                current = append_customer(node, previous, *current, nodes, roads, params)
                previous = node
                if k != a and last != b - 1:
                    continue
                raw, _, _, _, latest, wait = current
                departure = min(latest, nodes[0, 5] - raw - roads[node, 0] / params[0])
                elapsed_wait = max(0., wait - departure)
                if k == a:
                    result[i, 1] = max(result[i, 1], elapsed_wait)
                if last == b - 1:
                    result[i, 0] = max(result[i, 0], elapsed_wait)
    return result


def price(args, families, mode):
    nodes, roads, params, _, _, refs = args
    order, offsets, reference, starts = pack_variants(families, refs)
    prefix, suffix, _ = block_values(nodes, roads, params, order, offsets)
    solo = prefix[np.arange(len(reference)), np.diff(offsets)] - reference
    best = np.asarray([a + np.argmax(solo[a:b]) for a, b in zip(starts, starts[1:])])
    gains = solo[best]
    inputs = nodes, roads, params, order, offsets, reference, starts, prefix, suffix, gains
    if mode == 'economic_screen':
        waits = waiting_limits(nodes, roads, params, order, offsets)
        values, selected, tried, crossings = fused_edges(*inputs, waits)
    else:
        values, selected, tried, crossings = fused_edges(*inputs)
    return values, selected, best, gains, tried, crossings


def block(donor, index, repeats):
    task, _, _ = donor['panel'].task(donor['case'], donor['size'])
    state = donor['state']
    routes = tuple(map(tuple, state['routes']))
    checked = task.evaluate(routes, audit=True)
    if (task.identity() != donor['identity'] or not checked['independently_audited']
            or abs(state['U'] - checked['net_benefit_U']) > EPS):
        raise ValueError('Original parent does not independently reprice')
    families = tuple(cyclic_family(r) for r in routes)
    clocks = {m: [] for m in MODES}
    graphs = {}
    with core.operation_scope(task):
        args = pack(task, routes)
        for rep in range(repeats):
            for mode in MODES if (index + rep) % 2 == 0 else MODES[::-1]:
                t = perf_counter()
                graphs[mode] = price(args, families, mode)
                clocks[mode].append(perf_counter() - t)
        graph_error = float(np.max(np.abs(np.maximum(graphs[MODES[0]][0], 0.)
                                         - np.maximum(graphs[MODES[1]][0], 0.)), initial=0.))
        if graph_error > EPS:
            raise ValueError(f"Dropped positive economic edge {donor['case']} {graph_error}")
        gains, certs = {}, {}
        evaluate = new_exact()
        for mode, graph in graphs.items():
            giant, certificate = proposal(families, graph)
            result = evaluate(task, giant)
            gains[mode] = result['strict_U'] - state['U']
            certs[mode] = certificate
            if gains[mode] < certificate - EPS:
                raise ValueError('Failed the independent matching certificate')
        if abs(gains[MODES[0]] - gains[MODES[1]]) > EPS or abs(certs[MODES[0]] - certs[MODES[1]]) > EPS:
            raise ValueError('Economic screen changes the global strict objective')
    return dict(source=donor['source'], case=donor['case'], seed=donor['seed'],
                edge_error_U=graph_error, gain_U=gains, certificate_U=certs,
                clock={m: median(clocks[m]) for m in MODES}, work={m: graphs[m][4:] for m in MODES},
                audits=3)


def run(output, cpu, smoke):
    core.psutil.Process().cpu_affinity([cpu])
    t, cpu_t = perf_counter(), process_time()
    archive = list(registered_states())
    if smoke:
        archive = [next(d for d in archive if d['source'] == s) for s in ('GH', 'XTW', 'VRPPDL')]
    output.mkdir(parents=True, exist_ok=False)
    core.write(output / 'plan.json', dict(cpu=cpu, smoke=smoke, mode=MODES,
                                          sources=[d['history_file'] for d in archive]))
    warm_t = perf_counter()
    block(archive[0], 0, 1)
    warm_s = perf_counter() - warm_t
    rows = []
    for i, donor in enumerate(archive):
        r = block(donor, i, 1 if smoke else 2)
        core.write(output / f"{r['source']}_{r['case']}_{r['seed']}.json", r)
        rows.append(r)
        print(r['source'], r['case'], r['seed'], r['clock'], r['work'], flush=True)
    stats = {}
    for source in ('GH', 'XTW', 'VRPPDL'):
        group = [r for r in rows if r['source'] == source]
        timings = {m: fmean(r['clock'][m] for r in group) for m in MODES}
        workload = {m: [sum(r['work'][m][i] for r in group) for i in (0, 1)] for m in MODES}
        stats[source] = dict(graph_s=timings, reduction=1.-timings[MODES[1]] / timings[MODES[0]],
                             workload=workload, edges_max_error=max(r['edge_error_U'] for r in group))
    core.write(output / 'summary.json', dict(status='COMPLETE', states=len(rows), stats=stats,
        gate=all(stats[s]['reduction'] >= .20 for s in ('GH', 'XTW')), audits=sum(r['audits'] for r in rows),
        wall_s=perf_counter()-t, cpu_s=process_time()-cpu_t, warm_s=warm_s, cpu=cpu))


if __name__ == '__main__':
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument('--output', type=Path, required=True)
    parser.add_argument('--cpu', type=int, default=1)
    parser.add_argument('--smoke', action='store_true')
    a = parser.parse_args()
    run(a.output, a.cpu, a.smoke)
