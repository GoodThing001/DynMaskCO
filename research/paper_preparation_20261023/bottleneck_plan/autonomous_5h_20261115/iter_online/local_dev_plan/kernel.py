"""Same-incumbent, single-core screening on the already released train fold."""
from collections import Counter, deque
from fractions import Fraction
from itertools import combinations, islice
import json
import math
from pathlib import Path
import sys
import time
import traceback

ARMS = ('PAIR', 'TRIPLE', 'PREFIX')
SECONDS = 0.5
PREFIX_CAP = 8_000
LIMITS = {'strict': 2_100_000, 'independent': 32_000}
EPS = 1e-7


def save(path, value):
    with path.open('x', encoding='utf8') as stream:
        json.dump(value, stream, ensure_ascii=False, allow_nan=False, indent=2)


def charge(counts, pool, value):
    if counts[pool] + value > LIMITS[pool]:
        raise RuntimeError(f'{pool} request limit')
    counts[pool] += value


def schedule(model, customers, cls, stop_cls, scalar):
    rows, distances = model.ins['nodes'], model.ins['distance']
    stops = {i: stop_cls(*map(scalar, (rows[i][4], rows[i][5], rows[i][6], rows[i][3]))) for i in customers}
    arcs = {(i, j): scalar(distances[i][j]) for i in (0, *customers) for j in (0, *customers) if i != j}
    return cls(stops, arcs, *map(scalar, (rows[0][4], rows[0][5], model.c['routing']['capacity_kg'],
               model.c['routing']['speed_km_per_min'], model.rate, model.minimum, model.price,
               model.c['money']['distance_U_per_km'], model.cold)))


def select_triplet(model, routes, route_costs, cls, stop_cls, floor):
    d = model.ins['distance']
    distances = {(i, j): min(d[a][b] for a in routes[i] for b in routes[j])
                 for i, j in combinations(range(len(routes)), 2)}
    groups = set()
    for i in range(len(routes)):
        nearby = sorted((distances[min(i, j), max(i, j)], j)
                        for j in range(len(routes)) if j != i)[:3]
        groups.update(tuple(sorted((i, j, k))) for (_, j), (_, k) in combinations(nearby, 2))
    choices = []
    for group in sorted(groups):
        customers = sorted(c for i in group for c in routes[i])
        if len(customers) > 10:
            continue
        rules = schedule(model, customers, cls, stop_cls, float)
        bound = floor(rules, customers, 3)
        if bound is not None:
            # A floating lower bound determines group order only.
            potential = (sum(route_costs[i] for i in group) - float(bound)) / len(customers)
            choices.append((-potential, tuple(routes[i] for i in group), group))
    return min(choices)[2] if choices else None


def columns(sources, n, prefix_guard=None, clock=lambda: False):
    """Breadth first over all source-order-preserving nonempty routes."""
    initial = None if prefix_guard is None else prefix_guard[0]
    queue = deque([((), 0, (0,) * len(sources), 0, initial)])
    max_length = sum(map(len, sources)) - len(sources) + 1
    while queue and not clock():
        route, mask, positions, used_chains, prefix = queue.popleft()
        for index, chain in enumerate(sources):
            used = used_chains | (1 << index)
            if used.bit_count() > n:
                continue
            for j in range(positions[index], len(chain)):
                if clock():
                    return
                customer, bit = chain[j]
                child = route + (customer,)
                updated = None if prefix_guard is None else prefix_guard[1](prefix, customer)
                rejected = prefix_guard is not None and updated is None
                yield child, mask | bit, rejected
                if not rejected and len(child) < max_length:
                    following = positions[:index] + (j + 1,) + positions[index + 1:]
                    queue.append((child, mask | bit, following, used, updated))


