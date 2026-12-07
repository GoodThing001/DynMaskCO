"""v2 inclusive completion-time boundary tests, all abstract/mock data."""
import ast
from pathlib import Path
import unittest
from unittest.mock import patch
import gvns_framework as base
from gvns_framework_v2 import GVNS
import test_gvns_framework as reference

def value(x):return dict(net_benefit_U=x,independently_audited=True)

class CorrectedStateMachine(reference.StateMachine):
    def engine(self,*args,**kwargs):
        with patch.object(base,'GVNS',GVNS):return super().engine(*args,**kwargs)

class CompletionBoundary(unittest.TestCase):
    def make(self,mode='worse',finish=60.001):
        clock=[0.]
        def neighbors(routes,kind,counts):
            if kind=='two_opt_star':yield (('B',),)
        def oracle(routes):
            if routes==(('B',),):
                clock[0]=finish
                if mode=='infeasible':raise ValueError('abstract infeasible')
                return value(-1)
            return value(0)
        engine=GVNS(oracle,lambda r:value(0),now=lambda:clock[0],neighbors=neighbors)
        engine.initialize((('A',),));return engine,clock

    def test_last_worse_candidate_late_counts_real_evaluation_only(self):
        e,_=self.make()
        with self.assertRaises(base.Cutoff):e.vnd(e.current)
        self.assertFalse(e.local_optima);s=e.scans[-1]
        self.assertFalse(s['complete']);self.assertTrue(s['truncated']);self.assertIsNone(s['scan_completed_s'])
        self.assertEqual(s['evaluated'],1);self.assertEqual(s['feasible'],1);self.assertEqual(s['late_evaluations'],1)
        self.assertEqual(e.stats['candidate_requests'],2);self.assertEqual(e.best.routes,(('A',),))

    def test_last_infeasible_candidate_late_counts_real_evaluation(self):
        e,_=self.make('infeasible')
        with self.assertRaises(base.Cutoff):e.vnd(e.current)
        self.assertFalse(e.local_optima);self.assertTrue(e.scans[-1]['truncated'])
        self.assertEqual(e.scans[-1]['evaluated'],1);self.assertEqual(e.scans[-1]['feasible'],0)
        self.assertEqual(e.stats['infeasible_evaluations'],1)

    def test_last_candidate_exact_deadline_full_scan_and_proof_valid(self):
        e,_=self.make(finish=60.);e.vnd(e.current)
        self.assertTrue(all(s['complete'] for s in e.scans));self.assertEqual(e.scans[-1]['scan_completed_s'],60.)
        self.assertEqual(e.local_optima[-1]['elapsed_s'],60.)

    def test_empty_neighborhood_exhaustion_after_budget_not_complete(self):
        clock=[0.]
        def neighbors(routes,kind,counters):
            if kind=='two_opt_star':clock[0]=60.001
            return
            yield
        e=GVNS(lambda r:value(0),lambda r:value(0),now=lambda:clock[0],neighbors=neighbors);e.initialize((('A',),))
        with self.assertRaises(base.Cutoff):e.vnd(e.current)
        self.assertTrue(e.scans[-1]['truncated']);self.assertEqual(e.scans[-1]['evaluated'],0);self.assertFalse(e.local_optima)

    def test_completed_scan_and_local_declaration_have_separate_times(self):
        clock=[0.];armed=[False]
        def now():
            if armed[0]:clock[0]+=0.00001
            return clock[0]
        def neighbors(routes,kind,counts):
            if kind=='two_opt_star':clock[0]=59.99997;armed[0]=True
            return
            yield
        e=GVNS(lambda r:value(0),lambda r:value(0),now=now,neighbors=neighbors);e.initialize((('A',),))
        with self.assertRaises(base.Cutoff):e.vnd(e.current)
        self.assertTrue(e.scans[-1]['complete']);self.assertLessEqual(e.scans[-1]['scan_completed_s'],60)
        self.assertFalse(e.local_optima);self.assertTrue(e.scans[-1]['local_optimum_declaration_cutoff'])

    def test_real_worker_uses_corrected_engine(self):
        import run_gvns_qualification_v2 as worker
        tree=ast.parse(Path(worker.__file__).read_text(encoding='utf-8'))
        fn=next(n for n in tree.body if isinstance(n,ast.FunctionDef) and n.name=='solve')
        imports=[n for n in ast.walk(fn) if isinstance(n,ast.ImportFrom)]
        self.assertTrue(any(n.module=='gvns_framework_v2' and any(a.name=='GVNS' for a in n.names) for n in imports))
        self.assertFalse(any(n.module=='gvns_framework' and any(a.name=='GVNS' for a in n.names) for n in imports))

    def test_v2_worker_scope_deny_before_real_construction(self):
        import run_gvns_qualification_v2 as worker
        import experiment_scope as scope
        import profit_core
        allow=scope.Scope('abstract',frozenset({(0,'train','r101')}),frozenset({'initialize','search'}))
        with patch.object(scope,'current_scope',return_value=allow),patch.object(profit_core,'ProfitTask') as task:
            with self.assertRaises(scope.ScopeViolation):worker.solve(dict(case='c205',method='gvns',seed=1000))
            task.assert_not_called()

if __name__=='__main__':unittest.main()
