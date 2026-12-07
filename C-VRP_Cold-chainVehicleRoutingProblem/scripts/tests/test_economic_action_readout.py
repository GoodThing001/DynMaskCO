"""Explicit P0 token-array tests; no instance, checkpoint or routing imports."""
import ast
from collections import Counter
import inspect
from types import SimpleNamespace
import unittest

import jax
import jax.numpy as jnp
import numpy as np
from flax import nnx

from project_paths import MASKCO_ROOT
import economic_action_readout as h
from economic_action_readout_quota import PreparedReadoutQuota
from action_calibration_quota_v2 import QuotaExceeded


CASES = (
    'test_01_identity_matches_actual_base_readout_component',
    'test_02_untied_head_expresses_reverse_insertion_difference',
    'test_03_tied_head_restores_reverse_invariance',
    'test_04_direction_gradient_through_independent_parameters',
    'test_05_tied_parameter_direction_gradient_is_zero',
    'test_06_cached_backbone_and_final_norm_gradients_are_stopped',
    'test_07_online_interface_calls_embedding_once_and_excludes_labels',
    'test_08_wm_source_ce_uses_undirected_counts_and_depot_exclusion',
    'test_09_pair_targets_exclude_missing_infeasible_and_singleton',
    'test_10_stable_best_tie_gap_weight_and_group_mean',
    'test_11_shuffle_is_fixed_within_customer_and_context',
    'test_12_label_geometry_split_and_shared_600_step_schedule',
    'test_13_declared_head_losses_and_head_only_parameter_tree',
    'test_14_forward_cap_and_reserved_cell_closing',
    'test_15_online_post_conservation_and_no_search_after_closing',
    'test_16_static_request_envelope',
)


def reverse_margin(parameters, z):
    heat = jax.nn.log_softmax(h.logits_from_cache(z, parameters, logit_scale=.5), axis=-1)
    if heat.ndim == 3:
        heat = heat[0]
    return (heat[0, 2] + heat[2, 1] - heat[0, 1]
            - heat[1, 2] - heat[2, 0] + heat[1, 0])


def token_positions():
    return [dict(context='token_context', customer=2, route_id=rid, position=pos,
                 a=a, b=b, kind='existing', feasible=True, delta_U=value)
            for rid, pos, a, b, value in ((0, 0, 0, 1, 30.), (0, 1, 1, 0, 20.),
                                          (1, 0, 0, 3, 10.))]


