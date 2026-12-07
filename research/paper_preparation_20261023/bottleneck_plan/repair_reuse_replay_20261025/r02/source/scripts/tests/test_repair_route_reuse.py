"""Eight token/score-table tests; no original instances or physical model."""
from collections import Counter
import math
from types import SimpleNamespace
import unittest
from unittest.mock import patch

import numpy as np

from experiment_scope import Scope, restricted_scope
import profit_search as original
from repair_route_reuse import ReuseInsertionIndex, repair_reuse


class TokenTask:
    def __init__(self, demand=None, values=None, infeasible=()):
        demand = demand or {}
        self.ins = {'nodes': [[None, None, None, demand.get(i, 1)] for i in range(9)]}
        self.values = values or {}; self.infeasible = set(infeasible); self.calls = []

    def route(self, route):
        route = tuple(route); self.calls.append(route)
        return SimpleNamespace(feasible=route not in self.infeasible,
            net_benefit=self.values.get(route, 10.0 * len(route)))

    def evaluate(self, routes):
        return {'net_benefit_U': sum(self.route(r).net_benefit for r in routes)}


def scope():
    return restricted_scope(Scope('repair-reuse-tokens', frozenset({(0, 'train', 'r101')}), frozenset({'search'})))


class ReuseTests(unittest.TestCase):
    def test_unchanged_route_reused_changed_route_invalidated(self):
        task = TokenTask(); routes = [(1,), (2,)]; stats = {}
        index = ReuseInsertionIndex(task, routes, np.zeros((9, 9), np.float32), 1, stats=stats)
        first = index.options(4)
        computed = stats['exact_options_computed']
        routes[1] = (2, 3); index.changed(3, 1)
        second = index.options(4)
        self.assertEqual(first[0], second[0]); self.assertEqual(stats['exact_options_computed'], computed)
        self.assertEqual(stats['exact_options_reused'], 1)
        routes[0] = (1, 3); index.changed(3, 0); index.options(4)
        self.assertGreater(stats['exact_options_computed'], computed)

    def test_capacity_change_replaces_global_top_and_evaluates_new_position(self):
        task = TokenTask({1: 19000, 2: 1, 3: 1, 4: 1000}); routes = [(1,), (2,)]
        index = ReuseInsertionIndex(task, routes, np.zeros((9, 9), np.float32), 1)
        self.assertEqual(index.shortlist(4)[0][1:3], (0, 0))
        index.options(4); self.assertNotIn((4, 2), task.calls)
        routes[0] = (1, 3); index.changed(3, 0)
        self.assertEqual(index.shortlist(4)[0][1:3], (1, 0))
        index.options(4); self.assertIn((4, 2), task.calls)

    def test_global_top_order_and_stable_option_ties_match_B(self):
        task = TokenTask(); routes = [(1, 2), (3,)]
        heat = np.zeros((9, 9), np.float32)
        b = original.InsertionIndex(task, routes, heat, 8, fallback=False)
        r = ReuseInsertionIndex(task, routes, heat, 8)
        self.assertEqual(r.options(4), b.options(4))
        self.assertEqual([(e[1], e[2]) for e in r.shortlist(4)], [(0, 0), (0, 1), (0, 2), (1, 0), (1, 1)])

    def test_singleton_route_id_is_current_and_K_limit_is_retained(self):
        task = TokenTask(); routes = [(1,)]; heat = np.zeros((9, 9), np.float32)
        index = ReuseInsertionIndex(task, routes, heat, 1)
        self.assertTrue(any(c[1] == 1 and c[3] == (4,) for c in index.options(4)))
        routes.append((3,)); index.changed(3, 1)
        self.assertTrue(any(c[1] == 2 and c[3] == (4,) for c in index.options(4)))
        full = ReuseInsertionIndex(task, [(1,)] * 100, heat, 1)
        self.assertFalse(any(c[1] == 100 for c in full.options(4)))

    def test_cached_infeasible_position_does_not_become_an_option(self):
        task = TokenTask(infeasible={(4, 1)}); routes = [(1,), (2,)]
        index = ReuseInsertionIndex(task, routes, np.zeros((9, 9), np.float32), 1)
        first = index.options(4); calls = task.calls.count((4, 1))
        second = index.options(4)
        self.assertEqual(first, second); self.assertEqual(task.calls.count((4, 1)), calls)
        self.assertTrue(all(c[3] != (4, 1) for c in second))

    def test_cache_hit_obeys_original_cutoff_before_any_oracle(self):
        task = TokenTask(); index = ReuseInsertionIndex(task, [(1,)], np.zeros((9, 9), np.float32), 1, deadline=10)
        with patch.object(original.time, 'perf_counter', return_value=0):
            index.options(4)
        n = len(task.calls)
        with patch.object(original.time, 'perf_counter', return_value=10):
            with self.assertRaises(original.BudgetExpired):index.options(4)
        self.assertEqual(len(task.calls), n)

    def test_two_step_regret_decisions_routes_and_input_alias_match_B(self):
        partial = ((1,), (2,)); removed = (3, 4); heat = np.zeros((9, 9), np.float32)
        with scope():
            b = original.repair(TokenTask(), partial, removed, heatmap=heat, implementation='vectorized', fallback=False)
            r = repair_reuse(TokenTask(), partial, removed, heatmap=heat)
        self.assertEqual(b, r); self.assertEqual(partial, ((1,), (2,))); self.assertEqual(removed, (3, 4))

    def test_close_releases_source_and_other_tasks_have_fresh_options(self):
        heat = np.zeros((9, 9), np.float32); first = ReuseInsertionIndex(TokenTask(), [(1,)], heat, 1)
        first.options(4); first.close()
        self.assertFalse(first.exact); self.assertFalse(first.positions); self.assertIsNone(first.task)
        task = TokenTask(values={(4, 1): 999.0})
        second = ReuseInsertionIndex(task, [(1,)], heat, 1)
        self.assertEqual(second.options(4)[0][0], 989.0)


TESTS = (
    'test_unchanged_route_reused_changed_route_invalidated',
    'test_capacity_change_replaces_global_top_and_evaluates_new_position',
    'test_global_top_order_and_stable_option_ties_match_B',
    'test_singleton_route_id_is_current_and_K_limit_is_retained',
    'test_cached_infeasible_position_does_not_become_an_option',
    'test_cache_hit_obeys_original_cutoff_before_any_oracle',
    'test_two_step_regret_decisions_routes_and_input_alias_match_B',
    'test_close_releases_source_and_other_tasks_have_fresh_options',
)
