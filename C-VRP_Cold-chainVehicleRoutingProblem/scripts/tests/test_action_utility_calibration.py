"""Explicit mathematical, input, scope and held-out-mapping tests; no data I/O."""
import copy
import unittest
from unittest.mock import Mock
import numpy as np
import action_utility_calibration as c
from experiment_scope import Scope, restricted_scope, ScopeViolation


def groups():
    result = []
    rng = np.random.default_rng(771)
    for case in c.CASES:
        for ctx in range(2):
            for customer in (1, 2):
                x = rng.normal(size=(4, 5))
                y = x @ np.array([1., -2., 0.5, 3., -1.])
                result.append(dict(case=case, context=case + str(ctx), context_index=len(result), customer=customer,
                    x=x, positions=[dict(feasible=True, delta_U=float(v)) for v in y]))
    return result


def position(value, rid, pos=0, feasible=True):
    return dict(delta_U=value if feasible else None, feasible=feasible, route_id=rid, position=pos)


class CalibrationTests(unittest.TestCase):
    def test_original_visible_edges_not_shortcut_edges(self):
        inputs, visible = c.partial_inputs(np.zeros((101, 16)), ((1, 2, 3), (4,)), (2,))
        a = inputs['adjacency'][0]
        self.assertEqual(visible, ((1, 3), (4,)))
        self.assertEqual(a[1, 3], 0)
        self.assertEqual(a[0, 1], 1)
        self.assertEqual(a[0, 4], 2)
        self.assertFalse(a[2].any())
        self.assertFalse(a[:, 2].any())

    def test_input_keys_visibility_and_timestep(self):
        source = np.zeros((101, 16), np.float32)
        source[:, 11:] = 0
        batch, _ = c.partial_inputs(source, ((1, 2),), (2,))
        self.assertEqual(set(batch), {'features', 'adjacency', 'timestep'})
        self.assertEqual(batch['features'][0, 2, 10], 0)
        self.assertEqual(batch['features'][0, 1, 10], 1)
        self.assertEqual(batch['features'][0, 0, 10], 1)
        self.assertEqual(batch['timestep'][0], np.float32(batch['adjacency'][0, 1:].sum() / 200))
        self.assertFalse(source.any())

    def test_hidden_route_order_not_input_when_visible_edges_same(self):
        base = np.zeros((101, 16), np.float32)
        a, _ = c.partial_inputs(base, ((1, 2, 3, 4),), (2, 3))
        b, _ = c.partial_inputs(base, ((1, 3, 2, 4),), (2, 3))
        for key in a:
            np.testing.assert_array_equal(a[key], b[key])

    def test_exact_five_feature_algebra(self):
        # Abstract attribute/distance tables exercise algebra, not a customer instance.
        rows = np.zeros((4, 7))
        rows[:, 5] = 10
        rows[1, 3], rows[2, 3], rows[3, 3] = 2, 3, 5
        rows[3, 6], rows[3, 4] = 1, 2
        distances = np.ones((4, 4))
        np.fill_diagonal(distances, 0)
        heat = np.arange(16).reshape((4, 4))
        x = c.feature_matrix(rows, distances, ((1, 2),), 3,
                             [(0, 0, 0, 1), (0, 2, 2, 0)], heat,
                             speed=1, price=1, rate=1, distance_cost=1)
        self.assertEqual(x.shape, (2, 5))
        self.assertEqual(x[0, 0], heat[0, 3] + heat[3, 1] - heat[0, 1])
        self.assertEqual(x[0, 1], -1)
        self.assertEqual(x[0, 2], -10)
        self.assertEqual(x[1, 2], -20)
        self.assertEqual(x[0, 3], -10)
        self.assertEqual(x[1, 3], 0)
        self.assertEqual(x[1, 4], 0)

    def test_archived_edge_mismatch_rejected(self):
        with self.assertRaises(ValueError):
            c.feature_matrix(np.zeros((4, 7)), np.zeros((4, 4)), ((1, 2),), 3,
                             [(0, 0, 2, 1)], np.zeros((4, 4)),
                             speed=1, price=1, rate=1, distance_cost=1)

    def test_held_out_labels_and_scaling_have_no_effect(self):
        g = groups()
        first = c.fit_one(g, c.CASES[0], 'C')
        changed = copy.deepcopy(g)
        for item in changed:
            if item['case'] == c.CASES[0]:
                item['x'] *= 1e8
                for p in item['positions']:
                    p['delta_U'] += 1e9
        self.assertEqual(first, c.fit_one(changed, c.CASES[0], 'C'))
        self.assertNotIn(c.CASES[0], first['training_cases'])

    def test_target_mapping_rejects_cross_instance_use(self):
        g = groups()
        model = c.fit_one(g, c.CASES[0], 'C')
        other = next(item for item in g if item['case'] != c.CASES[0])
        with self.assertRaises(ValueError):
            c.scores(model, other)

    def test_twelve_deterministic_models_no_full_data_refit(self):
        g = groups()
        fits = [c.fit_one(g, case, arm) for case in c.CASES for arm in c.ARMS]
        self.assertEqual(len(fits), 12)
        for model in fits:
            self.assertEqual(len(model['training_cases']), 3)
            self.assertEqual(model, c.fit_one(g, model['target_case'], model['arm']))
        with self.assertRaises(ValueError):
            c.fit_one(g, 'ALL', 'C')

    def test_economic_ablation_has_zero_heat_coefficient(self):
        g = groups()
        model = c.fit_one(g, c.CASES[0], 'A')
        self.assertEqual(model['coefficients'][0], 0)
        item = g[0]
        expected = c.scores(model, item)
        changed = copy.deepcopy(item)
        changed['x'][:, 0] += 1e8
        np.testing.assert_array_equal(expected, c.scores(model, changed))

    def test_constant_label_offset_does_not_change_fit(self):
        g = groups()
        first = c.fit_one(g, c.CASES[0], 'C')
        for item in g:
            for p in item['positions']:
                p['delta_U'] += 10
        second = c.fit_one(g, c.CASES[0], 'C')
        np.testing.assert_allclose(first['coefficients'], second['coefficients'], atol=1e-12)

    def test_invalid_labels_excluded_not_filled_zero(self):
        g = groups()
        first = c.fit_one(g, c.CASES[0], 'C')
        for item in g:
            item['positions'].append(dict(feasible=False, delta_U=None))
            item['x'] = np.concatenate((item['x'], np.ones((1, 5)) * 1e12))
        self.assertEqual(first, c.fit_one(g, c.CASES[0], 'C'))

    def test_zero_variance_is_finite_with_fixed_regularization(self):
        g = groups()
        for item in g:
            item['x'][:, 4] = 7
        model = c.fit_one(g, c.CASES[0], 'C')
        self.assertEqual(model['scales'][4], 1)
        self.assertEqual(model['coefficients'][4], 0)
        self.assertEqual(model['regularization'], 0.01)

    def test_singleton_in_both_oracle_and_shortlist(self):
        positions = [position(20, 9)] + [position(1, j) for j in range(8)]
        score = [0] + [1] * 8
        m = c.metrics(positions, dict(feasible=True, delta_U=15), score)
        self.assertEqual(m['action_regret_U'], 5)
        self.assertEqual(m['existing_regret_U'], 19)
        self.assertFalse(m['best_covered'])

    def test_no_feasible_existing_shortlist_kept_with_null_regret(self):
        positions = [position(20, 9)] + [position(None, j, feasible=False) for j in range(8)]
        m = c.metrics(positions, dict(feasible=True, delta_U=15), [0] + [1] * 8)
        self.assertEqual(m['action_regret_U'], 5)
        self.assertIsNone(m['existing_regret_U'])
        self.assertTrue(m['no_feasible_shortlist'])

    def test_singleton_best_does_not_hide_existing_coverage(self):
        positions = [position(2, 9)] + [position(1, j) for j in range(8)]
        m = c.metrics(positions, dict(feasible=True, delta_U=30), [0] + [1] * 8)
        self.assertEqual(m['action_regret_U'], 0)
        self.assertEqual(m['existing_regret_U'], 1)
        self.assertFalse(m['best_covered'])

    def test_tie_order_uses_route_and_position(self):
        positions = [position(1, j) for j in reversed(range(9))]
        m = c.metrics(positions, dict(feasible=True, delta_U=0), [1] * 9)
        self.assertEqual(m['shortlists'], [(j, 0) for j in range(8)])

    def test_scope_rejected_before_reader(self):
        policy = Scope('unit', frozenset((0, 'train', name) for name in c.CASES), frozenset(('infer',)))
        reader = Mock()
        with restricted_scope(policy), self.assertRaises(ScopeViolation):
            c.require_target('c205', reader)
        reader.assert_not_called()

    def test_admission_boundary_and_case_count(self):
        rows = []
        for case in c.CASES:
            for arm, regret in [('H', 2), ('C', 1.5), ('N', 2.1), ('A', 1.8)]:
                rows.append(dict(case=case, context=case, arm=arm, action_regret_U=regret,
                    existing_regret_U=None, best_covered=False, no_feasible_shortlist=True))
        self.assertEqual(c.aggregate(rows)['decision'], 'PASS_T2_ONLY')
        for row in rows:
            if row['arm'] == 'H':
                row['action_regret_U'] = .4
            elif row['arm'] == 'C':
                row['action_regret_U'] = 0
        report = c.aggregate(rows)
        self.assertFalse(report['gates']['H_regret_above_0_4'])
        self.assertEqual(report['decision'], 'STOP_ACTION_CALIBRATION_T2_RULE')

    def test_fake_clock_and_sixteen_forward_limit(self):
        from action_calibration_admission import Caps
        clock = [0.]
        caps = Caps(now=lambda:clock[0])
        caps.load_start = 0
        for _ in range(16):
            caps.forward()
        with self.assertRaises(RuntimeError):
            caps.forward()
        clock[0] = 300
        with self.assertRaises(TimeoutError):
            caps.check()
        caps.load_start = None
        clock[0] = 900
        with self.assertRaises(TimeoutError):
            caps.check()

    def test_worker_scope_validation_before_io(self):
        from action_calibration_admission import validate
        contexts = [dict(id=case+str(seed)+str(stage),case=case,seed=seed,stage_s=stage)
                    for case in c.CASES for seed in (1000,1001) for stage in (10,50)]
        plan = dict(authorization='AUTHORIZED_T1_T2_ONLY',T3_authorized=False,
                    checkpoint=dict(id='f0_r0',train_seed=2000,steps=1440),contexts=contexts)
        scope = dict(allowed=[dict(fold=0,role='train',case=case) for case in c.CASES],operations=['infer'])
        validate(plan,scope)
        scope['operations'].append('search')
        with self.assertRaises(ValueError):
            validate(plan,scope)

    def test_regularized_gradient_at_solution(self):
        g = groups()
        model = c.fit_one(g,c.CASES[0],'C')
        w = np.asarray(model['coefficients'])
        scale = np.asarray(model['scales'])
        gradient = .02*w
        for item in g:
            if item['case'] == c.CASES[0]:
                continue
            x = item['x']
            y = np.asarray([p['delta_U'] for p in item['positions']])
            z = (x-x.mean(axis=0))/scale
            y = (y-y.mean())/10
            gradient += 2*z.T@(z@w-y)/(3*2*2*len(y))
        np.testing.assert_allclose(gradient,0,atol=1e-12)