class ReadoutPreparationTests(unittest.TestCase):
    def setUp(self):
        self.z = jnp.array([[2., 0.], [0., 1.], [1., 3.], [-1., 2.]], dtype=jnp.float32)
        self.parameters = h.identity_parameters(2)

    def test_01_identity_matches_actual_base_readout_component(self):
        # Execute only the upstream component, without constructing a TSP/CVRP model.
        tree = ast.parse((MASKCO_ROOT / 'models/TSPModel.py').read_text(encoding='utf-8'))
        cls = next(n for n in tree.body if isinstance(n, ast.ClassDef) and n.name == 'TSPModel')
        method = next(n for n in cls.body if isinstance(n, ast.FunctionDef) and n.name == 'feature2logit')
        module = ast.Module(body=[ast.ImportFrom(module='__future__', names=[ast.alias(name='annotations')], level=0), method], type_ignores=[])
        namespace = {'jnp': jnp}
        exec(compile(ast.fix_missing_locations(module), 'upstream_feature2logit_component', 'exec'), namespace)
        norm = nnx.RMSNorm(2, epsilon=1e-6, dtype=None, use_scale=True, rngs=nnx.Rngs(0))
        norm.scale.value = jnp.array([1.2, .7], dtype=jnp.float32)
        reference = SimpleNamespace(apply_final_norm=True, final_norm=norm,
                                    final_logit_scale=.5, final_softcap=None)
        raw = self.z[None]
        expected = namespace['feature2logit'](reference, raw)
        actual = h.logits_from_cache(norm(raw), self.parameters, logit_scale=.5)
        np.testing.assert_allclose(actual, expected, rtol=0, atol=1e-5)
        np.testing.assert_array_equal(np.diag(np.asarray(actual[0])), np.diag(np.asarray(expected[0])))
        np.testing.assert_allclose(jax.nn.log_softmax(actual, axis=-1),
                                   jax.nn.log_softmax(expected, axis=-1), rtol=0, atol=1e-5)

    def test_02_untied_head_expresses_reverse_insertion_difference(self):
        self.parameters['key']['kernel'] = jnp.array([[1., .25], [0., 1.]], dtype=jnp.float32)
        self.assertGreater(abs(float(reverse_margin(self.parameters, self.z))), .1)

    def test_03_tied_head_restores_reverse_invariance(self):
        shared = jnp.array([[1., .2], [-.3, .7]], dtype=jnp.float32)
        parameters = {'query': {'kernel': shared}, 'key': {'kernel': shared}}
        self.assertLess(abs(float(reverse_margin(parameters, self.z))), 3e-6)
        heat = np.asarray(jax.nn.log_softmax(h.logits_from_cache(self.z, parameters), axis=-1))
        self.assertGreater(abs(float(heat[0, 1] - heat[1, 0])), 1e-3)

    def test_04_direction_gradient_through_independent_parameters(self):
        gradient = jax.grad(reverse_margin)(self.parameters, self.z)
        q, k = gradient['query']['kernel'], gradient['key']['kernel']
        self.assertGreater(float(jnp.linalg.norm(q)), .1)
        self.assertGreater(float(jnp.linalg.norm(k)), .1)
        np.testing.assert_allclose(q, -k, atol=2e-6)
        epsilon = .001
        plus, minus = h.identity_parameters(2), h.identity_parameters(2)
        plus['query']['kernel'] = plus['query']['kernel'].at[0, 1].add(epsilon)
        minus['query']['kernel'] = minus['query']['kernel'].at[0, 1].add(-epsilon)
        finite_difference = (reverse_margin(plus, self.z) - reverse_margin(minus, self.z)) / (2 * epsilon)
        self.assertAlmostEqual(float(finite_difference), float(q[0, 1]), delta=.002)

    def test_05_tied_parameter_direction_gradient_is_zero(self):
        def tied(kernel):
            return reverse_margin({'query': {'kernel': kernel}, 'key': {'kernel': kernel}}, self.z)
        np.testing.assert_allclose(jax.grad(tied)(jnp.eye(2)), 0., atol=3e-6)

    def test_06_cached_backbone_and_final_norm_gradients_are_stopped(self):
        self.parameters['key']['kernel'] = jnp.array([[1., .25], [0., 1.]], dtype=jnp.float32)
        features = jnp.ones((1, 4, 16), dtype=jnp.float32)
        adjacency, timestep = jnp.zeros((1, 4, 4)), jnp.zeros(1)
        def objective(backbone_token, norm_token):
            cached = h.frozen_embedding(features, adjacency, timestep,
                embed_once=lambda f, a, t: backbone_token[None],
                final_norm=lambda x: x * norm_token)
            return reverse_margin(self.parameters, cached)
        g_backbone, g_norm = jax.grad(objective, argnums=(0, 1))(self.z, jnp.ones(2))
        np.testing.assert_array_equal(g_backbone, np.zeros((4, 2)))
        np.testing.assert_array_equal(g_norm, np.zeros(2))
        np.testing.assert_array_equal(jax.grad(lambda z: reverse_margin(self.parameters, z))(self.z), np.zeros((4, 2)))

    def test_07_online_interface_calls_embedding_once_and_excludes_labels(self):
        features, adjacency, timestep = np.zeros((1, 4, 16), np.float32), np.eye(4)[None], np.zeros(1)
        calls = []
        def embedding(f, a, t):
            self.assertIs(f, features)
            self.assertIs(a, adjacency)
            self.assertIs(t, timestep)
            calls.append('one abstract encode/decode')
            return self.z[None]
        actual = h.online_logits(features, adjacency, timestep, embed_once=embedding,
            final_norm=lambda x: x, parameters=self.parameters)
        self.assertEqual(actual.shape, (1, 4, 4))
        self.assertEqual(len(calls), 1)
        forbidden = {'teacher_order', 'teacher_times', 'before_routes', 'delta_U', 'targets', 'economic_features'}
        self.assertFalse(forbidden & set(inspect.signature(h.online_logits).parameters))
        with self.assertRaises(TypeError):
            h.online_logits(features, adjacency, timestep, embed_once=embedding,
                final_norm=lambda x: x, parameters=self.parameters, delta_U=1.)
        self.assertEqual(len(calls), 1)
        np.testing.assert_array_equal(features, np.zeros((1, 4, 16)))

    def test_08_wm_source_ce_uses_undirected_counts_and_depot_exclusion(self):
        targets, weights = h.wm_ce_targets(((1, 2), (3,)), token_count=4)
        np.testing.assert_array_equal(targets[1], [.5, 0., .5, 0.])
        np.testing.assert_array_equal(targets[3], [1., 0., 0., 0.])
        self.assertEqual(weights[0], 0.)
        np.testing.assert_array_equal(weights[1:], np.ones(3))
        other, _ = h.wm_ce_targets(((2, 1), (3,)), token_count=4)
        np.testing.assert_array_equal(other, targets)
        base = np.zeros((4, 16), np.float32)
        inputs, visible = h.partial_inputs(base, ((1, 2), (3,)), (2,))
        self.assertEqual(set(inputs), {'features', 'adjacency', 'timestep'})
        self.assertNotIn('targets', inputs)
        self.assertEqual(visible, ((1,), (3,)))

    def test_09_pair_targets_exclude_missing_infeasible_and_singleton(self):
        rows = token_positions()
        rows.extend([dict(rows[0], feasible=False, delta_U=None, route_id=2),
                     dict(rows[0], delta_U='', route_id=3),
                     dict(rows[0], kind='singleton', delta_U=1000., route_id=4)])
        targets = h.build_pair_targets(rows, context_index=0)
        self.assertEqual(len(targets['coefficient']), 2)
        self.assertEqual(targets['excluded_existing_rows'], 2)
        self.assertEqual(len(targets['assigned_labels']), 3)
        positions = [dict(route_id=0, position=i, feasible=(i == 8), delta_U=(10. if i == 8 else None)) for i in range(9)]
        result = h.metrics(positions, dict(feasible=True, delta_U=20.), list(range(9, 0, -1)))
        self.assertEqual(result['action_regret_U'], 0.)
        self.assertTrue(result['no_feasible_shortlist'])
        self.assertIsNone(result['existing_regret_U'])

    def test_10_stable_best_tie_gap_weight_and_group_mean(self):
        rows = token_positions()
        rows[1]['delta_U'] = 30.
        pairs = h.build_pair_targets(list(reversed(rows)), context_index=0)
        self.assertEqual(pairs['winner'].tolist(), [[0, 2, 1]])
        self.assertEqual(pairs['coefficient'].tolist(), [1.])
        heat_logits = h.logits_from_cache(self.z, self.parameters, logit_scale=.5)
        heat = jax.nn.log_softmax(heat_logits, axis=-1)
        expected = jax.nn.softplus(-((heat[0, 2] + heat[2, 1] - heat[0, 1])
                                    - (heat[0, 2] + heat[2, 3] - heat[0, 3])))
        self.assertAlmostEqual(float(h.action_loss(heat_logits, pairs)), float(expected), places=5)
        no_pair = h.build_pair_targets(rows[:1], context_index=0)
        self.assertEqual(no_pair['active_groups'], 0)
        self.assertEqual(float(h.action_loss(heat_logits, no_pair)), 0.)

    def test_11_shuffle_is_fixed_within_customer_and_context(self):
        rows = token_positions()
        rows += [dict(r, customer=3, delta_U=r['delta_U'] + 100.) for r in token_positions()]
        original = [r.copy() for r in rows]
        a = h.build_pair_targets(rows, context_index=4, shuffle_group='R')
        b = h.build_pair_targets(list(reversed(rows)), context_index=4, shuffle_group='R')
        self.assertEqual(a['assigned_labels'], b['assigned_labels'])
        self.assertEqual(rows, original)
        for customer in (2, 3):
            assigned = sorted(r[3] for r in a['assigned_labels'] if r[0] == customer)
            self.assertEqual(assigned, sorted(r['delta_U'] for r in rows if r['customer'] == customer))
        with self.assertRaises(ValueError):
            h.build_pair_targets(rows + [dict(rows[0], context='different')], context_index=4)

    def test_12_label_geometry_split_and_shared_600_step_schedule(self):
        contexts = [dict(id=f'{case}_{j}', case=case, fold=0, role='train')
                    for case in h.CASE_GROUP for j in range(4)]
        training, heldout = h.label_split(contexts, 'R')
        self.assertEqual({c['case'] for c in training}, {'r101', 'r201'})
        self.assertEqual({c['case'] for c in heldout}, {'rc101', 'rc201'})
        schedule = h.context_schedule([c['id'] for c in training], 'R')
        self.assertEqual(len(schedule), 600)
        self.assertEqual(set(Counter(schedule).values()), {75})
        self.assertEqual(schedule, h.context_schedule([c['id'] for c in reversed(training)], 'R'))
        with self.assertRaises(ValueError):
            h.label_split([dict(contexts[0], role='validation')], 'R')

    def test_13_declared_head_losses_and_head_only_parameter_tree(self):
        targets, weights = h.wm_ce_targets(((1, 2), (3,)), token_count=4)
        pairs = h.build_pair_targets(token_positions(), context_index=0)
        for arm in ('Q', 'T', 'S'):
            total, parts = h.head_loss(self.parameters, self.z, targets, weights, pairs, arm=arm)
            expected = parts['CE'] + .01 * parts['R_identity'] + (0. if arm == 'Q' else .1 * parts['action'])
            self.assertAlmostEqual(float(total), float(expected), places=6)
            self.assertEqual(float(parts['R_identity']), 0.)
        gradient = jax.grad(lambda p: h.head_loss(p, self.z, targets, weights, pairs, arm='T')[0])(self.parameters)
        self.assertEqual(set(gradient), {'query', 'key'})
        self.assertEqual(len(jax.tree_util.tree_leaves(gradient)), 2)
        self.assertTrue(all(np.isfinite(np.asarray(v)).all() for v in jax.tree_util.tree_leaves(gradient)))
        self.assertEqual(sum(v.size for v in jax.tree_util.tree_leaves(h.identity_parameters())), 131072)
        with self.assertRaises(ValueError):
            h.logits_from_cache(self.z, dict(self.parameters, backbone={'kernel': jnp.eye(2)}))

    def test_14_forward_cap_and_reserved_cell_closing(self):
        quota = PreparedReadoutQuota()
        for _ in range(7):
            quota.forward()
        quota.begin_cell('abstract')
        quota.forwards, quota.search_forwards = 60007, 60000
        quota.forward()
        self.assertEqual(quota.forwards, 60008)
        quota.route(quota.CELL - quota.CELL_CLOSE)
        with self.assertRaises(QuotaExceeded):
            quota.route()
        first = quota.first_failure
        quota.begin_closing()
        quota.route(200)
        self.assertEqual(quota.cell_requests, 3000000)
        with self.assertRaises(QuotaExceeded):
            quota.forward()
        self.assertEqual(quota.first_failure, first)

    def test_15_online_post_conservation_and_no_search_after_closing(self):
        quota = PreparedReadoutQuota()
        quota.route(quota.ONLINE - quota.CLOSE)
        quota.forward()
        quota.begin_cell('abstract')
        quota.begin_closing()
        quota.route(200)
        quota.end_cell()
        quota.begin_post()
        quota.route(quota.POST)
        self.assertEqual(quota.total, 150000000 - 12800 + 200 + 1600000)
        self.assertLessEqual(quota.total, quota.TOTAL)
        with self.assertRaises(QuotaExceeded):
            quota.forward()
        limit = PreparedReadoutQuota()
        limit.forward()
        limit.begin_cell('abstract')
        limit.search_forwards, limit.forwards = 99993, 99994
        with self.assertRaises(QuotaExceeded):
            limit.forward()

    def test_16_static_request_envelope(self):
        per_reconstruction = sum(range(1, 11)) * (8 + 8 + 1) + 100 + 100 + 100 + 200
        self.assertEqual(per_reconstruction, 1435)
        initializer = 200 * 100 + 100 + 500
        self.assertEqual(initializer, 20600)
        online = 99993 * per_reconstruction + 64 * initializer + 64 * 200 + 7 * 100 + 100
        self.assertEqual(online, 144821955)
        self.assertLess(online, PreparedReadoutQuota.ONLINE)
        self.assertLess(PreparedReadoutQuota.ONLINE + PreparedReadoutQuota.POST, PreparedReadoutQuota.TOTAL)
