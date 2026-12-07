"""Sampling, accounting and admission on abstract token graphs and mock oracles."""
from functools import lru_cache
from types import SimpleNamespace
import unittest
from unittest.mock import patch
import numpy as np
from preference_collection import (Meter,CollectionLimit,CollectionIndex,position_order,reconstruct,
    metered_task,audited,context_analysis,admission,CASES)
from profit_search import InsertionIndex,repair
from experiment_scope import Scope,restricted_scope,ScopeViolation,require_case


class DemandOnly:
    def __getitem__(self,token):return (None,None,None,0)


class MockOracle:
    def __init__(self):
        self.ins={'nodes':DemandOnly()};self.calls=0
        def route(r):
            self.calls+=1
            return SimpleNamespace(feasible=True,net_benefit=float(sum((j+1)*(i+3) for j,i in enumerate(r))))
        self.model=SimpleNamespace(route=route)
        self.route=lru_cache(30000)(route)
    def evaluate(self,routes):
        return dict(net_benefit_U=sum(self.route(r).net_benefit for r in routes))


class CollectionTests(unittest.TestCase):
    def setUp(self):
        self.scope=Scope('abstract',frozenset({(0,'train','r101')}),frozenset({'search'}))
    def test_fixed_index_choices_equal_original(self):
        for heat in (np.arange(25,dtype=np.float32).reshape(5,5),-np.arange(25,dtype=float).reshape(5,5)):
            old=MockOracle();new=MockOracle();m=Meter()
            a=InsertionIndex(old,[(1,2),(3,)],heat,8,stats={},fallback=False).options(4)
            b=CollectionIndex(new,[(1,2),(3,)],heat,8,stats={},fallback=False,meter=m,context=0,arm=0,step=0,trace=[]).options(4)
            self.assertEqual(a,b);self.assertEqual(m.candidate_requests,6)
    def test_fixed_reconstruction_equal_original_no_alias(self):
        p=((1,),(3,));removed=(2,4);heat=np.arange(25,dtype=np.float32).reshape(5,5)
        m=Meter();m.begin_repair()
        with restricted_scope(self.scope):
            a=repair(MockOracle(),p,removed,heatmap=heat,topk=8,implementation='vectorized',fallback=False)
            b=reconstruct(MockOracle(),p,removed,heat,meter=m,context=0,arm=0,stats={},shortlists=[],steps=[])
        self.assertEqual(a,b);self.assertEqual(p,((1,),(3,)));self.assertEqual(removed,(2,4))
    def test_gumbel_reproducible_and_without_replacement(self):
        q=np.linspace(-1,1,30);rid=np.arange(30);pos=np.zeros(30,dtype=int)
        args=dict(context=3,arm=2,step=4,customer=7)
        a=position_order(q,rid,pos,**args)
        np.random.default_rng(999).gumbel(size=100)
        b=position_order(q,rid,pos,**args)
        np.testing.assert_array_equal(a,b);self.assertEqual(len(set(a[:8])),8)
        self.assertFalse(np.array_equal(a,position_order(q,rid,pos,**dict(args,arm=3))))
    def test_fixed_ties_use_route_then_position(self):
        a=position_order(np.zeros(3),np.array([1,0,0]),np.array([0,1,0]),context=0,arm=0,step=0,customer=1)
        np.testing.assert_array_equal(a,[2,1,0])
    def test_singleton_is_an_exact_candidate(self):
        m=Meter();x=CollectionIndex(MockOracle(),[],np.zeros((3,3)),8,stats={},fallback=False,
            meter=m,context=0,arm=0,step=0,trace=[]).options(1)
        self.assertEqual(m.candidate_requests,1);self.assertEqual(len(x),1)
    def test_route_cache_hits_and_raw_audit_count_once(self):
        t=MockOracle();m=Meter();metered_task(t,m)
        t.route((1,2));t.route((1,2));t.model.route((1,2))
        self.assertEqual((m.requests,m.cache_misses,m.cache_hits,m.completed_raw_routes),(3,1,1,1))
    def test_global_rejection_precedes_oracle_call(self):
        t=MockOracle();m=Meter(route_limit=1);metered_task(t,m)
        t.route((1,));calls=t.calls
        with self.assertRaises(CollectionLimit):t.route((2,))
        self.assertEqual(t.calls,calls);self.assertEqual(m.requests,1)
    def test_candidate_cap_stops_without_padding(self):
        m=Meter(candidate_limit=2);m.candidate();m.candidate()
        with self.assertRaises(CollectionLimit):m.candidate()
        self.assertEqual(m.total_candidate_requests,2)
    def test_fake_clock_deadline_includes_audit(self):
        now=[0.];m=Meter(now=lambda:now[0]);m.begin_repair()
        score={k:1. for k in ('net_benefit_U','equivalent_loss_cost_U','quality_loss_value_U','distance_km','refrigeration_cost_U','used_vehicles','minimum_quality')}
        t=SimpleNamespace(evaluate=lambda r:score)
        def late(*a):now[0]=10.;return score
        with patch('gvns_replay_engineering.independent_components',side_effect=late):
            with self.assertRaises(CollectionLimit):audited(t,((1,),),m)
        self.assertEqual(m.categories['independent_backward_forward_request'],1)
    def test_dispatch_cannot_cross_global_limit(self):
        m=Meter(route_limit=3);m.request('cached',2)
        with self.assertRaises(CollectionLimit):m.request('audit',2)
        self.assertEqual(m.requests,2)
    def test_total_deadline_precedes_new_reconstruction(self):
        now=[0.];m=Meter(now=lambda:now[0],seconds=1);now[0]=1.
        with self.assertRaises(CollectionLimit):m.begin_repair()
    def row(self,index,routes,U,valid=True):
        return dict(candidate_index=index,arm=str(index),routes=routes,score={'net_benefit_U':U},valid=valid)
    def test_collision_is_not_a_near_or_effective_context(self):
        a=self.row(0,[(1,2),(3,4)],100);b=self.row(1,[(2,1),(4,3)],101)
        r=context_analysis([a,b],np.zeros((5,5)),n=5)
        self.assertEqual(r['excluded']['symmetric_energy_collision'],1)
        self.assertFalse(r['admitted_context']);self.assertFalse(r['near10_context'])
    def test_pool_best_includes_other_vehicle_counts(self):
        rows=[self.row(0,[(1,2),(3,4)],100),self.row(1,[(1,3),(2,4)],95),self.row(2,[(1,),(2,),(3,),(4,)],111)]
        r=context_analysis(rows,np.zeros((5,5)),n=5)
        self.assertEqual(r['learnable_pairs'],1);self.assertFalse(r['near10_context'])
        self.assertEqual(r['tie_rate'],1);self.assertEqual(r['strict_accuracy'],0);self.assertEqual(r['tie_half_accuracy'],.5)
    def test_duplicate_and_invalid_candidates_do_not_inflate_counts(self):
        rows=[self.row(0,[(1,2),(3,4)],100),self.row(1,[(3,4),(1,2)],100),self.row(2,[(1,3),(2,4)],99,False)]
        r=context_analysis(rows,np.zeros((5,5)),n=5)
        self.assertEqual(r['unique_candidates'],1);self.assertEqual(r['duplicate_rate'],.5);self.assertEqual(r['learnable_pairs'],0)
    def test_money_ties_do_not_count(self):
        rows=[self.row(0,[(1,2),(3,4)],100),self.row(1,[(1,3),(2,4)],100+1e-8)]
        r=context_analysis(rows,np.zeros((5,5)),n=5);self.assertEqual(r['learnable_pairs'],0)
    def test_gate_uses_contexts_and_every_case(self):
        rows=[]
        for case,count in zip(CASES,(6,7,6,7)):
            for _ in range(count):
                rows.append(dict(spec={'case':case},analysis=dict(admitted_context=True,near10_context=True,
                    strict_accuracy=.5,tie_half_accuracy=.75,tie_rate=.5,duplicate_rate=0,excluded={})))
        self.assertTrue(admission(rows,complete=True)['passed'])
        rows[6]['analysis']=dict(rows[6]['analysis'],admitted_context=False,near10_context=False)
        rows[7]['analysis']=dict(rows[7]['analysis'],admitted_context=False,near10_context=False)
        self.assertFalse(admission(rows,complete=True)['passed']);self.assertFalse(admission(rows,complete=False)['passed'])
    def test_scope_rejects_before_real_reader(self):
        with restricted_scope(self.scope),patch('profit_core.load_original') as reader:
            with self.assertRaises(ScopeViolation):require_case('c101',0,'train')
            reader.assert_not_called()


if __name__=='__main__':unittest.main()
