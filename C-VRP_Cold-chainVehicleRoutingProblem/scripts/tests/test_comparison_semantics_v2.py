"""Controlled tensors are not customers; route checks use full train originals."""
import argparse
import math
from collections import Counter
from pathlib import Path
import os
import sys
import unittest
for k in ['OMP_NUM_THREADS','OPENBLAS_NUM_THREADS','MKL_NUM_THREADS']:os.environ[k]='1'
os.environ['CUDA_VISIBLE_DEVICES']=''
sys.path.insert(0,str(Path(__file__).resolve().parents[1]))
from project_paths import configure_imports
configure_imports(('comparison_methods_v2','comparison_methods','static_profit'))
import torch
import numpy as np
from policy_v2 import Policy,additive_mask,complete_paths
from environment_v2 import rollout,training_panel,conditions,task_for,ConstructState

class CaDATests(unittest.TestCase):
    @classmethod
    def setUpClass(cls):
        torch.manual_seed(1000);torch.set_num_threads(1)
        cls.policy=Policy('CaDA',torch.device('cpu'))
    def test_illegal_key_has_zero_weight_and_value_cannot_change_glimpse(self):
        q=torch.tensor([[[[1.,0.]]]])
        k=torch.tensor([[[[1.,0.],[0.,1.],[1.,1.]]]])
        v=torch.tensor([[[[1.,0.],[99.,-99.],[500.,500.]]]])
        allowed=torch.tensor([[[True,False,False]]]);mask=additive_mask(allowed)
        weight=((q@k.transpose(-1,-2))/math.sqrt(2)+mask[:,None]).softmax(-1)
        self.assertTrue(torch.equal(weight[0,0,0,1:],torch.zeros(2)))
        a=self.policy.native.multi_head_attention(q,k,v,mask)
        changed=v.clone();changed[...,1:,:]=-1000000
        b=self.policy.native.multi_head_attention(q,k,changed,mask)
        self.assertTrue(torch.equal(a,b));self.assertTrue(torch.equal(a,torch.tensor([[[1.,0.]]])))
    def test_distinct_forced_starts_zero_score_gradient(self):
        t=task_for('r101',conditions()[0]);self.policy.train()
        first=[];original=self.policy.log_probs
        def capture(*args,**kwargs):
            lp=original(*args,**kwargs)
            if not first:lp.retain_grad();first.append(lp)
            return lp
        self.policy.log_probs=capture
        try:rs,sc,ll,diag=rollout(self.policy,t,starts=4,sample=True)
        finally:self.policy.log_probs=original
        self.assertEqual(diag['forced_first_customers'],[1,2,3,4])
        self.assertTrue(diag['forced_first_excluded_from_gradient'])
        self.assertTrue(all(tuple(r[0])[0]==i for r,i in zip(rs,[1,2,3,4])))
        self.assertTrue(all(s['independently_audited'] for s in sc))
        self.assertTrue(torch.isfinite(ll).all())
        ll.sum().backward()
        self.assertIsNotNone(first[0].grad)
        self.assertTrue(torch.equal(first[0].grad,torch.zeros_like(first[0].grad)))
        self.policy.zero_grad(set_to_none=True)
    def test_six_conditions_complete_original_instances(self):
        panel=training_panel();self.assertEqual(len(panel),228)
        self.assertEqual(len({r['case'] for r in panel}),38)
        for c in conditions():
            t=task_for('r101',c);t.evaluate(t.initial(),audit=True)
            self.assertEqual(len(t.ins['nodes']),101)

class DeepACOTests(unittest.TestCase):
    def test_all_real_directed_edges_deposited_once_without_padding(self):
        torch.set_num_threads(1);p=Policy('DeepACO',torch.device('cpu'));p.eval()
        t=task_for('r101',conditions()[0]);r=t.initial()
        solutions=[r,tuple((i,) for i in range(1,101)),tuple(reversed(r)),tuple((i,) for i in range(100,0,-1))]
        scores=[t.evaluate(x,audit=True) for x in solutions]
        p.encode(t);before=p.aco.pheromone.clone();expected=before*p.aco.decay
        paths=complete_paths(solutions,p.device)
        self.assertGreater(len(set(len(x) for x in paths)),1)
        for sol,path,score in zip(solutions,paths,scores):
            actual=Counter(zip(path.tolist(),path.tolist()[1:]))
            correct=Counter((a,b) for route in sol for a,b in zip((0,)+tuple(route),tuple(route)+(0,)))
            self.assertEqual(actual,correct);self.assertNotIn((0,0),actual)
            for (a,b),n in correct.items():expected[a,b]+=n/score['equivalent_loss_cost_U']
        p.update_pheromone(solutions,scores)
        self.assertTrue(torch.allclose(p.aco.pheromone,expected,atol=2e-7,rtol=0))
        self.assertEqual(float(p.aco.pheromone[0,0]),float(before[0,0]*.9))

if __name__=='__main__':
    parser=argparse.ArgumentParser();parser.add_argument('--method',choices=['CaDA','DeepACO'],required=True);a,extra=parser.parse_known_args()
    suite=unittest.defaultTestLoader.loadTestsFromTestCase(CaDATests if a.method=='CaDA' else DeepACOTests)
    result=unittest.TextTestRunner(verbosity=2).run(suite);sys.exit(not result.wasSuccessful())
