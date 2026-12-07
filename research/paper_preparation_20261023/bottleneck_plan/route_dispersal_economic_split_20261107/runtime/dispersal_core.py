"""One bounded whole-route dispersal after canonical economic Split."""
from dataclasses import dataclass
import math
import time

EPS = 1e-7


class CallDeadline(Exception):
    pass


@dataclass
class CallLimit:
    deadline: float
    final_deadline: float
    requests: object
    started_requests: int
    now: object = time.perf_counter

    def check(self):
        if self.requests() - self.started_requests >= 200000:
            raise RuntimeError('dispersal call strict request protection')
        if self.now() >= self.deadline:
            raise CallDeadline()

    def completed(self):
        self.check()
        return True


def insertion_delta(distance, route, customer, position):
    before = route[position - 1] if position else 0
    after = route[position] if position < len(route) else 0
    return float(distance[before][customer] + distance[customer][after] - distance[before][after])


def receivers_for(donor_id, donor, routes, distance, limit):
    receivers = set()
    for customer in donor:
        limit.check()
        ranked = []
        for rid, route in enumerate(routes):
            if rid == donor_id:
                continue
            best = min(insertion_delta(distance, route, customer, pos)
                       for pos in range(len(route) + 1))
            ranked.append((best, rid))
        receivers.update(rid for _, rid in sorted(ranked)[:4])
    return tuple(sorted(receivers))


def donor_ids(routes, distance, limit):
    candidates = []
    for rid, route in enumerate(routes):
        limit.check()
        if 2 <= len(route) <= 4:
            roundtrip = float(distance[0][route[0]] + distance[route[-1]][0])
            candidates.append((len(route), -roundtrip, tuple(route), rid))
    return [row[-1] for row in sorted(candidates)[:4]]


def retain_state(states, state):
    key = (state[0], state[1])
    existing = states.get(key)
    if existing is None or state[2] > existing[2] + EPS:
        states[key] = state
    return existing is not None


def disperse(input_routes, task, *, width, deadline, requests, now=time.perf_counter,
             input_U=None, accept=None, expected=tuple(range(1, 101))):
    """Return the best audited complete solution; never expose a partial beam state."""
    if width not in (1, 16):
        raise ValueError('fixed J/M beam width')
    started = now()
    final_deadline = min(started + .5, deadline)
    limit = CallLimit(max(started, final_deadline - .02), final_deadline,
                      requests, requests(), now)
    routes = tuple(tuple(route) for route in input_routes)
    result = dict(status='NO_IMPROVEMENT', accepted=False, routes=routes,
                  input_U=input_U, candidate_U=None, donors_considered=0,
                  full_candidates=0, feasible_full_candidates=0,
                  strict_route_evaluations=0, truncated=False,
                  changed_receivers=0, duplicate_states_pruned=0, elapsed_s=None)
    best = None
    try:
        limit.check()
        initial = task.evaluate(routes, audit=True)
        baseline = float(initial['net_benefit_U'])
        if input_U is not None and not math.isclose(baseline, input_U, rel_tol=0, abs_tol=EPS):
            raise ValueError('dispersal input score identity')
        result['input_U'] = baseline
        distance = task.ins['distance']
        for donor_id in donor_ids(routes, distance, limit):
            limit.check()
            result['donors_considered'] += 1
            donor = routes[donor_id]
            receivers = receivers_for(donor_id, donor, routes, distance, limit)
            if len(receivers) < 2:
                continue
            originals = {rid: task.route(routes[rid]) for rid in receivers}
            limit.check()
            # State is (modified receiver routes, used receivers, economic delta).
            beam = [(tuple(routes[rid] for rid in receivers), frozenset(), 0.0)]
            for customer in donor:
                next_states = {}
                for current, used, _ in beam:
                    limit.check()
                    for ri, rid in enumerate(receivers):
                        route = current[ri]
                        positions = sorted(range(len(route) + 1),
                            key=lambda pos: (insertion_delta(distance, route, customer, pos), pos))[:3]
                        for pos in positions:
                            limit.check()
                            variant = route[:pos] + (customer,) + route[pos:]
                            score = task.route(variant)
                            result['strict_route_evaluations'] += 1
                            limit.check()
                            if not score.feasible:
                                continue
                            changed = current[:ri] + (variant,) + current[ri + 1:]
                            used_next = used | {rid}
                            # Recompute only changed receivers; negative partial deltas survive.
                            economic = math.fsum(task.route(changed[j]).net_benefit - originals[receiver].net_benefit
                                                 for j, receiver in enumerate(receivers) if receiver in used_next)
                            limit.check()
                            result['duplicate_states_pruned'] += int(retain_state(
                                next_states, (changed, used_next, economic)))
                beam = sorted(next_states.values(), key=lambda state: (-state[2], state[0], tuple(sorted(state[1]))))[:width]
                if not beam:
                    break
            for current, used, _ in beam:
                limit.check()
                if len(used) < 2:
                    continue
                candidate = tuple(current[receivers.index(rid)] if rid in receivers else route
                                  for rid, route in enumerate(routes) if rid != donor_id)
                flat = [customer for route in candidate for customer in route]
                if len(candidate) != len(routes) - 1 or sorted(flat) != list(expected):
                    raise ValueError('dispersal complete coverage or vehicle count')
                result['full_candidates'] += 1
                full = task.evaluate(candidate, audit=True)
                limit.check()
                result['feasible_full_candidates'] += 1
                value = float(full['net_benefit_U'])
                if value > baseline + EPS and (best is None or value > best[0] + EPS):
                    best = (value, candidate, len(used))
    except CallDeadline:
        result['truncated'] = True
        result['status'] = 'TRUNCATED'
    if best is not None and now() < limit.final_deadline:
        value, candidate, receivers_used = best
        if accept is not None:
            accepted = accept(candidate)
            if not accepted or now() > limit.final_deadline:
                result['elapsed_s'] = now() - started
                result['strict_requests'] = requests() - limit.started_requests
                return result
        result.update(status='ACCEPTED', accepted=True, routes=candidate,
                      candidate_U=value, changed_receivers=receivers_used)
    result['elapsed_s'] = now() - started
    result['strict_requests'] = requests() - limit.started_requests
    return result
