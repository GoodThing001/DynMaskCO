"""Independent exhaustive checks using abstract scheduling data only."""
from dataclasses import replace
from fractions import Fraction
from functools import cache
from itertools import combinations, permutations
from pathlib import Path
from random import Random
import sys
import unittest

sys.path.insert(0, str(Path(__file__).resolve().parents[1] / 'static_profit'))
from fixed_count_regroup import CanonicalSchedule, RouteCost, Stop, regroup, uniform_service_cost_floor


def reference_route(model, route):
    if sum(model.stops[i].demand for i in route) > model.capacity:
        return None
    outbound = tuple(zip((0, *route), route))
    elapsed = 0
    latest = model.depot_close
    for edge in outbound:
        stop = model.stops[edge[1]]
        elapsed += Fraction(model.distances[edge]) / model.speed
        latest = min(latest, stop.closing - elapsed)
        elapsed += stop.service
    back = model.distances[route[-1], 0]
    departure = min(latest, model.depot_close - elapsed - Fraction(back) / model.speed)
    if departure < model.depot_open:
        return None
    time = departure
    loss = 0
    for edge in outbound:
        stop = model.stops[edge[1]]
        time = max(time + Fraction(model.distances[edge]) / model.speed, stop.opening)
        if time > stop.closing:
            return None
        time += stop.service
        deterioration = model.decay_per_minute * (time - departure)
        if 1 - deterioration < model.minimum_quality:
            return None
        loss += model.value_per_kg * stop.demand * deterioration
    returned = time + Fraction(back) / model.speed
    if returned > model.depot_close:
        return None
    distance = back + sum(model.distances[edge] for edge in outbound)
    return RouteCost(departure, returned, loss, model.distance_rate * distance,
                     model.cooling_rate * (returned - departure))


def reference_partition(model, sources):
    customers = tuple(i for route in sources for i in route)
    lengths = range(1, len(customers))
    memberships = tuple(set(source) for source in sources)

    @cache
    def route_cost(route):
        for source, members in zip(sources, memberships):
            if tuple(i for i in route if i in members) != tuple(i for i in source if i in route):
                return None
        return reference_route(model, route)

    best = None
    for ordering in permutations(customers):
        for split in combinations(lengths, len(sources) - 1):
            edges = (0, *split, len(customers))
            routes = tuple(ordering[i:j] for i, j in zip(edges, edges[1:]))
            costs = tuple(map(route_cost, routes))
            if all(cost is not None for cost in costs):
                value = sum(cost.total for cost in costs)
                if best is None or value < best:
                    best = value
    return best


def model(stops, distances=None, **overrides):
    nodes = (0, *stops)
    arcs = {(i, j): 5 for i in nodes for j in nodes if i != j}
    arcs.update(distances or {})
    rules = dict(depot_open=0, depot_close=120, capacity=10, speed=1,
                 decay_per_minute=Fraction(1, 1000), minimum_quality=Fraction(4, 5),
                 value_per_kg=2, distance_rate=1, cooling_rate=Fraction(1, 10))
    rules.update(overrides)
    return CanonicalSchedule(stops, arcs, **rules)


