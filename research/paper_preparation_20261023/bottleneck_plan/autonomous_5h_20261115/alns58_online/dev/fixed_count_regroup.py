"""Exact-arithmetic oracle for a small order-preserving regrouping domain.

The caller supplies abstract scheduling data. This prototype has no data loader,
checkpoint dependency, or live-search acceptance path.
"""
from dataclasses import dataclass
from fractions import Fraction
from functools import cache
from typing import Mapping

Scalar = int | Fraction
Route = tuple[int, ...]


@dataclass(frozen=True)
class Stop:
    opening: Scalar
    closing: Scalar
    service: Scalar
    demand: Scalar


@dataclass(frozen=True)
class Prefix:
    last: int
    latest: Scalar
    duration: Scalar = 0
    distance: Scalar = 0
    load: Scalar = 0
    base_weighted_age: Scalar = 0
    release_weights: tuple[tuple[Scalar, Scalar], ...] = ()


@dataclass(frozen=True)
class RouteCost:
    departure: Scalar
    returned: Scalar
    quality_loss: Scalar
    distance_fee: Scalar
    refrigeration: Scalar

    @property
    def total(self) -> Scalar:
        return self.quality_loss + self.distance_fee + self.refrigeration


@dataclass(frozen=True)
class CanonicalSchedule:
    """Static arcs, nonnegative loads and service, linear quality decay."""

    stops: Mapping[int, Stop]
    distances: Mapping[tuple[int, int], Scalar]
    depot_open: Scalar
    depot_close: Scalar
    capacity: Scalar
    speed: Scalar
    decay_per_minute: Scalar
    minimum_quality: Scalar
    value_per_kg: Scalar
    distance_rate: Scalar
    cooling_rate: Scalar

    def empty(self) -> Prefix:
        return Prefix(last=0, latest=self.depot_close)

    def extend(self, prefix: Prefix, customer: int) -> Prefix | None:
        """Return None only for a failure that no later stop can repair."""
        stop = self.stops[customer]
        load = prefix.load + stop.demand
        if load > self.capacity:
            return None
        distance = self.distances[prefix.last, customer]
        start_without_wait = prefix.duration + Fraction(distance) / self.speed
        upper = stop.closing - start_without_wait
        latest = min(prefix.latest, upper)
        release = stop.opening - start_without_wait
        weights = prefix.release_weights
        if weights:
            release = max(release, weights[-1][0])
        if latest < self.depot_open or release > upper:
            return None
        duration = start_without_wait + stop.service
        youngest_possible = duration + max(0, release - latest)
        if self.decay_per_minute * youngest_possible > 1 - self.minimum_quality:
            return None

        weight = stop.demand
        if weights and release == weights[-1][0]:
            weight += weights[-1][1]
            weights = weights[:-1]
        return Prefix(
            last=customer,
            latest=latest,
            duration=duration,
            distance=prefix.distance + distance,
            load=load,
            base_weighted_age=prefix.base_weighted_age + stop.demand * duration,
            release_weights=weights + ((release, weight),),
        )

    def close(self, prefix: Prefix) -> RouteCost | None:
        """Evaluate an extendable nonempty prefix as a complete depot tour."""
        return_arc = self.distances[prefix.last, 0]
        duration = prefix.duration + Fraction(return_arc) / self.speed
        departure = min(prefix.latest, self.depot_close - duration)
        if departure < self.depot_open:
            return None
        release = prefix.release_weights[-1][0]
        returned = max(departure, release) + duration
        if returned > self.depot_close:
            return None
        last_age = prefix.duration + max(0, release - departure)
        if self.decay_per_minute * last_age > 1 - self.minimum_quality:
            return None
        weighted_wait = sum(weight * max(0, opening - departure)
                            for opening, weight in prefix.release_weights)
        return RouteCost(
            departure=departure,
            returned=returned,
            quality_loss=(self.value_per_kg * self.decay_per_minute
                          * (prefix.base_weighted_age + weighted_wait)),
            distance_fee=self.distance_rate * (prefix.distance + return_arc),
            refrigeration=self.cooling_rate * (returned - departure),
        )

    def score(self, route: Route) -> RouteCost | None:
        if not route:
            return None
        prefix = self.empty()
        for customer in route:
            extended = self.extend(prefix, customer)
            if extended is None:
                return None
            prefix = extended
        return self.close(prefix)


@dataclass(frozen=True)
class RegroupResult:
    routes: tuple[Route, ...]
    cost: Scalar
    original_cost: Scalar
    prefix_attempts: int
    pruned_prefixes: int
    feasible_routes: int
    optimal_in_domain: bool
    cost_floor: Scalar | None


