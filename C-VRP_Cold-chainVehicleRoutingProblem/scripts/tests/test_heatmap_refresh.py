"""Abstract graph/input and oracle tests; no customer instances or weights."""
from types import SimpleNamespace
import unittest
from unittest.mock import patch
import numpy as np
import heatmap_refresh as h
import profit_search
from experiment_scope import Scope,restricted_scope
from timed_search import SearchClock

class Index:
    seen=[]
    def __init__(self,task,routes,heatmap,*a):self.routes=routes;self.heat=heatmap
    def options(self,i):
        self.seen.append((len(self.routes),i,self.heat))
        return [(float(self.heat[i,0]),len(self.routes),0,(i,))]

class Refresh(unittest.TestCase):
    def setUp(self):
        self.scope=restricted_scope(Scope('abstract',frozenset({(0,'train','r101')}),frozenset({'search'})))
        self.scope.__enter__();self.addCleanup(self.scope.__exit__,None,None,None)
        self.features=np.zeros((1,11,16),np.float32)
        self.heat=np.zeros((11,11),np.float32);self.heat[:,0]=np.arange(11)
        self.task=SimpleNamespace(evaluate=lambda *a,**k:dict(net_benefit_U=0.))
    def test_initial_interface_is_exact_baseline_input(self):
        batch=dict(features=self.features,adjacency=np.zeros((1,11,11),np.float32),timestep=np.zeros(1,np.float32),targets='hidden labels',row_weights='training-only')
        with patch.object(h,'partial_batch',return_value=(batch,())):
            actual,partial=h.initial_input(self.task,((1,2),),(1,))
        self.assertEqual(set(actual),set(h.INPUTS));self.assertEqual(partial,())
        for key in h.INPUTS:self.assertIs(actual[key],batch[key])
    def test_refresh_visible_edges_and_pending_flags(self):
        b=h.refreshed_input(self.features,((1,3),(2,5,4)),(6,7,8,9,10))
        expected=np.zeros((11,11),np.float32)
        for a,c in ((0,1),(1,3),(3,0),(0,2),(2,5),(5,4),(4,0)):
            expected[a,c]+=1;expected[c,a]+=1
        np.testing.assert_array_equal(b['adjacency'][0],expected)
        np.testing.assert_array_equal(b['features'][0,:6,10],np.ones(6))
        np.testing.assert_array_equal(b['features'][0,6:,10],np.zeros(5))
        self.assertFalse(np.any(b['adjacency'][0,6:,:]));self.assertFalse(np.any(b['adjacency'][0,:,6:]))
    def test_refresh_does_not_mutate_static_features(self):
        before=self.features.copy();b=h.refreshed_input(self.features,((1,2,3,4,5),),range(6,11))
        np.testing.assert_array_equal(self.features,before)
        np.testing.assert_array_equal(b['features'][...,:10],before[...,:10])
        np.testing.assert_array_equal(b['features'][...,11:],before[...,11:])
    def test_refresh_has_no_teacher_or_full_route_argument(self):
        import inspect
        self.assertEqual(tuple(inspect.signature(h.refreshed_input).parameters),('features','partial','pending'))
    def test_hidden_ids_in_visible_routes_are_rejected(self):
        with self.assertRaises(ValueError):h.refreshed_input(self.features,((1,2,3,4,6),),range(6,11))
    def test_control_matches_original_vectorized_repair(self):
        with patch.object(h,'InsertionIndex',Index),patch.object(profit_search,'InsertionIndex',Index):
            old=profit_search.repair(self.task,(),range(1,11),heatmap=self.heat,implementation='vectorized',fallback=False)
            new,order=h.repair(self.task,(),range(1,11),self.heat,deadline=float('inf'),stats={})
        self.assertEqual(old,new);self.assertEqual(order,tuple(range(10,0,-1)))
    def test_refresh_once_after_five_and_resorts_remaining(self):
        other=-self.heat;calls=[];Index.seen=[]
        def refresh(partial,pending,inserted):
            calls.append((partial,pending,inserted));return other
        with patch.object(h,'InsertionIndex',Index):
            _,order=h.repair(self.task,(),range(1,11),self.heat,deadline=float('inf'),stats={},refresh=refresh)
        self.assertEqual(order,(10,9,8,7,6,1,2,3,4,5));self.assertEqual(len(calls),1)
        self.assertEqual(calls[0][1],(1,2,3,4,5));self.assertEqual(calls[0][2],(10,9,8,7,6))
        for inserted,i,heat in Index.seen:self.assertIs(heat,self.heat if inserted<5 else other)
    def test_control_never_requests_refresh(self):
        with patch.object(h,'InsertionIndex',Index):
            _,order=h.repair(self.task,(),range(1,11),self.heat,deadline=float('inf'),stats={})
        self.assertEqual(len(order),10)
    def test_late_refresh_cannot_finish_repair(self):
        clock=[0.]
        def refresh(*a):clock[0]=60.001;return self.heat
        with patch.object(h,'InsertionIndex',Index),patch.object(profit_search.time,'perf_counter',lambda:clock[0]):
            with self.assertRaises(h.BudgetExpired):h.repair(self.task,(),range(1,11),self.heat,deadline=60,stats={},refresh=refresh)
    def test_late_audit_preserves_best(self):
        clock=[0.];value=[5.]
        def evaluate(r,*,audit=False):return dict(net_benefit_U=value[0],independently_audited=audit)
        task=SimpleNamespace(evaluate=evaluate)
        c=SearchClock(task,60,now=lambda:clock[0]);c.offer(((1,),),0)
        clock[0]=60.001;value[0]=9.
        self.assertFalse(c.offer(((2,),),1));self.assertEqual(c.events[-1]['score']['net_benefit_U'],5.)
    def test_infeasible_candidate_cannot_replace_best(self):
        task=SimpleNamespace(evaluate=lambda r,**k:dict(net_benefit_U=1.,independently_audited=True))
        c=SearchClock(task,60,now=lambda:0.);c.offer(((1,),),0)
        task.evaluate=lambda *a,**k:(_ for _ in ()).throw(ValueError('mock infeasible'))
        with self.assertRaises(ValueError):c.offer(((2,),),1)
        self.assertEqual(c.events[-1]['routes'],[[1]])

if __name__=='__main__':unittest.main()
