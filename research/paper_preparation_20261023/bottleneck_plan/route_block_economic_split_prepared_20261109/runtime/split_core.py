"""Economic DAG Split with injected strict arc evaluation; standard library only."""
from dataclasses import dataclass, field
import math
import time


EPS = 1e-7


class SplitDeadline(Exception):
    """The shared online deadline has been reached."""


@dataclass(frozen=True)
class Budget:
    deadline: float
    now: object = time.perf_counter

    def check(self):
        if self.now() >= self.deadline:
            raise SplitDeadline()

    def completed(self):
        return self.now() <= self.deadline


def checked_routes(routes, expected):
    routes = tuple(tuple(r) for r in routes if r)
    flat = tuple(x for r in routes for x in r)
    if not routes or len(flat) != len(set(flat)) or set(flat) != set(expected):
        raise ValueError('complete unique coverage required')
    return routes


def concatenate(routes, mode, *, expected, budget, endpoint_value=None):
    """Reorder whole directed routes; preserve every internal customer sequence."""
    routes = sorted(checked_routes(routes, expected))
    budget.check()
    if mode not in ('S_C', 'S_D', 'S_H'):
        raise ValueError('unknown concatenation')
    if mode == 'S_C':
        ordered = tuple(routes)
    else:
        if endpoint_value is None:
            raise ValueError('endpoint scores required')
        ordered_list = [routes.pop(0)]
        while routes:
            budget.check()
            tail = ordered_list[-1][-1]
            values = []
            for route in routes:
                budget.check()
                value = float(endpoint_value(tail, route[0]))
                if not math.isfinite(value):
                    raise ValueError('nonfinite endpoint score')
                values.append(((value if mode == 'S_D' else -value), route))
            selected = min(values)[1]
            ordered_list.append(selected)
            routes.remove(selected)
        ordered = tuple(ordered_list)
    permutation = tuple(x for route in ordered for x in route)
    cuts, end = [], 0
    for route in ordered:
        end += len(route)
        cuts.append(end)
    return ordered, permutation, tuple(cuts)


@dataclass(frozen=True)
class NecessaryBounds:
    demands: object
    services: object
    capacity: float
    rate: float
    minimum_quality: float
    eps: float = EPS

    def validate(self, permutation):
        if not all(math.isfinite(v) for v in
                   (self.capacity, self.rate, self.minimum_quality, self.eps)):
            raise ValueError('nonfinite bound parameter')
        if self.capacity < 0 or self.rate < 0 or self.eps < 0:
            raise ValueError('nonnegative capacity, decay and tolerance required')
        if not 0 <= self.minimum_quality <= 1:
            raise ValueError('quality threshold outside retention range')
        for customer in permutation:
            values = (self.demands[customer], self.services[customer])
            if not all(math.isfinite(v) and v >= 0 for v in values):
                raise ValueError('pruning requires nonnegative demand/service')

    @property
    def maximum_age(self):
        if self.rate == 0:
            return math.inf
        # EPS belongs to retention, not to minutes. Round outward at the boundary.
        return math.nextafter((1 - self.minimum_quality + self.eps) / self.rate,
                              math.inf)

    def route_size_bound(self, permutation):
        self.validate(permutation)
        lower = min(self.services[c] for c in permutation)
        if lower == 0 or self.rate == 0:
            return len(permutation)
        return min(len(permutation), math.floor(self.maximum_age / lower))


@dataclass
class SplitWork:
    segment_requests: int = 0
    feasible_arcs: int = 0
    infeasible_arcs: int = 0
    capacity_pruned_segments: int = 0
    quality_pruned_segments: int = 0
    dp_transitions: int = 0
    strict_full_evaluations: int = 0
    acceptance_audit_offers: int = 0
    arc_seconds: float = 0.0
    dp_seconds: float = 0.0
    concatenation_seconds: float = 0.0
    full_evaluation_seconds: float = 0.0
    acceptance_audit_seconds: float = 0.0
    records: list = field(default_factory=list)


