"""Abstract token/oracle tests only; no coordinates or physical instances."""
import copy
from dataclasses import FrozenInstanceError,replace
from types import SimpleNamespace as NS
import unittest
from unittest.mock import patch
from gvns_framework import neighborhood,Cutoff
from gvns_replay_reuse import SourceReuse,_Issued


class MockModel:
    price=0
    def route(self,r):
        # Abstract deterministic oracle outputs, not a business model/instance.
        return NS(feasible=r!=(2,1),net_benefit=float(sum(r)),quality_loss_value=0.,
                  distance=float(len(r)),refrigeration_cost=0.,min_quality=1.)


class MockTask:
    def __init__(self):self.model=MockModel();self.ins={'nodes':()};self.calls=[]
    def evaluate(self,routes,*,audit=False):
        self.calls.append((routes,audit))
        if sorted(x for r in routes for x in r)!=[1,2,3,4]:raise ValueError('mock coverage')
        scores=[self.model.route(r) for r in routes]
        if not all(s.feasible for s in scores):raise ValueError('mock infeasible')
        return dict(net_benefit_U=10.,equivalent_loss_cost_U=-10.,quality_loss_value_U=0.,
            distance_km=4.,refrigeration_cost_U=0.,used_vehicles=len(routes),minimum_quality=1.,independently_audited=audit)


class ReplayReuse(unittest.TestCase):
    def setUp(self):
        self.task=MockTask();self.source=((1,2),(3,4));self.o=SourceReuse(self.task,self.source)
        self.proofs=list(self.o.neighbors())
        self.p=next(p for p in self.proofs if p.routes==((1,2),(4,3)))
    def test_source_full_audit_before_proofs(self):self.assertEqual(self.task.calls[0],(self.source,True))
    def test_order_and_counters(self):
        c={};actual=[p.routes for p in self.o.neighbors(c)];d={}
        self.assertEqual(actual,list(neighborhood(self.source,'relocate',d)));self.assertEqual(c,d)
    def test_every_issued_proof_preserves_coverage(self):
        for p in self.proofs:self.assertEqual(sorted(x for r in p.routes for x in r),[1,2,3,4])
    def test_immutability(self):
        with self.assertRaises(FrozenInstanceError):self.p.routes=()
        with self.assertRaises(AttributeError):self.o.source=()
    def test_raw_input_falls_back(self):self.o.evaluate(self.p.routes);self.assertEqual(self.o.fallbacks,1)
    def test_reconstructed_proof_falls_back(self):self.o.evaluate(replace(self.p));self.assertEqual(self.o.fallbacks,1)
    def test_foreign_proof_falls_back(self):
        q=SourceReuse(MockTask(),self.source);p=next(p for p in q.neighbors() if p.routes==self.p.routes)
        self.o.evaluate(p);self.assertEqual(self.o.fallbacks,1)
    def test_forged_invalid_coverage_not_blessed(self):
        with self.assertRaises(ValueError):self.o.evaluate(_Issued(((1,),)))
        self.assertEqual(self.o.fallbacks,1)
    def test_infeasible_changed_route_rejected(self):
        p=next(p for p in self.proofs if (2,1) in p.routes)
        with self.assertRaises(ValueError):self.o.evaluate(p)
    def test_unchanged_routes_reused(self):
        self.o.evaluate(self.p);self.assertGreater(self.o.reused_routes,0)
        self.assertLess(self.o.route_requests,len(self.p.routes))
    def test_cache_misses_cold_hot(self):
        self.o.evaluate(self.p);n=self.o._changed.cache_info().misses;self.o.evaluate(self.p)
        self.assertGreater(n,0);self.assertEqual(self.o._changed.cache_info().misses,n)
    def test_cache_independence(self):
        other=SourceReuse(MockTask(),self.source);self.o.evaluate(self.p)
        self.assertEqual(other._changed.cache_info().misses,0)
    def test_score_snapshot_has_no_mutable_alias(self):
        s=next(iter(self.o._unchanged.values()))
        with self.assertRaises(FrozenInstanceError):s.net_benefit=999
        a=self.o.evaluate(self.p);a['net_benefit_U']=999
        self.assertEqual(self.o.evaluate(self.p)['net_benefit_U'],10.)
    def test_no_work_or_best_solution_updated(self):
        before=self.o.source;self.o.evaluate(self.p);self.assertEqual(before,self.o.source)
        self.assertFalse(hasattr(self.o,'best'));self.assertFalse(hasattr(self.o,'current'))
    def test_exact_deadline_audit_allowed(self):
        score,finished=self.o.timed_audit(self.p,deadline=60.,now=lambda:60.)
        self.assertTrue(score['independently_audited']);self.assertEqual(finished,60.)
    def test_late_evaluation_never_audited(self):
        now=iter((0.,60.001));n=len(self.task.calls)
        with self.assertRaises(Cutoff):self.o.timed_audit(self.p,deadline=60.,now=lambda:next(now))
        self.assertEqual(len(self.task.calls),n)
    def test_late_audit_rejected(self):
        now=iter((0.,1.,60.001))
        with self.assertRaises(Cutoff):self.o.timed_audit(self.p,deadline=60.,now=lambda:next(now))
    def test_incomplete_audit_rejected(self):
        original=self.task.evaluate
        def noflag(r,*,audit=False):return original(r,audit=False)
        with patch.object(self.task,'evaluate',noflag):
            with self.assertRaises(RuntimeError):self.o.timed_audit(self.p,deadline=60.,now=lambda:0.)
    def test_late_infeasible_evaluation_counts_as_cutoff(self):
        p=next(p for p in self.proofs if (2,1) in p.routes);now=iter((0.,60.001))
        with self.assertRaises(Cutoff):self.o.timed_audit(p,deadline=60.,now=lambda:next(now))
    def test_scope_denies_before_real_reads(self):
        import profit_core
        from experiment_scope import Scope,restricted_scope,ScopeViolation
        s=Scope('replay-mock',frozenset({(0,'train','r101')}),frozenset())
        with restricted_scope(s),patch.object(profit_core,'load_original') as data,patch.object(profit_core,'load_config') as config:
            for case,fold,role in [('r201',0,'train'),('r101',0,'validation'),('r101',1,'train')]:
                with self.assertRaises(ScopeViolation):profit_core.ProfitTask(case,fold=fold,role=role)
            data.assert_not_called();config.assert_not_called()

if __name__=='__main__':unittest.main()
