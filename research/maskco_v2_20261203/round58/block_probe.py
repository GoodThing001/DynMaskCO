"""Probe directed contiguous-chain moves against audited economic tail swaps."""

import argparse
from collections import defaultdict
from pathlib import Path
from statistics import fmean
import sys
from time import perf_counter

HERE = Path(__file__).resolve().parent
sys.path.insert(0, str(HERE.parent / 'round55'))
from tail_frontier import core, np, pack, proposals, records, registry, write
from collect_actions import new_exact
from jit_alns import _route_value
from numba import njit

K = 32
EPS = 1e-6
ARMS = ('block_economic', 'block_distance', 'tail_economic')


@njit
def block_scores(nodes, distances, params, order, offsets, references):
    route_count = len(references)
    count = 0
    for source in range(route_count):
        source_size = offsets[source + 1] - offsets[source]
        places = len(order) - source_size + route_count - 1
        for length in (2, 3):
            if source_size > length:
                count += (source_size - length + 1) * places
    moves = np.empty((count, 5), dtype=np.int32)
    distance_gain = np.empty(count)
    economic_gain = np.full(count, -np.inf)
    changed = np.empty(len(order), dtype=np.int32)
    p = 0
    for source in range(route_count):
        a, b = offsets[source], offsets[source + 1]
        for length in (2, 3):
            if b-a <= length:
                continue
            for start in range(a, b-length+1):
                end = start+length
                left = order[start-1] if start > a else 0
                right = order[end] if end < b else 0
                first, last = order[start], order[end-1]
                removal = distances[left, first] + distances[last, right] - distances[left, right]
                changed[:start-a] = order[a:start]
                changed[start-a:b-a-length] = order[end:b]
                source_value = _route_value(nodes, distances, params, changed, b-a-length)
                for dest in range(route_count):
                    if dest == source:
                        continue
                    c, d = offsets[dest], offsets[dest+1]
                    for pos in range(c, d+1):
                        prev = order[pos-1] if pos > c else 0
                        next_node = order[pos] if pos < d else 0
                        insertion = distances[prev, first] + distances[last, next_node] - distances[prev, next_node]
                        moves[p, 0], moves[p, 1] = source, dest
                        moves[p, 2], moves[p, 3], moves[p, 4] = start-a, length, pos-c
                        distance_gain[p] = removal - insertion
                        if np.isfinite(source_value):
                            prefix = pos-c
                            changed[:prefix] = order[c:pos]
                            changed[prefix:prefix+length] = order[start:end]
                            changed[prefix+length:d-c+length] = order[pos:d]
                            value = _route_value(nodes, distances, params, changed, d-c+length)
                            economic_gain[p] = source_value + value - references[source] - references[dest]
                        p += 1
    return moves, distance_gain, economic_gain


def orders(routes, moves, distances, economics, use_economic):
    for index in np.argsort(-(economics if use_economic else distances), kind='stable'):
        source, dest, start, length, pos = map(int, moves[index])
        end = start+length
        edited = list(routes)
        edited[source] = routes[source][:start] + routes[source][end:]
        edited[dest] = routes[dest][:pos] + routes[source][start:end] + routes[dest][pos:]
        move = dict(cut=moves[index].tolist(), distance_gain=float(distances[index]),
                    economic_gain=float(economics[index]) if np.isfinite(economics[index]) else None)
        yield tuple(x for route in edited for x in route), move


def shortlist(task, parent_U, routes, candidates, unedited, reference_U, exact, shared):
    rows, seen = [], {unedited}
    started = perf_counter()
    for order, move in candidates:
        if order in seen:
            continue
        seen.add(order)
        if order not in shared:
            shared[order] = exact(task, order)
        audit = shared[order]
        value = audit['strict_U']
        if move and move['economic_gain'] is not None and value + EPS < parent_U + move['economic_gain']:
            raise ValueError('A local economic bound exceeds strict optimal Split')
        rows.append(dict(order=order, U=value, error_U=audit['audit_error_U'], move=move))
        if len(rows) == K:
            break
    best_U = max([reference_U, *(r['U'] for r in rows)])
    return dict(gain_U=best_U-reference_U, ranked_prefix=rows, calls=len(rows),
                positive=sum(r['U'] > reference_U+EPS for r in rows), wall_s=perf_counter()-started)


