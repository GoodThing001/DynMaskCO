"""Sparse two-layer seam pricing with a bounded deterministic matching pass."""

from functools import lru_cache
import inspect
from time import perf_counter

import v2_arms as base
import reuse_hierarchy as reuse
from fused_seams import fused_edges, njit, np

NEIGHBORS = 6
ROTATIONS = 4


@lru_cache(maxsize=1)
def seam_kernel():
    """Restrict the existing strict seam-pricing kernel to the proposed edges."""
    original = fused_edges.py_func
    source = inspect.getsource(original)
    whole = 'wait_bounds=None):'
    seam = 'if left == right:'
    if source.count(whole) != 1 or source.count(seam) != 1:
        raise ValueError('Frozen seam-price contract differs')
    source = source.replace(whole, 'adjacent, wait_bounds=None):')
    source = source.replace(seam, 'if not adjacent[left, right]:')
    namespace = dict(original.__globals__)
    exec(compile(source, inspect.getsourcefile(original), 'exec'), namespace)
    return namespace['fused_edges']


def families(blocks):
    output = []
    for route in blocks:
        offsets = tuple(i*len(route)//min(ROTATIONS, len(route))
                        for i in range(min(ROTATIONS, len(route))))
        unique = {}
        for direct, order in enumerate((route, route[::-1])):
            for start in offsets:
                unique.setdefault(order[start:]+order[:start], (direct, start))
        output.append(tuple((order, *move) for order, move in unique.items()))
    return tuple(output)


def neighbor_edges(blocks, roads):
    customers = np.fromiter((c for r in blocks for c in r), dtype=np.intp)
    starts = np.r_[0, np.cumsum([len(r) for r in blocks])[:-1]]
    cross = roads[np.ix_(customers, customers)]
    distance = np.minimum.reduceat(np.minimum.reduceat(cross, starts, axis=0), starts, axis=1)
    np.fill_diagonal(distance, np.inf)
    neighbors = np.argsort(distance, axis=1, kind='stable')[:, :min(NEIGHBORS, len(blocks)-1)]
    chosen = np.zeros(distance.shape, dtype=np.bool_)
    chosen[np.arange(len(blocks))[:, None], neighbors] = True
    return np.ascontiguousarray(chosen | chosen.T)


@njit
def bounded_matching(directed):
    weights = np.maximum(directed, directed.T)
    weights = np.maximum(weights, 0.)
    n = len(weights)
    chosen = np.full(n, -1, dtype=np.int32)
    upper = np.triu(weights, 1).flatten()
    order = np.argsort(-upper, kind='mergesort')
    for a in order:
        i, j = a // n, a % n
        if upper[a] <= 1e-6:
            break
        if chosen[i] < 0 and chosen[j] < 0:
            chosen[i], chosen[j] = j, i
    # A two-edge exchange can improve the greedy pairing in one bounded sweep.
    for i in range(n):
        a = chosen[i]
        best, selected = 1e-6, -1
        for j in range(n):
            if j == i or j == a or weights[i, j] <= 1e-6:
                continue
            b = chosen[j]
            delta = weights[i, j]
            if a >= 0:
                delta -= weights[i, a]
            if b >= 0:
                delta -= weights[j, b]
            if a >= 0 and b >= 0:
                delta += weights[a, b]
            if delta > best:
                best, selected = delta, j
        if selected >= 0:
            j, b = selected, chosen[selected]
            chosen[i], chosen[j] = j, i
            if a >= 0:
                chosen[a] = -1
            if b >= 0:
                chosen[b] = -1
            if a >= 0 and b >= 0 and weights[a, b] > 1e-6:
                chosen[a], chosen[b] = b, a
    return chosen


def layer(blocks, refs, args):
    started = perf_counter()
    variants = families(blocks)
    order, offsets, reference, starts = reuse.pack_variants(variants, refs)
    prefix, suffix, waits = reuse.exact_terms(*args, order, offsets)
    solo = prefix[np.arange(len(reference)), np.diff(offsets)] - reference
    best = np.asarray([a + np.argmax(solo[a:b]) for a, b in zip(starts, starts[1:])])
    gains = solo[best]
    adjacent = neighbor_edges(blocks, args[1])
    weights, pairs, _, _ = seam_kernel()(*args, order, offsets, reference, starts, prefix, suffix,
                                        gains, adjacent, waits)
    matched_at = perf_counter()
    chosen = bounded_matching(weights)
    paired = perf_counter()
    flat = tuple(v[0] for group in variants for v in group)
    values = refs + gains
    output, prices = [], []
    for i, j in enumerate(chosen):
        if j < 0:
            output.append(flat[best[i]])
            prices.append(values[i])
        elif i < j:
            a, b = (i, j) if weights[i, j] >= weights[j, i] else (j, i)
            left, right = pairs[a, b]
            output.append(flat[left]+flat[right])
            prices.append(values[i]+values[j]+weights[a, b])
    return tuple(output), np.asarray(prices), matched_at-started+perf_counter()-paired, paired-matched_at


def candidate(task, parent, exact, started, deadline, indexed):
    opened = perf_counter()
    if opened >= deadline:
        return None
    routes = parent['routes']
    args = indexed.nodes, indexed.distances, indexed.params
    refs = np.asarray([task.route(r).net_benefit for r in routes])
    values_at = perf_counter()
    first, first_refs, build1, match1 = layer(routes, refs, args)
    if perf_counter() >= deadline:
        return None
    second, second_refs, build2, match2 = layer(first, first_refs, args)
    if second_refs.sum() < first_refs.sum() - base.EPS:
        raise ValueError('The second layer lost the first feasible certificate')
    priced_at = perf_counter()
    if priced_at >= deadline:
        return None
    result = exact(task, tuple(c for route in second for c in route))
    finished = perf_counter()
    if result['strict_U'] < second_refs.sum() - base.EPS:
        raise ValueError('Strict Split is below the sparse graph certificate')
    return dict(routes=result['routes'], U=result['strict_U'], global_elapsed_s=finished-started,
                origin='graph', latency_s=finished-opened,
                stages_s={'build': values_at-opened+build1+build2, 'match': match1+match2,
                          'strict': finished-priced_at},
                first_gain_U=float(first_refs.sum()-parent['U']),
                second_gain_U=float(second_refs.sum()-parent['U']))


def graph_worker(connection, row):
    from native_size import ProjectionTask

    task = ProjectionTask(row)
    with base.core.operation_scope(task):
        indexed = base.core.JitOptions(task)
        exact = base.exact_for(base.load_split(), task, indexed)
        initial = task.initial()
        value = task.evaluate(initial, audit=True)['net_benefit_U']
        candidate(task, dict(routes=initial, U=value), exact, perf_counter(), float('inf'), indexed)
        task.route.cache_clear()
        connection.send('ready')
        while True:
            request = connection.recv()
            if request is None:
                break
            parent, started, deadline = request
            task.route.cache_clear()
            connection.send(candidate(task, parent, exact, started, deadline, indexed))
    connection.close()
