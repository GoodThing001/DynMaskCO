"""Same-clock tail split and local flexible-count screening."""
from collections import Counter
from itertools import combinations
import json
import math
from pathlib import Path
import sys
import time
import traceback

from kernel import EPS, best_cover, columns, prefix_guard, save
from round02_kernel import PER_ARM, charge, cover_pair, disjoint_pack, local_move, rank_groups

ARMS = ('SPLIT', 'FIXED2', 'FLEX')


def evaluate(task, routes, counts, *, audit):
    charge(counts, 'strict_requests', len(routes))
    counts['strict_evaluations'] += len(routes)
    if audit:
        charge(counts, 'independent', len(routes))
    task.route.cache_clear()
    return task.evaluate(routes, audit=audit)


def tail_split(task, routes, value, counts, cutoff, audit_cutoff):
    from c_search import frozen_bounds
    from split_core import Budget, SplitDeadline, SplitWork, StrictArcProvider, economic_split

    work = SplitWork()
    budget = Budget(cutoff)

    def route_cost(route):
        charge(counts, 'strict_requests', 1)
        misses = task.route.cache_info().misses
        try:
            return task.route(route)
        finally:
            key = 'strict_evaluations' if task.route.cache_info().misses > misses else 'cache_hits'
            counts[key] += 1

    try:
        _, _, result = economic_split(routes, 'S_C', StrictArcProvider(route_cost, budget, work),
                                      expected=tuple(range(1, 101)), budget=budget, work=work,
                                      bounds=frozen_bounds(task))
    except SplitDeadline:
        return routes, value, False
    if not math.isclose(value, result.original_value, rel_tol=0, abs_tol=EPS):
        raise ValueError('tail Split source score mismatch')
    if result.value <= value + EPS or time.perf_counter() >= cutoff:
        return routes, value, False
    audit = evaluate(task, result.routes, counts, audit=True)
    if not math.isclose(audit['net_benefit_U'], result.value, rel_tol=0, abs_tol=EPS):
        raise ValueError('tail Split strict audit disagrees with DAG')
    if time.perf_counter() > audit_cutoff:
        return routes, value, False
    return tuple(map(tuple, result.routes)), audit['net_benefit_U'], True


def shuffles(first, second):
    for positions in combinations(range(len(first) + len(second)), len(first)):
        a, b = iter(first), iter(second)
        occupied = set(positions)
        yield tuple(next(a) if i in occupied else next(b) for i in range(len(first) + len(second)))


def flexible_move(task, routes, scores, group, guard, memo, counts, stop, deadline):
    customers = sorted(c for i in group for c in routes[i])
    bit = {c: 1 << i for i, c in enumerate(customers)}
    sources = tuple(tuple((c, bit[c]) for c in routes[i]) for i in group)
    full = (1 << len(customers)) - 1
    original = tuple((sum(bit[c] for c in routes[i]), routes[i], scores[i]) for i in group)
    baseline = math.fsum(v for _, _, v in original)
    best = {mask: (score, route) for mask, route, score in original}
    attempts = 0
    generation_deadline = min(deadline - 0.004, time.perf_counter() + 0.045)

    def exhausted():
        return attempts >= 8_000 or stop() or time.perf_counter() >= generation_deadline

    def offer(route, mask, rejected=False):
        nonlocal attempts
        attempts += 1
        counts['prefixes'] += 1
        if rejected:
            counts['pruned'] += 1
            return
        charge(counts, 'strict_requests', 1)
        if route in memo:
            counts['cache_hits'] += 1
        else:
            counts['strict_evaluations'] += 1
            result = task.model.route(route)
            memo[route] = result.net_benefit if result.feasible else None
        value = memo[route]
        if time.perf_counter() < generation_deadline and value is not None:
            if mask not in best or value > best[mask][0]:
                best[mask] = (value, route)

    # Keep common breadth-first ordering before trying full interleavings.
    for route, mask, rejected in columns(sources, 2, guard, exhausted):
        offer(route, mask, rejected)
    for route in shuffles(*(routes[i] for i in group)):
        if exhausted():
            break
        offer(route, full)
    replacement, value = cover_pair(best, full, original, deadline)
    if full in best and best[full][0] > value + EPS:
        value, replacement = best[full][0], (best[full][1],)
    three, value3, _ = best_cover(best, full, original, pairs_only=False, deadline=deadline)
    if value3 > value + EPS:
        replacement, value = three, value3
    if value <= baseline + EPS or time.perf_counter() >= deadline:
        return None
    common = {routes[i] for i in group} & set(replacement)
    changed = sum(1 << i for i in group if routes[i] not in common)
    return changed, value - baseline, tuple(r for r in replacement if r not in common)


