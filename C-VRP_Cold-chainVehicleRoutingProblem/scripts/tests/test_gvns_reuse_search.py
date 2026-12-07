"""Integration tests on abstract tokens and mock oracles only."""
import gc
import weakref
from unittest.mock import patch
import unittest

from gvns_framework import State,Cutoff,neighborhood
from gvns_framework_v2 import GVNS as OldGVNS
from gvns_reuse_search import GVNS,ScanReuse
from test_gvns_replay_reuse import MockTask


class Integration(unittest.TestCase):
    def setUp(self):
        self.task=MockTask();self.source=((1,2),(3,4));self.clock=[0.]
        self.e=GVNS(self.task,now=lambda:self.clock[0]);self.e.initialize(self.source)
    def test_complete_fixed_order_decisions_match_reference(self):
        oldtask=MockTask();old=OldGVNS(oldtask.evaluate,lambda r:oldtask.evaluate(r,audit=True),now=lambda:0.)
        old.initialize(self.source)
        self.assertEqual(old.vnd(old.current),self.e.vnd(self.e.current))
        self.assertEqual(old.scans,self.e.scans);self.assertEqual(old.history,self.e.history)
        self.assertEqual(old.local_optima,self.e.local_optima)
    def test_n1_order_and_dedup_match(self):
        counts={};it=self.e.neighbors(self.source,'relocate',counts);values=list(it);other={}
        self.assertEqual(values,list(neighborhood(self.source,'relocate',other)));self.assertEqual(counts,other)
        self.assertIsNone(self.e._context)
    def test_one_proof_at_a_time(self):
        for r in self.e.neighbors(self.source,'relocate',{}):
            self.assertEqual(len(self.e._context._issued),1)
            try:self.e.evaluate(r)
            except ValueError:pass
        self.assertEqual(self.e.reuse['max_outstanding_proofs'],1)
    def test_multiple_source_switches_release_all_scores(self):
        for source in (self.source,((1,),(2,3,4)),((1,2,3),(4,)),self.source):
            it=self.e.neighbors(source,'relocate',{});next(it);context=self.e._context
            self.assertEqual(context.source,source);it.close()
            self.assertTrue(context.closed);self.assertFalse(context._issued);self.assertFalse(context._unchanged)
            self.assertIsNone(context._changed);self.assertIsNone(context._model);self.assertIsNone(context._task)
        self.assertEqual(self.e.reuse['sources_prepared'],self.e.reuse['sources_released'])
    def test_old_proof_cannot_use_closed_source(self):
        it=self.e.neighbors(self.source,'relocate',{});next(it);ctx=self.e._context;proof=self.e._pending;it.close()
        with self.assertRaises(ValueError):ctx.evaluate(proof)
    def test_old_routes_fall_back_after_switch(self):
        it=self.e.neighbors(self.source,'relocate',{});r=next(it);it.close()
        with self.assertRaises(ValueError):self.e._oracle(r)
        self.assertEqual(self.e.reuse['reuse_candidates'],0)
        self.assertGreater(self.e.reuse['full_candidates'],0)
    def test_cross_task_proof_uses_receiving_full_oracle(self):
        left=ScanReuse(self.task,self.source);righttask=MockTask();right=ScanReuse(righttask,self.source)
        proof=next(p for p in left.neighbors() if p.routes==((1,2),(4,3)))
        before=len(righttask.calls);right.evaluate(proof)
        self.assertEqual(len(righttask.calls),before+1);self.assertEqual(right.fallbacks,1)
        left.close();right.close()
    def test_model_copy_and_cache_not_shared(self):
        a=ScanReuse(self.task,self.source);b=ScanReuse(MockTask(),self.source)
        self.assertIsNot(a._model,b._model);self.assertIsNot(a._model,self.task.model)
        p=next(p for p in a.neighbors() if p.routes==((1,2),(4,3)));a.evaluate(p)
        self.assertGreater(a._changed.cache_info().misses,0);self.assertEqual(b._changed.cache_info().misses,0)
        a.close();b.close()
    def test_closed_context_is_collectable(self):
        it=self.e.neighbors(self.source,'relocate',{});next(it);ref=weakref.ref(self.e._context);it.close();gc.collect()
        self.assertIsNone(ref())
    def test_non_n1_never_creates_context(self):
        for kind in ('swap','two_opt','two_opt_star'):
            got=list(self.e.neighbors(self.source,kind,{}));self.assertEqual(got,list(neighborhood(self.source,kind)))
        self.assertEqual(self.e.reuse['sources_prepared'],0)
    def test_shake_uses_full_oracle(self):
        self.e.shake(self.e.current,1);self.assertEqual(self.e.reuse['reuse_candidates'],0)
        self.assertIsNone(self.e._context)
    def test_source_audit_pays_deadline_before_copy(self):
        original=self.task.evaluate
        def slow(r,*,audit=False):
            answer=original(r,audit=audit)
            if audit:self.clock[0]=60.001
            return answer
        self.task.evaluate=slow
        with self.assertRaises(Cutoff):self.e.vnd(self.e.current)
        self.assertFalse(self.e.scans[0]['complete']);self.assertIsNone(self.e._context)
        self.assertEqual(self.e.best,State(self.source,10.))
    def test_model_copy_pays_deadline(self):
        def slow(memo):self.clock[0]=60.001;return MockTask().model
        with patch.object(self.task.model,'__deepcopy__',slow,create=True):
            with self.assertRaises(Cutoff):self.e.vnd(self.e.current)
        self.assertIsNone(self.e._context);self.assertFalse(self.e.local_optima)
    def test_generation_pays_deadline(self):
        import gvns_replay_reuse
        original=gvns_replay_reuse.syntactic_moves
        def slow(r,k):
            self.clock[0]=60.001;yield from original(r,k)
        with patch.object(gvns_replay_reuse,'syntactic_moves',slow):
            with self.assertRaises(Cutoff):self.e.vnd(self.e.current)
        self.assertIsNone(self.e._context);self.assertFalse(self.e.scans[0]['complete'])
    def test_late_last_candidate_keeps_audited_best(self):
        def factory(task,routes,**kw):
            c=ScanReuse(task,routes,**kw);original=c.evaluate
            def late(p):
                try:return original(p)
                finally:self.clock[0]=60.001
            c.evaluate=late;return c
        self.e.context_factory=factory
        with self.assertRaises(Cutoff):self.e.vnd(self.e.current)
        self.assertEqual(self.e.best,State(self.source,10.));self.assertFalse(self.e.scans[0]['complete'])
        self.assertIsNone(self.e._context);self.assertEqual(self.e.reuse['sources_prepared'],self.e.reuse['sources_released'])
    def test_exact_deadline_matches_reference(self):
        self.clock[0]=60.;answer=self.e.vnd(self.e.current)
        self.assertEqual(answer,self.e.current);self.assertEqual(self.e.local_optima[-1]['elapsed_s'],60.)
        self.assertIsNone(self.e._context)
    def test_current_and_best_are_independent_of_cached_scores(self):
        current=self.e.current;best=self.e.best
        it=self.e.neighbors(self.source,'relocate',{});r=next(it)
        try:self.e.evaluate(r)
        finally:it.close()
        self.assertEqual(self.e.current,current);self.assertEqual(self.e.best,best)
    def test_improvement_restart_and_ties_match_reference(self):
        from test_gvns_replay_reuse import MockModel
        class Model(MockModel):
            def route(self,r):
                score=super().route(r);score.net_benefit-=10.;return score
        def task():
            t=MockTask();t.model=Model()
            def evaluate(routes,*,audit=False):
                score=MockTask.evaluate(t,routes,audit=audit)
                score['net_benefit_U']=sum(t.model.route(r).net_benefit for r in routes)
                score['equivalent_loss_cost_U']=-score['net_benefit_U'];return score
            t.evaluate=evaluate;return t
        a=task();b=task();old=OldGVNS(a.evaluate,lambda r:a.evaluate(r,audit=True),now=lambda:0.)
        new=GVNS(b,now=lambda:0.)
        old.initialize(self.source);new.initialize(self.source)
        self.assertEqual(old.vnd(old.current),new.vnd(new.current))
        self.assertGreater(new.stats['vnd_accepts'],0);self.assertGreater(new.reuse['sources_prepared'],1)
        self.assertEqual(old.scans,new.scans);self.assertEqual(old.history,new.history)
        self.assertEqual(new.reuse['sources_prepared'],new.reuse['sources_released'])

if __name__=='__main__':unittest.main()