class StrictArcProvider:
    """Calls the caller's already instrumented route oracle once per segment."""

    def __init__(self, route, budget, work):
        self.route, self.budget, self.work = route, budget, work

    def __call__(self, i, j, segment):
        self.budget.check()
        self.work.segment_requests += 1
        start = self.budget.now()
        record = dict(i=i, j=j, route=list(segment), status='STARTED', U=None)
        self.work.records.append(record)
        try:
            result = self.route(segment)
            record.update(status='FEASIBLE' if result.feasible else 'INFEASIBLE',
                          reason=result.reason)
            if result.feasible:
                value = float(result.net_benefit)
                if not math.isfinite(value):
                    raise ValueError('nonfinite strict arc benefit')
                self.work.feasible_arcs += 1
                record['U'] = value
            else:
                self.work.infeasible_arcs += 1
                value = None
        except Exception as exc:
            record.update(status='FAILED', error=type(exc).__name__ + ': ' + str(exc))
            raise
        finally:
            self.work.arc_seconds += self.budget.now() - start
        if not self.budget.completed():
            record['status'] = 'COMPLETED_LATE'
            raise SplitDeadline()
        return value


def enumerate_arcs(permutation, provider, *, budget, bounds=None, work):
    """Only monotone nonnegative-load/service bounds can stop an extension loop."""
    n = len(permutation)
    if bounds is not None:
        bounds.validate(permutation)
    arcs = {}
    for i in range(n):
        demand = service = 0.0
        for j in range(i + 1, n + 1):
            budget.check()
            customer = permutation[j - 1]
            if bounds is not None:
                demand += bounds.demands[customer]
                service += bounds.services[customer]
                if demand > math.nextafter(bounds.capacity + bounds.eps, math.inf):
                    work.capacity_pruned_segments += n - j + 1
                    break
                if service > bounds.maximum_age:
                    work.quality_pruned_segments += n - j + 1
                    break
            value = provider(i, j, permutation[i:j])
            if value is not None:
                if not math.isfinite(value):
                    raise ValueError('nonfinite arc weight')
                arcs[i, j] = value
            # A generic infeasible oracle result never prunes later extensions.
    return arcs


@dataclass(frozen=True)
class Partition:
    routes: tuple
    cuts: tuple
    value: float
    original_value: float
    arcs: dict


def dag_partition(permutation, arcs, original_cuts, *, budget, work):
    """Maximum-weight 0..n DAG path. Equal float values use lexicographic cuts."""
    n = len(permutation)
    start = budget.now()
    values, paths = [-math.inf] * (n + 1), [None] * (n + 1)
    values[0], paths[0] = 0.0, ()
    try:
        for j in range(1, n + 1):
            budget.check()
            for i in range(j):
                budget.check()
                if (i, j) not in arcs or paths[i] is None:
                    continue
                work.dp_transitions += 1
                candidate, cuts = values[i] + arcs[i, j], paths[i] + (j,)
                if candidate > values[j] or (candidate == values[j] and
                                             (paths[j] is None or cuts < paths[j])):
                    values[j], paths[j] = candidate, cuts
        if paths[n] is None:
            raise ValueError('original feasible partition missing from DAG')
        previous, original = 0, []
        for end in original_cuts:
            if not previous < end <= n or (previous, end) not in arcs:
                raise ValueError('original partition arc absent')
            original.append(arcs[previous, end])
            previous = end
        if previous != n:
            raise ValueError('original partition incomplete')
        baseline = math.fsum(original)
        if values[n] < baseline - EPS:
            raise ValueError('DAG result violates original-partition lower bound')
        routes, previous = [], 0
        for end in paths[n]:
            routes.append(tuple(permutation[previous:end]))
            previous = end
        return Partition(tuple(routes), paths[n], values[n], baseline, arcs)
    finally:
        work.dp_seconds += budget.now() - start


def economic_split(routes, mode, provider, *, expected, budget, work,
                   bounds=None, endpoint_value=None):
    start = budget.now()
    ordered, permutation, cuts = concatenate(routes, mode, expected=expected,
                                              budget=budget, endpoint_value=endpoint_value)
    work.concatenation_seconds += budget.now() - start
    arcs = enumerate_arcs(permutation, provider, budget=budget, bounds=bounds, work=work)
    result = dag_partition(permutation, arcs, cuts, budget=budget, work=work)
    return ordered, permutation, result
