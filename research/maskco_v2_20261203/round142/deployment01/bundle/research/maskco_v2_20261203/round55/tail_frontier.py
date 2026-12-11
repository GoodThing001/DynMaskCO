"""Build and rank the original directed tail frontier in one compiled pass."""

import argparse
from pathlib import Path
from statistics import fmean, median
import sys
from time import perf_counter

HERE = Path(__file__).resolve().parent
sys.path.insert(0, str(HERE.parent / 'round52'))
from collect_actions import core, local_scores, np, read, records, registry, write
from jit_alns import EPS as STRICT_EPS, _route_value
from numba import njit


@njit
def tail_scores(nodes, distances, params, order, offsets, references):
    count = squares = 0
    prefix_mass, suffix_mass = np.empty(order.size), np.empty(order.size)
    for route in range(len(references)):
        begin, end = offsets[route], offsets[route + 1]
        cuts = end - begin - 1
        count += cuts
        squares += cuts * cuts
        mass = 0.
        for p in range(begin, end):
            prefix_mass[p] = mass
            mass += nodes[order[p], 3]
        mass = 0.
        for p in range(end - 1, begin - 1, -1):
            mass += nodes[order[p], 3]
            suffix_mass[p] = mass

    size = (count * count - squares) // 2
    moves = np.empty((size, 4), dtype=np.int32)
    distance = np.empty(size)
    economic = np.full(size, -np.inf)
    merged = np.empty(order.size, dtype=np.int32)
    # Leave borderline loads to the canonical, forward-order mass check.
    capacity_cutoff = params[6] + STRICT_EPS + max(1., params[6]) * 1e-10
    index = overloaded = left_infeasible = 0
    for i in range(len(references)):
        a, b = offsets[i], offsets[i + 1]
        for j in range(i + 1, len(references)):
            c, d = offsets[j], offsets[j + 1]
            for k in range(a + 1, b):
                x, y = order[k - 1], order[k]
                for l in range(c + 1, d):
                    z, w = order[l - 1], order[l]
                    moves[index, 0] = i
                    moves[index, 1] = j
                    moves[index, 2] = k - a
                    moves[index, 3] = l - c
                    distance[index] = distances[x, y] + distances[z, w] - distances[x, w] - distances[z, y]
                    if max(prefix_mass[k] + suffix_mass[l], prefix_mass[l] + suffix_mass[k]) > capacity_cutoff:
                        overloaded += 1
                    else:
                        left, right = k - a, l - c
                        merged[:left] = order[a:k]
                        merged[left:left + d - l] = order[l:d]
                        source = _route_value(nodes, distances, params, merged, left + d - l)
                        if np.isfinite(source):
                            merged[:right] = order[c:l]
                            merged[right:right + b - k] = order[k:b]
                            destination = _route_value(nodes, distances, params, merged, right + b - k)
                            economic[index] = source + destination - references[i] - references[j]
                        else:
                            left_infeasible += 1
                    index += 1
    return moves, distance, economic, overloaded, left_infeasible


def pack(task, routes):
    options = core.JitOptions(task)
    offsets = np.asarray([0, *np.cumsum([len(r) for r in routes])], dtype=np.int32)
    order = np.fromiter((x for r in routes for x in r), dtype=np.int32)
    values = np.array([task.route(r).net_benefit for r in routes])
    return options.nodes, options.distances, options.params, order, offsets, values


def legacy_frontier(task, routes):
    nodes, distances, params, order, offsets, values = pack(task, routes)
    moves = np.array([(i, j, k, l) for i, r in enumerate(routes) for j, s in enumerate(routes)
                      if i < j for k in range(1, len(r)) for l in range(1, len(s))],
                     dtype=np.int32).reshape(-1, 4)
    distance, economic = local_scores(nodes, distances, params, order, moves, offsets, values)
    return moves, distance, economic, 0, 0


def fast_frontier(task, routes):
    return tail_scores(*pack(task, routes))


def proposals(task, routes, method):
    moves, distance, economic, _, _ = fast_frontier(task, routes)
    for index in np.argsort(-(distance if method == 'tail_distance' else economic), kind='stable'):
        i, j, k, l = map(int, moves[index])
        edited = list(routes)
        edited[i] = routes[i][:k] + routes[j][l:]
        edited[j] = routes[j][:l] + routes[i][k:]
        yield tuple(x for route in edited for x in route)


def measure(frontier, task, routes):
    task.route.cache_clear()
    started = perf_counter()
    moves, distance, economic, overloaded, left_infeasible = frontier(task, routes)
    order = np.argsort(-economic, kind='stable')
    return perf_counter() - started, (moves, distance, economic, order, overloaded, left_infeasible)


def benchmark(output, cpu):
    core.psutil.Process().cpu_affinity([cpu])
    panel = core.ExposedP10()
    jobs = registry()
    output.mkdir(parents=True, exist_ok=False)
    started = perf_counter()
    warm_task = core.staged.FreightDevTask(jobs[0][1])
    _, warm_scope, _, _, _, warm_parents = records(*jobs[0], panel)
    warm_routes = tuple(map(tuple, warm_parents[0][1]))
    with warm_scope:
        measure(legacy_frontier, warm_task, warm_routes)
        measure(fast_frontier, warm_task, warm_routes)
    warm_s = perf_counter() - started
    rows = []
    for kind, case, size in jobs:
        task, scope, source, geometry, _, parents = records(kind, case, size, panel)
        with scope:
            for phase, parent, value, _, _, _, _ in parents:
                routes = tuple(map(tuple, parent))
                audited = task.evaluate(routes, audit=True)
                if not audited['independently_audited'] or abs(audited['net_benefit_U'] - value) > 1e-6:
                    raise ValueError(f'Unexpected parent utility at {case}/{size}/{phase}')
                samples = [[], []]
                for repeat in range(7):
                    for index in (range(2) if (repeat + len(rows)) % 2 == 0 else (1, 0)):
                        fn = (legacy_frontier, fast_frontier)[index]
                        observed, result = measure(fn, task, routes)
                        samples[index].append(observed)
                        if index == 0:
                            legacy = result
                        else:
                            fast = result
                    if any(not np.array_equal(x, y) for x, y in zip(legacy[:4], fast[:4])):
                        raise ValueError(f'Changed candidate identity, score or order at {case}/{size}/{phase}')
                rows.append(dict(case=case, size=size, source=source, geometry=geometry, phase=phase,
                                 candidates=len(legacy[0]), capacity_rejections=fast[4], infeasible_left=fast[5],
                                 legacy_s=median(samples[0]), fast_s=median(samples[1]), samples_s=samples))
    summaries = {}
    for size in (100, 200, 500):
        group = [row for row in rows if row['size'] == size]
        old, new = (fmean(r[key] for r in group) for key in ('legacy_s', 'fast_s'))
        summaries[size] = dict(parents=len(group), candidates=sum(r['candidates'] for r in group),
                               capacity_rejections=sum(r['capacity_rejections'] for r in group),
                               infeasible_left=sum(r['infeasible_left'] for r in group),
                               legacy_s=old, fast_s=new, reduction=1-new/old)
    summary = dict(status='PASS', gate=summaries[500]['reduction'] >= .30, cpu=cpu, warm_s=warm_s,
                   wall_s=perf_counter()-started, summaries=summaries, rows=rows)
    write(output / 'summary.json', summary)
    print(summary['gate'], summaries, flush=True)


if __name__ == '__main__':
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument('--output', type=Path, required=True)
    parser.add_argument('--cpu', type=int, required=True)
    args = parser.parse_args()
    benchmark(args.output, args.cpu)
