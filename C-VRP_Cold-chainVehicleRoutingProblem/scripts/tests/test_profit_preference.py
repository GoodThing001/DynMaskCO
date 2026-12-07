"""Preference algebra on token graphs, without customer data or optimization."""
import unittest
from unittest.mock import patch
import numpy as np
import jax
jax.config.update('jax_enable_x64', True)
import jax.numpy as jnp
from profit_preference import (canonical, partial, context_key, target,
    symmetric_signature, candidate_score, preference_loss, pair_record, pair_batch, combined_loss, pool_pair)
from experiment_scope import Scope, restricted_scope, ScopeViolation


class PreferenceTests(unittest.TestCase):
    def setUp(self):
        self.a = target(((1, 2), (3, 4)), 5)
        self.b = target(((1, 3), (2, 4)), 5)
        self.z = jnp.arange(25, dtype=jnp.float64).reshape(5, 5)**2 / 30

    def test_customer_row_mass_and_depot_exclusion(self):
        np.testing.assert_array_equal(self.a.sum(1), [0, 1, 1, 1, 1])
        np.testing.assert_array_equal(target(((1,), (2,), (3,), (4,)), 5).sum(1), [0, 1, 1, 1, 1])

    def test_route_order_has_no_score_effect(self):
        np.testing.assert_array_equal(self.a, target(((3, 4), (1, 2)), 5))

    def test_row_offset_cancels(self):
        shifts=jnp.arange(5.)[:, None]*8
        self.assertAlmostEqual(float(candidate_score(self.z,self.a)),float(candidate_score(self.z+shifts,self.a)),12)

    def test_equal_scores_have_log2_loss(self):
        self.assertAlmostEqual(float(preference_loss(self.z,self.a,self.a)),np.log(2),12)

    def test_gradient_exact_difference_and_no_diagonal(self):
        grad=jax.grad(preference_loss)(self.z,self.a,self.b)
        margin=candidate_score(self.z,self.a)-candidate_score(self.z,self.b)
        expected=-jax.nn.sigmoid(-margin)*(self.a-self.b)/4
        np.testing.assert_allclose(grad,expected,atol=1e-12)
        np.testing.assert_array_equal(np.diag(grad),np.zeros(5))

    def test_gradient_matches_finite_difference(self):
        grad=jax.grad(preference_loss)(self.z,self.a,self.b)
        h=1e-5
        fd=(preference_loss(self.z.at[1,2].add(h),self.a,self.b)-preference_loss(self.z.at[1,2].add(-h),self.a,self.b))/(2*h)
        self.assertAlmostEqual(float(grad[1,2]),float(fd),8)

    def test_numerically_stable_extreme_margins(self):
        for factor in (-1e6,1e6):
            self.assertTrue(np.isfinite(float(preference_loss(self.z*factor,self.a,self.b))))

    def test_reverse_symmetry_is_a_mathematical_property(self):
        self.assertEqual(symmetric_signature(((1,2),(3,4)),5),symmetric_signature(((2,1),(4,3)),5))

    def test_context_preserves_unbridged_visible_edges(self):
        a=((1,2,3,4),);b=((2,1,3,4),)
        self.assertEqual(partial(a,{2}),partial(b,{2}))
        self.assertNotEqual(context_key('token',{},a,{2}),context_key('token',{},b,{2}))

    def test_pair_tie_duplicate_unaudited_and_count_rejected(self):
        a=dict(context=1,routes=[[1,2],[3,4]],audited=True,U=3.)
        b=dict(context=1,routes=[[1,3],[2,4]],audited=True,U=2.)
        self.assertEqual(pair_record(1,a,b)['gap_U'],1)
        for change in (dict(U=3.),dict(audited=False),dict(context=2),dict(routes=[[1,2,3,4]]),dict(routes=a['routes'])):
            with self.assertRaises(ValueError):pair_record(1,a,dict(b,**change))

    def test_scope_rejection_precedes_evaluation(self):
        scope=Scope('tokens',frozenset({(0,'train','r101')}))
        with restricted_scope(scope),patch('profit_core.partial_batch') as reader:
            with self.assertRaises(ScopeViolation):pair_batch(None,dict(case='c101'),[],[])
            reader.assert_not_called()

    def test_control_retains_original_ce(self):
        w=jnp.array([0.,1.,1.,1.,1.])
        ce=-(self.a*jax.nn.log_softmax(self.z,axis=-1)).sum()/4
        actual=combined_loss(self.z,self.a,w,None,None,None,preference_enabled=False)
        self.assertAlmostEqual(float(actual),float(ce),12)
        both=combined_loss(self.z,self.a,w,self.z,self.a,self.b,preference_enabled=True)
        self.assertAlmostEqual(float(both-ce),float(preference_loss(self.z,self.a,self.b)),12)

    def test_shared_input_excludes_candidate_targets_and_teacher_times(self):
        from types import SimpleNamespace
        task=SimpleNamespace(fold=0,role='train',ins={'name':'r101'},condition={},evaluate=lambda *a,**k:None)
        context=dict(case='r101',condition={},before_routes=((1,2),(3,4)),removed=[2,3],partial_routes=((1,),(4,)))
        batch=dict(features='visible-features',adjacency='visible-edges',timestep='visible-count',targets='hidden-label',row_weights='label-weights')
        scope=Scope('tokens',frozenset({(0,'train','r101')}))
        with restricted_scope(scope),patch('profit_core.partial_batch',return_value=(batch,None)) as make:
            r=pair_batch(task,context,[[1,2],[3,4]],[[1,3],[2,4]])
            self.assertEqual(r['inputs'],{k:batch[k] for k in ('features','adjacency','timestep')})
            make.assert_called_once_with(task,context['before_routes'],[2,3],'maskco_base')

    def test_pool_pair_cannot_mix_partial_states(self):
        c=dict(context=0,removed=[2,3],partial_routes=((1,),(4,)),candidates=[
            dict(routes=[[1,2],[3,4]],score=dict(net_benefit_U=2,independently_audited=True)),
            dict(routes=[[1,3],[2,4]],score=dict(net_benefit_U=1,independently_audited=True))])
        self.assertEqual(pool_pair(c,0,1)['gap_U'],1)
        c['partial_routes']=((1,4),)
        with self.assertRaises(ValueError):pool_pair(c,0,1)


if __name__ == '__main__':unittest.main()
