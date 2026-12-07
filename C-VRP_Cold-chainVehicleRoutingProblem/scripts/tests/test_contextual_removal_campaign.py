"""Data-free checks for the campaign's new mathematical and runtime interfaces."""
import json
import os
from pathlib import Path
import sys
import unittest
import numpy as np
sys.path.insert(0,str(Path(__file__).resolve().parents[1]/'static_profit'))
from contextual_removal_model import initialize,forward,backward,masked,centred_loss_gradient,probabilities
from contextual_removal_features import candidates,topology
from contextual_removal_worker import Quota,matrix,uniform_pool,Removal,filter_training

class Checks(unittest.TestCase):
    def setUp(self):
        self.rng=np.random.default_rng(11);self.p=initialize(6100)
        self.x=self.rng.normal(size=(5,10,16));self.z=self.rng.normal(size=(5,10))
    def test_01_parameter_bound_and_tensor_shapes(self):
        self.assertEqual(sum(v.size for v in self.p.values()),1953)
        self.assertEqual(forward(self.p,self.x,self.z).shape,(5,))
    def test_02_set_permutation(self):
        np.testing.assert_allclose(forward(self.p,self.x,self.z),forward(self.p,self.x[:,::-1],self.z),atol=1e-14)
    def test_03_actual_parameter_gradient(self):
        y,c=forward(self.p,self.x,self.z,True);dy=np.asarray([.1,.3,-.4,.2,-.2]);g=backward(self.p,c,dy)
        for key,index in (('w1',(0,0)),('w2',(3,6)),('w3',(4,8)),('w4',(1,0)),('b4',(0,))):
            old=self.p[key][index];eps=1e-6
            self.p[key][index]=old+eps;a=forward(self.p,self.x,self.z)@dy
            self.p[key][index]=old-eps;b=forward(self.p,self.x,self.z)@dy
            self.p[key][index]=old
            self.assertAlmostEqual((a-b)/(2*eps),g[key][index],places=7)
    def test_04_group_centring_invariance(self):
        group=dict(x=self.x,z=self.z,a=np.asarray([1.,0.,3.,0.,2.]))
        a,g=centred_loss_gradient(self.p,[group],2.)
        b,h=centred_loss_gradient(self.p,[dict(group,a=group['a']+100)],2.)
        self.assertAlmostEqual(a,b,places=12)
        for k in g:np.testing.assert_allclose(g[k],h[k],atol=1e-12)
    def test_05_N_masks_dynamic_channels(self):
        x,z=masked(self.x,self.z,'N');np.testing.assert_array_equal(x[:,:,[0,13,14,15]],self.x[:,:,[0,13,14,15]])
        self.assertTrue((x[:,:,1:13]==0).all());self.assertTrue((z[:,4:]==0).all())
    def test_06_ties_and_exploration(self):
        np.testing.assert_allclose(probabilities([1,1,0]),[.75/2+.25/3,.75/2+.25/3,.25/3])
        np.testing.assert_allclose(probabilities([0,0,0]),[1/3]*3)
    def test_07_feature_interface_no_labels(self):
        source=(np.arange(101*16).reshape(101,16),np.arange(6))
        x,z=candidates(source,((1,2),(3,4)),[(1,2),(3,4)])
        np.testing.assert_array_equal(x[0],source[0][[1,2]])
        self.assertEqual(z.shape,(2,10));self.assertEqual(topology(((1,2),(3,4)),(1,2)),(.5,1.,.5,1.))
    def test_08_uniform_pool_rng(self):
        a=uniform_pool(np.random.default_rng(1));b=uniform_pool(np.random.default_rng(1))
        self.assertEqual(a,b);self.assertEqual(len({tuple(sorted(r)) for r in a}),8)
        self.assertTrue(all(len(set(r))==10 and all(1<=i<=100 for i in r) for r in a))
    def test_09_core_cannot_use_post_allowance(self):
        q=Quota({});q.core=180000000
        with self.assertRaisesRegex(RuntimeError,'core pool'):q.route()
        q.phase='closing';q.route();self.assertEqual(q.core,180000000);self.assertEqual(q.post_requests,1)
        with self.assertRaises(RuntimeError):q.require_core()
    def test_10_independent_pool_and_unit_cap(self):
        q=Quota({});q.begin_cell('mock');q.cell_requests=2999999;q.independent_route()
        with self.assertRaises(RuntimeError):q.route()
        q.end_cell();q.independent=2000000
        with self.assertRaises(RuntimeError):q.independent_route()
    def test_11_locked_matrix_balance(self):
        a=matrix('V1');b=matrix('V2');c=matrix('V1',True)
        self.assertEqual((len(a),len(b),len(c)),(32,32,24));self.assertEqual(len({r['id'] for r in a}),32)
        self.assertEqual({r['seed'] for r in c},{4200,4201})
    def test_12_old_split_and_source_isolation(self):
        held=dict(id='h',case='r101',origin='old',routes=((1,2),),candidates=[])
        train=dict(id='t',case='r201',origin='old',routes=((2,1),),candidates=[])
        leak=dict(id='n',case='r201',origin='new',routes=((1,2),),candidates=[])
        inv=dict(split_scale_permutation_references=[dict(heldout_case='r101',training_group_ids=['t'])])
        selected,excluded=filter_training([held,train,leak],'r101',inv)
        self.assertEqual([g['id'] for g in selected],['t']);self.assertEqual(excluded,['n'])
    def test_13_B_random_stream_unchanged(self):
        adapter=Removal(dict(seed=4100,arm='B'),None,{},None,None,None)
        expected=np.random.default_rng(4100)
        for _ in range(4):np.testing.assert_array_equal(adapter.rng.choice(np.arange(1,101),10,False),expected.choice(np.arange(1,101),10,False))
    def test_14_checkpoint_and_project_code_not_in_model(self):
        module=Path(__file__).resolve().parents[1]/'static_profit/contextual_removal_model.py'
        text=module.read_text();self.assertNotIn('import jax',text);self.assertNotIn('ProfitTask',text)
        self.assertNotIn('route(',text);self.assertNotIn('load_checkpoint',text)

if __name__=='__main__':unittest.main()