class FixedCountRegroupTest(unittest.TestCase):
    def test_wait_at_later_stop_can_exceed_earlier_departure_bound(self):
        rules = model({1: Stop(0, 30, 5, 2), 2: Stop(70, 110, 5, 3)})
        cost = rules.score((1, 2))
        self.assertEqual(cost, reference_route(rules, (1, 2)))
        self.assertEqual((cost.departure, cost.returned), (25, 80))
        self.assertEqual(cost.quality_loss, Fraction(17, 50))

    def test_waiting_can_make_a_prefix_irreversibly_too_old(self):
        rules = model({1: Stop(0, 30, 5, 2), 2: Stop(70, 110, 5, 3)},
                      minimum_quality=Fraction(24, 25))
        one = rules.extend(rules.empty(), 1)
        self.assertIsNotNone(rules.close(one))
        two = rules.extend(one, 2)
        self.assertIsNone(two)
        self.assertIsNone(reference_route(rules, (1, 2)))

    def test_schedule_matches_independent_simulation_for_abstract_orders(self):
        rng = Random(401)
        feasible = infeasible = 0
        for _ in range(5):
            stops = {}
            for i in range(1, 6):
                opening = rng.randrange(0, 55)
                stops[i] = Stop(opening, opening + rng.randrange(20, 65), rng.randrange(2, 12), rng.randrange(1, 4))
            arcs = {(i, j): rng.randrange(1, 17) for i in range(6) for j in range(6) if i != j}
            rules = model(stops, arcs, capacity=8, speed=Fraction(3, 2),
                          depot_open=3, depot_close=95, minimum_quality=Fraction(19, 20))
            for size in range(1, 6):
                for route in permutations(stops, size):
                    expected = reference_route(rules, route)
                    self.assertEqual(rules.score(route), expected, route)
                    feasible += expected is not None
                    infeasible += expected is None
        self.assertGreater(feasible, 0)
        self.assertGreater(infeasible, 0)

    def test_return_infeasibility_is_not_used_to_prune_a_prefix(self):
        rules = model({1: Stop(0, 10, 1, 1), 2: Stop(0, 10, 1, 1)},
                      {(0, 1): 1, (1, 0): 20, (1, 2): 1, (2, 0): 1}, depot_close=10)
        prefix = rules.extend(rules.empty(), 1)
        self.assertIsNotNone(prefix)
        self.assertIsNone(rules.close(prefix))
        self.assertEqual(rules.score((1, 2)), reference_route(rules, (1, 2)))
        self.assertIsNotNone(rules.score((1, 2)))

    def test_three_route_cycle_can_improve_when_every_pair_is_locally_optimal(self):
        sources = ((1, 2), (3, 4), (5, 6))
        targets = ((1, 4), (3, 6), (5, 2))
        distances = {(i, j): 10 if 0 in (i, j) else 12
                     for i in range(7) for j in range(7) if i != j}
        for a, b in sources:
            distances[a, b] = distances[b, a] = 9
        for a, b in targets:
            distances[a, b] = distances[b, a] = 7
        rules = model({i: Stop(0, 100, 5, 1) for i in range(1, 7)}, distances, capacity=2)
        for source_pair in combinations(sources, 2):
            pair = regroup(source_pair, rules)
            self.assertTrue(pair.optimal_in_domain)
            self.assertEqual(pair.cost, reference_partition(rules, source_pair))
            self.assertEqual(pair.cost, pair.original_cost)
        solution = regroup(sources, rules)
        self.assertTrue(solution.optimal_in_domain)
        self.assertEqual(solution.cost, reference_partition(rules, sources))
        self.assertLessEqual(solution.cost_floor, solution.cost)
        self.assertEqual(solution.original_cost - solution.cost, Fraction(1653, 250))
        self.assertEqual({frozenset(r) for r in solution.routes}, {frozenset(r) for r in targets})
        self.assertGreater(solution.pruned_prefixes, 0)

    def test_exact_search_limit_and_cover_fallback(self):
        rules = model({i: Stop(0, 100, 1, 1) for i in range(1, 5)})
        sources = ((1, 2), (3, 4))
        full = regroup(sources, rules)
        exact = regroup(sources, rules, max_prefix_attempts=full.prefix_attempts)
        self.assertEqual(exact, full)
        for limit in (0, 1, full.prefix_attempts - 1):
            result = regroup(sources, rules, max_prefix_attempts=limit)
            self.assertFalse(result.optimal_in_domain)
            self.assertEqual(result.prefix_attempts, limit)
            self.assertEqual(len(result.routes), 2)
            self.assertEqual(sorted(i for route in result.routes for i in route), [1, 2, 3, 4])
            self.assertLessEqual(result.cost, result.original_cost)
        self.assertEqual(regroup(sources, rules, max_prefix_attempts=0).routes, sources)

    def test_fixed_count_floor_can_certify_the_original_cover(self):
        rules = model({1: Stop(0, 100, 5, 2), 2: Stop(0, 100, 5, 3)})
        solution = regroup(((1,), (2,)), rules, max_prefix_attempts=0)
        self.assertTrue(solution.optimal_in_domain)
        self.assertEqual(solution.cost_floor, reference_partition(rules, ((1,), (2,))))
        self.assertEqual(solution.prefix_attempts, 0)

    def test_uniform_service_floor_matches_its_applicability(self):
        rules = model({1: Stop(0, 100, 5, 1), 2: Stop(0, 100, 5, 4),
                       3: Stop(30, 100, 5, 2), 4: Stop(50, 110, 5, 3)},
                      {(0, 1): 2, (2, 0): 3, (2, 4): 1, (3, 1): 7})
        sources = ((1, 2), (3, 4))
        self.assertLessEqual(uniform_service_cost_floor(rules, [1, 2, 3, 4], 2),
                             reference_partition(rules, sources))
        stops = {**rules.stops, 1: replace(rules.stops[1], service=6)}
        self.assertIsNone(uniform_service_cost_floor(replace(rules, stops=stops), [1, 2, 3, 4], 2))

    def test_infeasible_or_overlapping_input_is_rejected(self):
        rules = model({i: Stop(0, 100, 1, 1) for i in range(1, 5)})
        with self.assertRaisesRegex(ValueError, 'disjoint'):
            regroup(((1, 2), (2, 3)), rules)
        with self.assertRaisesRegex(ValueError, 'must be feasible'):
            regroup(((1, 2), (3, 4)), replace(rules, capacity=1))


if __name__ == '__main__':
    unittest.main()
