"""Bounded two-route reoptimization on matched archived incumbents."""
from collections import Counter, deque
from contextlib import ExitStack
import json
import math
from pathlib import Path
import sys
import time
import traceback

from kernel import EPS, best_cover, prefix_guard, save
from round02_kernel import cover_pair, disjoint_pack, rank_groups

ARMS = ('ORDERED', 'ONCE', 'ACTIVE')
WALL = 5.0
PER_ARM = 400_000
STRICT_LIMIT = 91_300_000
AUDIT_LIMIT = 200_000


class Quota:
    def __init__(self):
        self.operations = Counter()
        self.strict_cap = STRICT_LIMIT

    def route(self):
        if self.operations['strict_requests'] >= self.strict_cap:
            raise RuntimeError('strict request limit')
        self.operations['strict_requests'] += 1

    def independent_route(self):
        if self.operations['independent'] >= AUDIT_LIMIT:
            raise RuntimeError('independent request limit')
        self.operations['independent'] += 1


def local_cover(task, pair, guard, *, ordered, deadline, counts):
    customers = sorted(c for r in pair for c in r)
    bits = {c: 1 << i for i, c in enumerate(customers)}
    full = (1 << len(customers)) - 1
    after = [full ^ bits[c] for c in customers]
    if ordered:
        for r in pair:
            prefix = 0
            for c in r:
                prefix |= bits[c]
                after[bits[c].bit_length() - 1] = full ^ prefix
    baseline = tuple((sum(bits[c] for c in r), r, task.route(r).net_benefit) for r in pair)
    best = {mask: (value, r) for mask, r, value in baseline}
    queue = deque([((), 0, full, guard[0])])
    limit = min(deadline - 0.004, time.perf_counter() + 0.065)
    attempts = 0
    closed = True
    while queue and closed:
        route, used, available, prefix = queue.popleft()
        rest = available
        while rest:
            if attempts >= 25_000 or time.perf_counter() >= limit:
                closed = False
                break
            bit = rest & -rest
            rest ^= bit
            i = bit.bit_length() - 1
            c = customers[i]
            attempts += 1
            counts['prefixes'] += 1
            extended = guard[1](prefix, c)
            if extended is None:
                counts['pruned'] += 1
                continue
            candidate, mask = (*route, c), used | bit
            row = task.route(candidate)
            if time.perf_counter() >= limit:
                closed = False
                break
            if row.feasible and (mask not in best or row.net_benefit > best[mask][0]):
                best[mask] = (row.net_benefit, candidate)
            following = available & after[i]
            if following:
                queue.append((candidate, mask, following, extended))

    replacement, value = cover_pair(best, full, baseline, deadline)
    if full in best and best[full][0] > value + EPS:
        value, replacement = best[full][0], (best[full][1],)
    three, value3, complete = best_cover(best, full, baseline, pairs_only=False, deadline=deadline)
    if value3 > value + EPS:
        replacement, value = three, value3
    counts['groups_closed' if closed and complete and time.perf_counter() < deadline
           else 'groups_truncated'] += 1
    gain = value - math.fsum(v for _, _, v in baseline)
    return replacement, max(0.0, gain)


def splice(routes, selection):
    touched = 0
    new = []
    for mask, _, replacement in selection:
        if touched & mask:
            raise ValueError('selected local groups overlap')
        touched |= mask
        new.extend(replacement)
    return tuple(sorted((*[r for i, r in enumerate(routes) if not touched & (1 << i)], *new)))


