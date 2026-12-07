"""Budgeted tail polishing over disjoint fixed-count route groups."""
from collections import Counter
from itertools import combinations
import json
import math
from pathlib import Path
import sys
import time
import traceback

from kernel import EPS, best_cover, columns, prefix_guard, save, schedule
from fixed_count_regroup import CanonicalSchedule, Stop, uniform_service_cost_floor

ARMS = ('PAIR_PACK', 'BEST3', 'PACK3')
PER_ARM = 80_000
LIMITS = {'strict_requests': 18_400_000, 'independent': 32_000}


def charge(counts, pool, value):
    if counts[pool] + value > LIMITS[pool]:
        raise RuntimeError(f'{pool} limit')
    counts[pool] += value


def rank_groups(task, routes, cost, *, pairs_only, deadline):
    d = task.ins['distance']
    distances = {}
    for i, j in combinations(range(len(routes)), 2):
        if time.perf_counter() >= deadline:
            return []
        distances[i, j] = min(d[a][b] for a in routes[i] for b in routes[j])
    groups = set()
    for i in range(len(routes)):
        nearby = sorted((distances[min(i, j), max(i, j)], j)
                        for j in range(len(routes)) if j != i)[:4]
        groups.update(tuple(sorted((i, j))) for _, j in nearby)
        if not pairs_only:
            groups.update(tuple(sorted((i, j, k))) for (_, j), (_, k) in combinations(nearby, 2))
    ranked = []
    for group in sorted(groups):
        if time.perf_counter() >= deadline:
            break
        customers = sorted(c for i in group for c in routes[i])
        if len(customers) > 10:
            continue
        rules = schedule(task.model, customers, CanonicalSchedule, Stop, float)
        floor = uniform_service_cost_floor(rules, customers, len(group))
        priority = (sum(cost[i] for i in group) - float(floor)) / len(customers) if floor is not None else 0.0
        ranked.append((-priority, group))
    return [group for _, group in sorted(ranked)]


def cover_pair(best, full, original, deadline):
    routes = tuple(r for _, r, _ in original)
    score = math.fsum(v for _, _, v in original)
    for mask, (value, route) in best.items():
        if time.perf_counter() >= deadline:
            break
        if not mask & 1:
            continue
        other = best.get(full ^ mask)
        if other is not None and value + other[0] > score + EPS:
            score, routes = value + other[0], (route, other[1])
    return routes, score


def local_move(task, routes, scores, group, guard, memo, counts, stop, deadline):
    customers = sorted(c for i in group for c in routes[i])
    bit = {c: 1 << i for i, c in enumerate(customers)}
    sources = tuple(tuple((c, bit[c]) for c in routes[i]) for i in group)
    original = tuple((sum(bit[c] for c in routes[i]), routes[i], scores[i]) for i in group)
    baseline = math.fsum(v for _, _, v in original)
    best = {mask: (score, route) for mask, route, score in original}
    attempts = 0
    generation_deadline = min(deadline - 0.004, time.perf_counter() + 0.045)

    def exhausted():
        return attempts >= 8_000 or stop() or time.perf_counter() >= generation_deadline

    for route, mask, rejected in columns(sources, len(group), guard, exhausted):
        attempts += 1
        counts['prefixes'] += 1
        if rejected:
            counts['pruned'] += 1
            continue
        charge(counts, 'strict_requests', 1)
        if route in memo:
            counts['cache_hits'] += 1
        else:
            counts['strict_evaluations'] += 1
            evaluated = task.model.route(route)
            memo[route] = evaluated.net_benefit if evaluated.feasible else None
        value = memo[route]
        if time.perf_counter() >= generation_deadline:
            break
        if value is not None and (mask not in best or value > best[mask][0]):
            best[mask] = (value, route)
    full = (1 << len(customers)) - 1
    if len(group) == 2:
        replacement, value = cover_pair(best, full, original, deadline)
    else:
        replacement, value, _ = best_cover(best, full, original, pairs_only=False, deadline=deadline)
    if value <= baseline + EPS or time.perf_counter() >= deadline:
        return None
    unchanged = {routes[i] for i in group} & set(replacement)
    changed = sum(1 << i for i in group if routes[i] not in unchanged)
    return changed, value - baseline, tuple(r for r in replacement if r not in unchanged)


def disjoint_pack(moves, *, single, deadline):
    # Each move covers exactly the customers of the original routes in its mask.
    best_by_mask = {}
    for mask, gain, routes in moves:
        if mask not in best_by_mask or gain > best_by_mask[mask][1]:
            best_by_mask[mask] = (mask, gain, routes)
    ordered = sorted(best_by_mask.values(), key=lambda m: (-m[1], m[0], m[2]))
    if single:
        return ordered[:1], True, 0
    used, winner = 0, []
    for move in ordered:
        if not used & move[0]:
            winner.append(move)
            used |= move[0]
    best_gain = math.fsum(m[1] for m in winner)
    tail = [0.0] * (len(ordered) + 1)
    for index in range(len(ordered) - 1, -1, -1):
        tail[index] = tail[index + 1] + ordered[index][1]
    nodes = 0
    completed = True

    def visit(index, occupied, gain, selected):
        nonlocal best_gain, winner, nodes, completed
        if time.perf_counter() >= deadline:
            completed = False
            return
        nodes += 1
        if gain > best_gain + EPS:
            best_gain, winner = gain, list(selected)
        if index == len(ordered) or gain + tail[index] <= best_gain + EPS:
            return
        move = ordered[index]
        if not occupied & move[0]:
            visit(index + 1, occupied | move[0], gain + move[1], (*selected, move))
        if completed:
            visit(index + 1, occupied, gain, selected)

    visit(0, 0, 0.0, ())
    return winner, completed, nodes


