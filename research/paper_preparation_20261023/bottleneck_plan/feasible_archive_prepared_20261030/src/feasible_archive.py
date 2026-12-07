"""Complete feasible-state archive; no oracle or model imports."""
from dataclasses import dataclass
import math
import time

EPS = 1e-7


def canonical(routes):
    return tuple(sorted(tuple(r) for r in routes))


def directed_edges(key):
    return frozenset((a, b) for r in key for a, b in zip((0,) + r, r + (0,)))


def distance(left, right):
    a, b = directed_edges(left), directed_edges(right)
    return 1.0 - len(a & b) / len(a | b) if a | b else 0.0


@dataclass(frozen=True)
class Member:
    key: tuple
    routes: tuple
    score: dict

    @property
    def value(self):
        return self.score['net_benefit_U']


def member(routes, score):
    value = score['net_benefit_U']
    if not math.isfinite(value) or score.get('independently_audited') is not True:
        raise ValueError('complete independently audited finite score required')
    actual = tuple(tuple(r) for r in routes)
    if not actual or any(not r for r in actual):
        raise ValueError('nonempty complete routes required')
    return Member(canonical(actual), actual, dict(score))


def dense_ranks(values):
    """Equal exact values share a rank; larger values receive smaller ranks."""
    ranks = {v: i for i, v in enumerate(sorted(set(values), reverse=True))}
    return [ranks[v] for v in values]


class Archive:
    def __init__(self, arm, initial, capacity=4):
        if arm not in ('Q', 'M', 'M-D') or capacity < 1:
            raise ValueError('declared archive arm and positive capacity required')
        self.arm, self.capacity = arm, capacity
        self.members, self.best = [initial], initial

    def choose(self, rng):
        ordered = sorted(self.members, key=lambda m: m.key)
        return ordered[0] if len(ordered) == 1 else ordered[int(rng.integers(len(ordered)))]

    def retained(self, candidate, protected):
        pool = sorted(self.members + [candidate], key=lambda m: m.key)
        if self.capacity == 1:
            return [protected]
        if len(pool) <= self.capacity:
            return pool
        if self.arm == 'Q':
            return sorted(pool, key=lambda m: (-m.value, m.key))[:self.capacity]
        near = [min(distance(m.key, n.key) for n in pool if n.key != m.key) for m in pool]
        quality, diversity = dense_ranks([m.value for m in pool]), dense_ranks(near)
        order = sorted(range(len(pool)), key=lambda i: (
            quality[i] + diversity[i], -pool[i].value, -near[i], pool[i].key))
        removed = next(i for i in reversed(order) if pool[i].key != protected.key)
        return [m for i, m in enumerate(pool) if i != removed]

    def submit(self, routes, score, *, audit, deadline, now=time.perf_counter, emit=lambda row: None):
        """Audit every state absent from this unit's current pool before selection."""
        if now() > deadline:
            return dict(status='LATE', admitted=False, improved=False, audited=False)
        key = canonical(routes)
        previous = next((m for m in self.members if m.key == key), None)
        if previous is not None:
            if abs(score['net_benefit_U'] - previous.value) > EPS:
                raise ValueError('same complete structure has inconsistent value')
            emit(dict(kind='archive_duplicate', routes=routes, score=previous.score))
            return dict(status='DUPLICATE', admitted=False, improved=False, audited=False)
        if self.capacity == 1 and score['net_benefit_U'] <= self.best.value + EPS:
            return dict(status='NON_IMPROVING', admitted=False, improved=False, audited=False)
        candidate = member(routes, audit(routes))
        if abs(candidate.value - score['net_benefit_U']) > EPS:
            raise ValueError('strict and independent admission values differ')
        improved = candidate.value > self.best.value + EPS
        protected = candidate if improved else self.best
        retained = self.retained(candidate, protected)
        admitted = any(m.key == candidate.key for m in retained)
        emit(dict(kind='archive_candidate', routes=routes, score=candidate.score,
                  admitted_proposal=admitted, improvement_proposal=improved,
                  members_proposal=[m.key for m in retained]))
        if now() > deadline:
            return dict(status='LATE', admitted=False, improved=False, audited=True)
        self.members = retained
        self.best = protected
        return dict(status='ADMITTED' if admitted else 'DISCARDED', admitted=admitted,
                    improved=improved, audited=True)