def uniform_service_cost_floor(schedule: CanonicalSchedule, customers: list[int], count: int) -> Scalar | None:
    """Lower-bound the three costs for a fixed fleet and uniform service times."""
    service = schedule.stops[customers[0]].service
    if any(schedule.stops[i].service != service for i in customers):
        return None
    vertices = [0, *customers]
    inbound = {i: min(schedule.distances[j, i] for j in vertices if j != i) for i in customers}
    outbound = {i: min(schedule.distances[i, j] for j in vertices if j != i) for i in customers}
    from_depot = sorted(schedule.distances[0, i] for i in customers)
    to_depot = sorted(schedule.distances[i, 0] for i in customers)
    distance = max(sum(inbound.values()) + sum(to_depot[:count]),
                   sum(outbound.values()) + sum(from_depot[:count]))
    by_demand = sorted(customers, key=lambda i: schedule.stops[i].demand, reverse=True)
    weighted_service = sum(schedule.stops[i].demand * (rank // count + 1) * service
                           for rank, i in enumerate(by_demand))
    weighted_travel = sum(schedule.stops[i].demand * Fraction(inbound[i]) / schedule.speed
                          for i in customers)
    return (schedule.value_per_kg * schedule.decay_per_minute * (weighted_service + weighted_travel)
            + schedule.distance_rate * distance
            + schedule.cooling_rate * (len(customers) * service + Fraction(distance) / schedule.speed))


def regroup(
    source_routes: tuple[Route, ...],
    schedule: CanonicalSchedule,
    *,
    max_prefix_attempts: int = 65_029,
) -> RegroupResult:
    """Keep the route count and preserve each source order within every output route.

    After a work limit, optimize over the routes already scored. The baseline
    routes are always available. The limit counts search extensions, including
    those pruned, apart from the initial scoring of the baseline witness.
    """
    original = tuple(sorted(tuple(route) for route in source_routes))
    customers = sorted(c for route in original for c in route)
    if (len(original) not in (2, 3) or not all(original)
            or len(customers) > 10 or len(set(customers)) != len(customers)):
        raise ValueError('expected two or three disjoint nonempty routes with at most ten customers')
    if type(max_prefix_attempts) is not int or max_prefix_attempts < 0:
        raise ValueError('max_prefix_attempts must be a nonnegative integer')
    bits = {customer: 1 << i for i, customer in enumerate(customers)}
    full = (1 << len(customers)) - 1
    longest_route = len(customers) - len(original) + 1
    best = {}
    original_cost = 0
    for route in original:
        cost = schedule.score(route)
        if cost is None:
            raise ValueError('the input routes must be feasible')
        original_cost += cost.total
        best[sum(bits[c] for c in route)] = (cost.total, route)

    floor = uniform_service_cost_floor(schedule, customers, len(original))
    if floor == original_cost:
        return RegroupResult(original, original_cost, original_cost, 0, 0, 0, True, floor)

    attempts = pruned = feasible = 0

    def enumerate_routes(route: Route, mask: int, starts: tuple[int, ...], prefix: Prefix) -> bool:
        nonlocal attempts, pruned, feasible
        if len(route) == longest_route:
            return True
        for chain, source in enumerate(original):
            for position in range(starts[chain], len(source)):
                if attempts == max_prefix_attempts:
                    return False
                attempts += 1
                customer = source[position]
                extended = schedule.extend(prefix, customer)
                if extended is None:
                    pruned += 1
                    continue
                new_route = route + (customer,)
                new_mask = mask | bits[customer]
                cost = schedule.close(extended)
                if cost is not None:
                    feasible += 1
                    entry = (cost.total, new_route)
                    if new_mask not in best or entry < best[new_mask]:
                        best[new_mask] = entry
                next_starts = starts[:chain] + (position + 1,) + starts[chain + 1:]
                if not enumerate_routes(new_route, new_mask, next_starts, extended):
                    return False
        return True

    exhaustive = enumerate_routes((), 0, (0,) * len(original), schedule.empty())

    @cache
    def cover(mask: int, count: int):
        if count == 1:
            entry = best.get(mask)
            return None if entry is None else (entry[0], (entry[1],))
        pivot = mask & -mask
        remaining = mask ^ pivot
        part = remaining
        winner = None
        while True:
            selected = part | pivot
            tail = mask ^ selected
            entry = best.get(selected)
            if entry is not None and tail.bit_count() >= count - 1:
                rest = cover(tail, count - 1)
                if rest is not None:
                    result = (entry[0] + rest[0], tuple(sorted((entry[1], *rest[1]))))
                    if winner is None or result < winner:
                        winner = result
            if part == 0:
                break
            part = (part - 1) & remaining
        return winner

    cost, routes = cover(full, len(original))
    if cost == original_cost:
        routes = original
    return RegroupResult(routes, cost, original_cost, attempts, pruned, feasible, exhaustive or cost == floor, floor)
