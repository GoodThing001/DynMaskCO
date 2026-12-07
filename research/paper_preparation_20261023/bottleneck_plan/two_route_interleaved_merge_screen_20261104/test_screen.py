"""No-data tests. Distances and scores are artificial interface fixtures."""
from collections import Counter
from functools import lru_cache
from io import StringIO
from types import SimpleNamespace
from unittest.mock import patch
import itertools
import json
import math
import time
import unittest

import screen as s


class ScreenTests(unittest.TestCase):
    def test_shortest_dp_against_exhaustive_and_cardinality(self):
        d = [[(13*i + 17*j + 7*i*j) % 41 for j in range(9)] for i in range(9)]
        for k in range(1, 8):
            a, b = tuple(range(1, k+1)), tuple(range(k+1, 9))
            routes = list(s.interleaves(a, b))
            self.assertEqual(len(set(routes)), math.comb(8, k))
            self.assertEqual(s.shortest_interleave(a, b, d), min(s.route_distance(r, d) for r in routes))
            self.assertIn(a + b, routes)
            self.assertIn(b + a, routes)
            for r in routes:
                self.assertEqual(tuple(i for i in r if i in a), a)
                self.assertEqual(tuple(i for i in r if i in b), b)

    def test_pair_filters_and_canonical_top_eight(self):
        routes = [(i,) for i in range(9, 0, -1)] + [tuple(range(10, 18))]
        d = [[0] * 18 for _ in range(18)]
        demand = [0] + [2] * 8 + [3] + [0] * 8
        pairs, eligible = s.select_pairs(routes, demand, 4, d, lambda: None)
        self.assertEqual(eligible, 28)
        self.assertEqual([(p[1], p[2]) for p in pairs],
                         list(itertools.combinations([(i,) for i in range(1, 9)], 2))[:8])
        self.assertEqual(s.select_pairs([(1,), (2,)], [0, 2, 2+s.EPS/2], 4, d, lambda: None)[1], 1)

    def test_cap_rejects_without_charge(self):
        ledger = s.Ledger(time.perf_counter()+20)
        ledger.count["candidate_requests"] = s.LIMITS["candidate_requests"]
        with self.assertRaisesRegex(RuntimeError, "candidate"):
            ledger.charge("strict", candidate=True)
        self.assertEqual(ledger.count["strict"], 0)
        ledger.count["independent"] = s.LIMITS["independent"]
        with self.assertRaisesRegex(RuntimeError, "independent"):
            ledger.charge("independent")
        ledger.deadline = time.perf_counter()
        with self.assertRaises(TimeoutError):
            ledger.charge("strict")

    def test_coverage_and_preserved_routes(self):
        before = ((1, 2), (5,), (3, 4), (6,))
        after = s.merged_routes(before, before[0], before[2], (1, 3, 2, 4))
        self.assertEqual(after, ((1, 3, 2, 4), (5,), (6,)))
        s.check_coverage(after, 6)
        with self.assertRaises(ValueError):
            s.check_coverage(((1, 3, 2, 2), (5,), (6,)), 6)

    def test_same_pair_shared_cat_and_int_and_full_audit(self):
        d = [[0]*5 for _ in range(5)]
        calls = Counter()

        class Task:
            c = {"money": {"distance_U_per_km": 1}, "routing": {"capacity_kg": 20}}
            ins = {"nodes": [[0, 0, 0, 1]]*5, "distance": d}

            def __init__(self):
                self.route = lru_cache(maxsize=100)(self.calculate)

            @staticmethod
            def identity():
                return {"mock": True}

            @staticmethod
            def calculate(route):
                calls[route] += 1
                bonus = {(1, 2, 3, 4): 2, (1, 3, 2, 4): 5}.get(route, 0)
                return SimpleNamespace(feasible=True, reason="ok", net_benefit=10*len(route)+bonus,
                                       quality_loss_value=0, distance=0, refrigeration_cost=0)

            def evaluate(self, routes):
                return s.audit_totals([amounts(self.route(route)) for route in routes])

        def amounts(score):
            return dict(net_benefit=score.net_benefit, quality_loss_value=score.quality_loss_value,
                        distance=score.distance, refrigeration_cost=score.refrigeration_cost)

        def audit(task, route, score, meter, stream, tag):
            meter.request("route_requests")
            meter.count["independent_route_recomputations"] += 1
            return amounts(score), 0

        task = Task()
        original = dict(net_benefit_U=40, quality_loss_value_U=0, distance_km=0,
                        refrigeration_cost_U=0, used_vehicles=2)
        source = dict(cell=dict(id="fixture", case="mock", geometry="R", search_seed=7200),
                      task={"mock": True}, incumbent=dict(routes=[[1,2], [3,4]], score=original, elapsed_s=0))
        logs = {k: StringIO() for k in ("audit", "states", "pairs", "candidates", "witnesses")}
        ledger = s.Ledger(time.perf_counter()+20)
        coverage = s.check_coverage
        with patch.object(s, "check_coverage", side_effect=lambda r: coverage(r, 4)):
            result = s.evaluate_source(task, source, ledger, logs, audit)
        self.assertEqual([result["arms"][arm]["net_benefit_U"] for arm in s.ARMS], [40,42,45])
        self.assertEqual(ledger.count["strict"], 10)
        self.assertEqual(ledger.count["independent"], 4)
        self.assertEqual(ledger.count["candidate_requests"], 6)
        self.assertEqual(calls[1,2,3,4], 1)
        self.assertEqual(calls[1,3,2,4], 1)
        candidates = [json.loads(line) for line in logs["candidates"].getvalue().splitlines()]
        self.assertEqual(sum(r["CAT"] for r in candidates), 2)
        self.assertEqual(len(candidates), 6)


if __name__ == "__main__":
    unittest.main(verbosity=2)