def polish(task, routes, start_value, arm, quota, cached, *, start=None, deadline=None):
    begin = time.perf_counter() if start is None else start
    deadline = begin + WALL if deadline is None else deadline
    before = quota.operations.copy()
    counts = quota.operations
    quota.strict_cap = min(STRICT_LIMIT, counts['strict_requests'] + PER_ARM)
    cached.cache_clear()
    value, history = start_value, []
    local_memo = {}
    late = False
    work_end = deadline - 0.04
    guard = prefix_guard(task.model)
    for _ in range(1 if arm == 'ONCE' else 8):
        if time.perf_counter() >= work_end:
            break
        scores = [task.route(r).net_benefit for r in routes]
        losses = [task.model.price * sum(task.ins['nodes'][i][3] for i in r) - score
                  for r, score in zip(routes, scores, strict=True)]
        groups = rank_groups(task, routes, losses, pairs_only=True, deadline=work_end)
        moves = []
        for a, b in groups[:128]:
            if time.perf_counter() >= work_end - 0.006:
                break
            pair = tuple(sorted((routes[a], routes[b])))
            if pair in local_memo:
                counts['group_cache_hits'] += 1
            else:
                local_memo[pair] = local_cover(task, pair, guard, ordered=arm == 'ORDERED',
                                               deadline=min(work_end, time.perf_counter()+0.073),
                                               counts=counts)
            replacement, gain = local_memo[pair]
            if gain > EPS:
                kept = set(pair) & set(replacement)
                touched = sum(1 << j for j in (a, b) if routes[j] not in kept)
                moves.append((touched, gain, tuple(r for r in replacement if r not in kept)))
        pack_end = min(deadline - 0.023, time.perf_counter() + 0.015)
        selection, _, _ = disjoint_pack(moves, single=False, deadline=pack_end)
        if not selection or time.perf_counter() >= deadline - 0.016:
            break
        candidate = splice(routes, selection)
        score = task.evaluate(candidate, audit=True)
        completed = time.perf_counter()
        expected = math.fsum((value, *(g for _, g, _ in selection)))
        if not math.isclose(score['net_benefit_U'], expected, rel_tol=0, abs_tol=EPS):
            raise ValueError('strict complete-solution audit disagrees with selected route gains')
        if completed > deadline:
            late = True
            break
        if score['net_benefit_U'] <= value + EPS:
            raise ValueError('audited result is not an improvement')
        value, routes = score['net_benefit_U'], candidate
        history.append(dict(elapsed_s=completed - begin, score=score, routes=routes,
                            selected=len(selection)))
    quota.strict_cap = STRICT_LIMIT
    return dict(arm=arm, gain_U=value - start_value, history=history, late=late,
                elapsed_s=time.perf_counter() - begin, counts=dict(counts - before))


def main(workspace, out):
    started = time.perf_counter()
    quota = Quota()
    completed, identity, active_arm = 0, None, None
    try:
        plan = json.loads((workspace / 'plan.json').read_text())
        sys.path.insert(0, str(Path(plan['frozen_root']) / 'C-VRP_Cold-chainVehicleRoutingProblem/scripts/static_profit'))
        from action_calibration_search import Meter
        from experiment_scope import Scope, require_operation, restricted_scope
        from ofs_accounting import instrument
        from profit_core import ProfitTask

        scope = Scope.from_dict(json.loads((workspace / 'scope.json').read_text()))
        with restricted_scope(scope), (out / 'records.jsonl').open('x', encoding='utf8') as stream:
            require_operation('search')
            for row in plan['sources']:
                identity, active_arm = row['id'], None
                task = ProfitTask(row['case'], fold=0, role='train')
                actual = task.identity()
                if any(actual[k] != row['task'][k] for k in ('source_sha256', 'geometry_sha256',
                                                            'model_sha256', 'condition')):
                    raise ValueError('archived task identity differs')
                routes = tuple(map(tuple, row['routes']))
                before = quota.operations.copy()
                with ExitStack() as stack:
                    cached = instrument(task, quota, Meter(), stack)
                    initial = task.evaluate(routes, audit=True)
                    for k in ('net_benefit_U', 'quality_loss_value_U', 'distance_km', 'refrigeration_cost_U'):
                        if not math.isclose(initial[k], row['score'][k], rel_tol=0, abs_tol=EPS):
                            raise ValueError('source endpoint differs on ' + k)
                    baseline_usage = dict(quota.operations - before)
                    results = []
                    for active_arm in ARMS[completed % 3:] + ARMS[:completed % 3]:
                        results.append(polish(task, routes, initial['net_benefit_U'], active_arm, quota, cached))
                stream.write(json.dumps(dict(id=identity, case=row['case'], seed=row['seed'],
                                             geometry=row['geometry'], u55=initial['net_benefit_U'],
                                             u60_archive=row['u60_archive'], results=results,
                                             baseline_counts=baseline_usage, cumulative=dict(quota.operations)),
                                        allow_nan=False) + '\n')
                stream.flush()
                completed += 1
        save(out / 'completion.json', dict(status='COMPLETE', sources=completed,
                                           counts=dict(quota.operations), elapsed_s=time.perf_counter() - started))
    except BaseException:
        save(out / 'failure.json', dict(status='NOT_COMPLETE', source=identity, arm=active_arm,
                                        complete=completed, counts=dict(quota.operations),
                                        elapsed_s=time.perf_counter() - started, traceback=traceback.format_exc()))
        raise


if __name__ == '__main__':
    main(Path(sys.argv[1]), Path(sys.argv[2]))