def prefix_guard(model):
    rows, d = model.ins['nodes'], model.ins['distance']
    capacity = model.c['routing']['capacity_kg']
    # This guard is used only at the validated scale and unit speed. The
    # margins cover the frozen evaluator tolerance and double rounding.
    if (model.c['routing']['speed_km_per_min'] != 1 or not 0 < model.rate < 0.01
            or any(abs(row[k]) > 1e5 for row in rows for k in (3, 4, 5, 6))
            or max(map(max, d)) > 1e5):
        raise ValueError('numeric range outside prefix guard contract')

    def extend(prefix, customer):
        last, elapsed, latest, release, demand = prefix
        _, _, _, load, opening, closing, service = rows[customer]
        demand += load
        elapsed += d[last][customer]
        upper = closing - elapsed
        latest = min(latest, upper)
        release = max(release, opening - elapsed)
        if demand > capacity + 1e-5 or release > upper + 1e-5 or latest < rows[0][4] - 1e-5:
            return None
        elapsed += service
        age_lower = elapsed + max(0, release - latest)
        if model.rate * age_lower > 1 - model.minimum + 1e-6:
            return None
        return customer, elapsed, latest, release, demand

    return (0, 0.0, rows[0][5], -math.inf, 0.0), extend


def best_cover(best, full, original, *, pairs_only, deadline):
    winner = tuple(route for _, route, _ in original)
    score = math.fsum(value for _, _, value in original)
    masks = sorted(best)
    fixed = {mask: (value, route) for mask, route, value in original}
    first = sorted(fixed) if pairs_only else [mask for mask in masks if mask & 1]
    for mask in first:
        entry = fixed[mask] if pairs_only else best[mask]
        rest = full ^ mask
        pivot = rest & -rest
        other = (rest - 1) & rest
        while other:
            if time.perf_counter() >= deadline:
                return winner, score, False
            if other & pivot:
                a, b = best.get(other), best.get(rest ^ other)
                if a is not None and b is not None:
                    candidate_score = math.fsum((entry[0], a[0], b[0]))
                    if candidate_score > score + EPS:
                        winner, score = (entry[1], a[1], b[1]), candidate_score
            other = (other - 1) & rest
    return winner, score, True


def replay(task, original_routes, original_scores, original_u, group, arm, guard, counts):
    begin = time.perf_counter()
    generation_deadline, cover_deadline, deadline = (begin + x for x in (0.40, 0.46, SECONDS))
    customers = sorted(c for i in group for c in original_routes[i])
    bit = {c: 1 << i for i, c in enumerate(customers)}
    sources = tuple(tuple((c, bit[c]) for c in original_routes[i]) for i in group)
    original = tuple((sum(bit[c] for c in original_routes[i]), original_routes[i], original_scores[i].net_benefit)
                     for i in group)
    best = {mask: (score, route) for mask, route, score in original}
    before = counts.copy()
    attempts = pruned = 0

    def exhausted():
        return attempts >= PREFIX_CAP or time.perf_counter() >= generation_deadline

    for route, mask, rejected in columns(sources, 2 if arm == 'PAIR' else 3,
                                          guard if arm == 'PREFIX' else None, exhausted):
        attempts += 1
        if rejected:
            pruned += 1
            continue
        charge(counts, 'strict', 1)
        scored = task.model.route(route)
        if time.perf_counter() >= generation_deadline:
            break
        if scored.feasible and (mask not in best or scored.net_benefit > best[mask][0]):
            best[mask] = (scored.net_benefit, route)
    proposed, value, cover_complete = best_cover(best, (1 << len(customers)) - 1, original,
                                                  pairs_only=arm == 'PAIR', deadline=cover_deadline)
    audited, late = None, False
    gain = 0.0
    if value > math.fsum(score for _, _, score in original) + EPS and time.perf_counter() < cover_deadline:
        candidate = tuple(r for i, r in enumerate(original_routes) if i not in group) + proposed
        charge(counts, 'strict', len(candidate))
        charge(counts, 'independent', len(candidate))
        task.route.cache_clear()
        audited = task.evaluate(candidate, audit=True)
        group_gain = value - math.fsum(score for _, _, score in original)
        if not math.isclose(audited['net_benefit_U'] - original_u, group_gain, rel_tol=0, abs_tol=EPS):
            raise ValueError('regroup delta differs from strict audited whole solution')
        late = time.perf_counter() > deadline
        if not late:
            gain = audited['net_benefit_U'] - original_u
    return dict(arm=arm, gain_U=gain, elapsed_s=time.perf_counter() - begin, prefixes=attempts,
                strict=counts['strict'] - before['strict'], independent=counts['independent'] - before['independent'],
                pruned=pruned, cover_complete=cover_complete, late=late,
                candidate=proposed if audited and not late else None, endpoint=audited if not late else None)