def arm_run(task, routes, u, arm, counts):
    begin = time.perf_counter()
    before = counts.copy()
    task.route.cache_clear()
    routes, value, changed = tail_split(task, routes, u, counts, begin + 0.12, begin + 0.16)
    split_gain = value - u
    groups, moves, selection = [], [], []
    endpoint, late = None, False
    start_vehicles = len(routes)
    if arm != 'SPLIT':
        scores = []
        for route in routes:
            charge(counts, 'strict_requests', 1)
            misses = task.route.cache_info().misses
            scored = task.route(route)
            key = 'strict_evaluations' if task.route.cache_info().misses > misses else 'cache_hits'
            counts[key] += 1
            scores.append(scored.net_benefit)
        losses = [task.model.price * sum(task.ins['nodes'][c][3] for c in r) - score
                  for r, score in zip(routes, scores, strict=True)]
        guard = prefix_guard(task.model)
        groups = rank_groups(task, routes, losses, pairs_only=True, deadline=begin + 1.37)
        memo = dict(zip(routes, scores, strict=True))

        def exhausted():
            return counts['strict_requests'] - before['strict_requests'] >= PER_ARM

        move_function = flexible_move if arm == 'FLEX' else local_move
        for group in groups[:128]:
            if exhausted() or time.perf_counter() >= begin + 1.366:
                break
            move = move_function(task, routes, scores, group, guard, memo, counts, exhausted,
                                 min(time.perf_counter() + 0.055, begin + 1.37))
            if move is not None:
                moves.append(move)
        selection, _, _ = disjoint_pack(moves, single=False, deadline=begin + 1.44)
        if selection and time.perf_counter() < begin + 1.44:
            mask = 0
            added = []
            for bit, _, new_routes in selection:
                if bit & mask:
                    raise ValueError('packing overlap')
                mask |= bit
                added.extend(new_routes)
            final = tuple(r for i, r in enumerate(routes) if not mask & (1 << i)) + tuple(added)
            endpoint = evaluate(task, final, counts, audit=True)
            expected = math.fsum((value, *(m[1] for m in selection)))
            if not math.isclose(endpoint['net_benefit_U'], expected, rel_tol=0, abs_tol=EPS):
                raise ValueError('flexible packed move gain mismatch')
            late = time.perf_counter() > begin + 1.50
            if not late:
                value = endpoint['net_benefit_U']
    return dict(arm=arm, gain_U=value - u, split_gain_U=split_gain, split_accepted=changed,
                selected=selection if endpoint and not late else [], late=late,
                vehicle_change_from_split=0 if endpoint is None or late else endpoint['used_vehicles'] - start_vehicles,
                endpoint=endpoint if not late else None, elapsed_s=time.perf_counter() - begin,
                counts={k: counts[k] - before[k] for k in counts})


def main(workspace, out):
    started = time.perf_counter()
    counts, completed, identity = Counter(), 0, None
    try:
        plan = json.loads((workspace / 'plan.json').read_text())
        sys.path.insert(0, str(Path(plan['frozen_root']) / 'C-VRP_Cold-chainVehicleRoutingProblem/scripts/static_profit'))
        from experiment_scope import Scope, restricted_scope, require_operation
        from profit_core import ProfitTask

        scope = Scope.from_dict(json.loads((workspace / 'scope.json').read_text()))
        with restricted_scope(scope), (out / 'records.jsonl').open('x', encoding='utf8') as stream:
            require_operation('search')
            for record in plan['sources']:
                identity = record['id']
                task = ProfitTask(record['case'], fold=0, role='train')
                live = task.identity()
                if any(live[k] != record['task'][k] for k in ('source_sha256', 'geometry_sha256', 'model_sha256', 'condition')):
                    raise ValueError('archive identity mismatch')
                routes = tuple(map(tuple, record['routes']))
                initial = evaluate(task, routes, counts, audit=True)
                for k in ('net_benefit_U', 'quality_loss_value_U', 'distance_km', 'refrigeration_cost_U'):
                    if not math.isclose(initial[k], record['score'][k], rel_tol=0, abs_tol=EPS):
                        raise ValueError('archive strict source mismatch ' + k)
                u = initial['net_benefit_U']
                results = [arm_run(task, routes, u, arm, counts)
                           for arm in ARMS[completed % 3:] + ARMS[:completed % 3]]
                row = dict(id=identity, case=record['case'], seed=record['seed'], geometry=record['geometry'],
                           u58_5=u, u60_archive=record['u60_archive'], results=results, cumulative=dict(counts))
                stream.write(json.dumps(row, allow_nan=False) + '\n')
                stream.flush()
                completed += 1
        save(out / 'completion.json', dict(status='COMPLETE', sources=completed, counts=dict(counts),
                                           elapsed_s=time.perf_counter() - started))
    except BaseException:
        save(out / 'failure.json', dict(status='NOT_COMPLETE', source=identity, complete=completed, counts=dict(counts),
                                       elapsed_s=time.perf_counter() - started, traceback=traceback.format_exc()))
        raise


if __name__ == '__main__':
    main(Path(sys.argv[1]), Path(sys.argv[2]))