def run(output, cpu):
    core.psutil.Process().cpu_affinity([cpu])
    output.mkdir(parents=True, exist_ok=False)
    started = perf_counter()
    jobs = registry()
    panel = core.ExposedP10()
    warm, scope, _, _, _, parents = records(*jobs[0], panel)
    with scope:
        initial_routes = tuple(map(tuple, parents[-1][1]))
        block_scores(*pack(warm, initial_routes))
        next(proposals(warm, initial_routes, 'tail_economic'), None)
    warm_s = perf_counter()-started
    write(output/'plan.json', dict(cpu=cpu, jobs=jobs, arms=ARMS, K=K, warm_s=warm_s))
    rows = []
    for kind, case, size in jobs:
        task, scope, source, geometry, _, parents = records(kind, case, size, panel)
        with scope:
            _, parent, parent_U, *_ = parents[-1]
            routes = tuple(map(tuple, parent))
            audited = task.evaluate(routes, audit=True)
            if not audited['independently_audited'] or abs(audited['net_benefit_U']-parent_U) > EPS:
                raise ValueError('Terminal parent failed strict evaluation')
            exact = new_exact()
            unedited = tuple(x for route in routes for x in route)
            reference = exact(task, unedited)
            base = reference['strict_U']
            if base + EPS < parent_U:
                raise ValueError('Shared strict Split weakened the unedited parent')
            began = perf_counter()
            moves, distance, economic = block_scores(*pack(task, routes))
            block_screen_s = perf_counter() - began
            streams = (orders(routes, moves, distance, economic, True),
                       orders(routes, moves, distance, economic, False),
                       ((order, None) for order in proposals(task, routes, 'tail_economic')))
            shared = {}
            arms = {arm: shortlist(task, parent_U, routes, stream, unedited, base, exact, shared)
                    for arm, stream in zip(ARMS, streams)}
            result = dict(case=case, geometry=geometry, source=source, N=size, parent_U=parent_U,
                          unedited_U=base, block_candidates=len(moves), local_feasible=int(np.isfinite(economic).sum()),
                          block_screen_s=block_screen_s, independent_audits=2+len(shared), arms=arms)
            write(output/f'{core.key(case,size)}.json', result)
            rows.append({**result, 'arms': {a: v['gain_U'] for a, v in arms.items()}})
    summary = {}
    for size in (100, 200, 500):
        groups = defaultdict(list)
        for row in rows:
            if row['N'] == size:
                groups[row['geometry']].append(row['arms'])
        geometry = {key: {a:fmean(arm[a] for arm in records) for a in ARMS} for key, records in groups.items()}
        gains = {a:fmean(g[a] for g in geometry.values()) for a in ARMS}
        complement = [fmean(max(0., g['block_economic']-g['tail_economic']) for g in cell)
                      for cell in groups.values()]
        by_source = defaultdict(set)
        for row in rows:
            if row['N'] == size:
                by_source[row['source']].add(row['geometry'])
        source_gains = {s:{a:fmean(geometry[g][a] for g in sorted(keys)) for a in ARMS}
                        for s, keys in by_source.items()}
        summary[size] = dict(gain_U=gains, geometry=geometry, complement_U=fmean(complement),
                             complement_mothers=sum(g>EPS for g in complement), by_source=source_gains)
    gate = any(s['complement_mothers'] >= 2 and s['complement_U'] >= 1. for n,s in summary.items() if n > 100)
    result = dict(status='COMPLETE', cpu=cpu, K=K, gate=gate, warm_s=warm_s, wall_s=perf_counter()-started,
                  independent_audits=sum(r['independent_audits'] for r in rows), summary=summary, rows=rows)
    write(output/'summary.json', result)
    print(gate, {n:(s['gain_U'],s['complement_U'],s['complement_mothers']) for n,s in summary.items()})


if __name__ == '__main__':
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument('--output', type=Path, required=True)
    parser.add_argument('--cpu', type=int, required=True)
    args = parser.parse_args()
    run(args.output, args.cpu)