def parity(model, source_routes, guard, cls, stop_cls, counts):
    customers = sorted(c for r in source_routes for c in r)
    bit = {c: 1 << i for i, c in enumerate(customers)}
    tagged = tuple(tuple((c, bit[c]) for c in route) for route in source_routes)
    exact = schedule(model, customers, cls, stop_cls, Fraction)
    count = 0
    for route, _, _ in islice(columns(tagged, 3), 150):
        charge(counts, 'strict', 1)
        strict = model.route(route)
        proof = exact.score(route)
        if strict.feasible != (proof is not None):
            raise ValueError(f'prototype feasibility mismatch: {route}, strict={strict.reason}')
        prefix = guard[0]
        for customer in route:
            prefix = guard[1](prefix, customer)
            if prefix is None:
                break
        if strict.feasible:
            if prefix is None:
                raise ValueError(f'prefix guard rejects feasible route {route}')
            actual = (strict.departure, strict.returned, strict.quality_loss_value,
                      strict.distance * model.c['money']['distance_U_per_km'], strict.refrigeration_cost)
            for a, b in zip(actual, (proof.departure, proof.returned, proof.quality_loss,
                                     proof.distance_fee, proof.refrigeration), strict=True):
                if not math.isclose(a, float(b), rel_tol=0, abs_tol=EPS):
                    raise ValueError(f'prototype arithmetic mismatch: {route}, {a} vs {b}')
        count += 1
    return count


def main(workspace, out):
    start = time.perf_counter()
    counts = Counter()
    complete = 0
    identity = None
    try:
        plan = json.loads((workspace / 'plan.json').read_text(encoding='utf8'))
        frozen = Path(plan['frozen_root']) / 'C-VRP_Cold-chainVehicleRoutingProblem/scripts/static_profit'
        sys.path.insert(0, str(frozen))
        from experiment_scope import Scope, require_operation, restricted_scope
        from fixed_count_regroup import CanonicalSchedule, Stop, uniform_service_cost_floor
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
                charge(counts, 'strict', len(routes))
                charge(counts, 'independent', len(routes))
                audited = task.evaluate(routes, audit=True)
                for key in ('net_benefit_U', 'quality_loss_value_U', 'distance_km', 'refrigeration_cost_U'):
                    if not math.isclose(audited[key], record['score'][key], rel_tol=0, abs_tol=EPS):
                        raise ValueError(f'{identity} archived {key} mismatch')
                charge(counts, 'strict', len(routes))
                originals = tuple(task.route(r) for r in routes)
                costs = tuple(task.model.price * sum(task.ins['nodes'][c][3] for c in r) - s.net_benefit
                              for r, s in zip(routes, originals, strict=True))
                group = select_triplet(task.model, routes, costs, CanonicalSchedule, Stop, uniform_service_cost_floor)
                results, tested = [], 0
                if group is not None:
                    guard = prefix_guard(task.model)
                    tested = parity(task.model, [routes[i] for i in group], guard, CanonicalSchedule, Stop, counts)
                    for arm in ARMS[complete % 3:] + ARMS[:complete % 3]:
                        results.append(replay(task, routes, originals, audited['net_benefit_U'], group, arm, guard, counts))
                row = dict(id=identity, case=record['case'], seed=record['seed'], geometry=record['geometry'],
                           group=group, original_group=None if group is None else [routes[i] for i in group],
                           parity_routes=tested, results=results, cumulative=dict(counts))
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