def polish(task, routes, scores, losses, original_u, arm, counts):
    start = time.perf_counter()
    moves_end, pack_end, deadline = (start + d for d in (1.37, 1.44, 1.50))
    before = counts.copy()
    memo = dict(zip(routes, scores, strict=True))
    guard = prefix_guard(task.model)
    groups = rank_groups(task, routes, losses, pairs_only=arm == 'PAIR_PACK', deadline=moves_end)
    moves, tried = [], 0

    def stop():
        return counts['strict_requests'] - before['strict_requests'] >= PER_ARM

    for group in groups:
        if tried == 128 or time.perf_counter() >= moves_end - 0.004 or stop():
            break
        tried += 1
        item = local_move(task, routes, scores, group, guard, memo, counts, stop,
                          min(moves_end, time.perf_counter() + 0.055))
        if item is not None:
            moves.append(item)
    selection, pack_complete, pack_nodes = disjoint_pack(moves, single=arm == 'BEST3', deadline=pack_end)
    accepted, late = None, False
    if selection and time.perf_counter() < pack_end:
        touched = 0
        new_routes = []
        for mask, _, changed in selection:
            if mask & touched:
                raise ValueError('packing reused an original route')
            touched |= mask
            new_routes.extend(changed)
        candidate = tuple(r for i, r in enumerate(routes) if not (touched & (1 << i))) + tuple(new_routes)
        if len(candidate) != len(routes):
            raise ValueError('packing changed the route count')
        charge(counts, 'strict_requests', len(routes))
        counts['strict_evaluations'] += len(routes)
        charge(counts, 'independent', len(routes))
        task.route.cache_clear()
        audit = task.evaluate(candidate, audit=True)
        delta = audit['net_benefit_U'] - original_u
        if not math.isclose(delta, math.fsum(m[1] for m in selection), rel_tol=0, abs_tol=EPS):
            raise ValueError('packing does not reproduce the audited solution gain')
        late = time.perf_counter() > deadline
        if not late:
            accepted = audit
    return dict(arm=arm, gain_U=0.0 if accepted is None else accepted['net_benefit_U'] - original_u,
                elapsed_s=time.perf_counter() - start, tried=tried, available=len(groups),
                improving=len(moves), selected=selection if accepted else [],
                best_single_U=max((m[1] for m in moves), default=0.0), late=late,
                cover=pack_complete, pack_nodes=pack_nodes, endpoint=accepted,
                counts={k: counts[k] - before[k] for k in counts})


def main(workspace, out):
    start = time.perf_counter()
    counts = Counter()
    complete = 0
    identity = None
    try:
        plan = json.loads((workspace / 'plan.json').read_text(encoding='utf8'))
        sys.path.insert(0, str(Path(plan['frozen_root']) / 'C-VRP_Cold-chainVehicleRoutingProblem/scripts/static_profit'))
        from experiment_scope import Scope, require_operation, restricted_scope
        from profit_core import ProfitTask

        scope = Scope.from_dict(json.loads((workspace / 'scope.json').read_text(encoding='utf8')))
        with restricted_scope(scope), (out / 'records.jsonl').open('x', encoding='utf8') as stream:
            require_operation('search')
            for record in plan['sources']:
                identity = record['id']
                task = ProfitTask(record['case'], fold=0, role='train')
                observed = task.identity()
                for key in ('source_sha256', 'geometry_sha256', 'model_sha256', 'condition'):
                    if observed[key] != record['task'][key]:
                        raise ValueError(f'{identity} archive identity mismatch for {key}')
                routes = tuple(map(tuple, record['routes']))
                charge(counts, 'strict_requests', len(routes))
                counts['strict_evaluations'] += len(routes)
                charge(counts, 'independent', len(routes))
                audited = task.evaluate(routes, audit=True)
                for key in ('net_benefit_U', 'quality_loss_value_U', 'distance_km', 'refrigeration_cost_U'):
                    if not math.isclose(audited[key], record['score'][key], rel_tol=0, abs_tol=EPS):
                        raise ValueError(f'{identity} archived {key} mismatch')
                charge(counts, 'strict_requests', len(routes))
                counts['cache_hits'] += len(routes)
                scores = tuple(task.route(r).net_benefit for r in routes)
                losses = tuple(task.model.price * sum(task.ins['nodes'][c][3] for c in r) - v
                               for r, v in zip(routes, scores, strict=True))
                results = [polish(task, routes, scores, losses, audited['net_benefit_U'], arm, counts)
                           for arm in ARMS[complete % 3:] + ARMS[:complete % 3]]
                row = dict(id=identity, case=record['case'], seed=record['seed'], geometry=record['geometry'],
                           u58_5=audited['net_benefit_U'], u60_archive=record['u60_archive'],
                           results=results, cumulative=dict(counts))
                stream.write(json.dumps(row, allow_nan=False) + '\n')
                stream.flush()
                complete += 1
        save(out / 'completion.json', dict(status='COMPLETE', sources=complete, counts=dict(counts),
                                           elapsed_s=time.perf_counter() - start))
    except BaseException:
        save(out / 'failure.json', dict(status='NOT_COMPLETE', source=identity, complete=complete,
                                       counts=dict(counts), elapsed_s=time.perf_counter() - start,
                                       traceback=traceback.format_exc()))
        raise


if __name__ == '__main__':
    main(Path(sys.argv[1]), Path(sys.argv[2]))
