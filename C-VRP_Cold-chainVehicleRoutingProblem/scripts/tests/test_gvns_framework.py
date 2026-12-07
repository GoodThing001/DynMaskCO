"""Abstract route labels/scalar state machines only; no customers/coordinates/physics."""
from collections import Counter
import random
import unittest
from unittest.mock import Mock,patch
import gvns_framework as g

def score(value,audited=True):return dict(net_benefit_U=value,independently_audited=audited)
def key(name):return ((name,),)

class MetadataMoves(unittest.TestCase):
    def test_coverage_empty_removal_unique_and_noops_all_neighborhoods(self):
        origin=(('A','B'),('C',))
        for kind in g.KINDS:
            counts={};values=list(g.neighborhood(origin,kind,counts))
            self.assertEqual(len(values),len(set(values)))
            for value in values:
                self.assertNotEqual(value,g.canonical(origin));self.assertTrue(all(value))
                self.assertEqual(Counter(x for r in value for x in r),Counter('ABC'))
                self.assertEqual(value,tuple(sorted(value)))
            self.assertEqual(counts['syntactic'],counts.get('unique',0)+counts.get('duplicates',0)+counts.get('noops',0))

    def test_relocate_same_cross_new_route_and_delete_singleton(self):
        values=set(g.neighborhood((('A','B'),('C',)),'relocate'))
        self.assertEqual(len(values),9)
        for expected in [(('B','A'),('C',)),(('A','B','C'),),(('A',),('B',),('C',))]:self.assertIn(g.canonical(expected),values)

    def test_swap_same_and_cross(self):
        values=set(g.neighborhood((('A','B'),('C',)),'swap'))
        self.assertEqual(len(values),3);self.assertIn((('B','A'),('C',)),values);self.assertIn(g.canonical((('C','B'),('A',))),values)

    def test_two_opt_all_segments_including_full_direction(self):
        values=set(g.neighborhood((('A','B','C'),),'two_opt'))
        self.assertEqual(values,{(('B','A','C'),),(('A','C','B'),),(('C','B','A'),)})

    def test_two_opt_star_directed_tails_empty_merge_boundary(self):
        values=set(g.neighborhood((('A','B'),('C','D')),'two_opt_star'))
        self.assertIn(g.canonical((('A','D'),('C','B'))),values)
        self.assertIn((('A','B','C','D'),),values);self.assertIn((('C','D','A','B'),),values)
        self.assertNotIn(g.canonical((('A','D'),('C','B')[::-1])),values)

    def test_canonical_does_not_reverse_and_owns_mutable_input(self):
        source=[['B','A'],[],['C']];value=g.canonical(source);source[0][0]='X'
        self.assertEqual(value,(('B','A'),('C',)));self.assertNotEqual(value,(('A','B'),('C',)))

    def test_random_draw_belongs_to_declared_syntactic_support(self):
        origin=(('A','B'),('C','D'));rng=random.Random(1000)
        for kind in g.KINDS:
            support={g.canonical(v) for v in g.syntactic_moves(origin,kind)}
            for _ in range(200):self.assertIn(g.random_syntax(origin,kind,rng),support)

class StateMachine(unittest.TestCase):
    def engine(self,values=None,neighbors=None,draw=None,clock=None):
        values=values or {'A':0,'B':2,'C':5,'D':7}
        kwargs={}
        if neighbors:kwargs['neighbors']=neighbors
        if draw:kwargs['draw']=draw
        obj=g.GVNS(lambda r:score(values[r[0][0]],False),lambda r:score(values[r[0][0]]),now=clock or (lambda:0.),**kwargs)
        obj.initialize(key('A'));return obj

    def test_best_improvement_and_restart_after_acceptance(self):
        calls=[]
        def neighbors(routes,kind,counters):
            name=routes[0][0];calls.append((name,kind))
            if name=='A' and kind=='swap':yield key('B');yield key('C')
            if name=='C' and kind=='relocate':yield key('D')
        obj=self.engine(neighbors=neighbors);answer=obj.vnd(obj.current)
        self.assertEqual(answer.value,7);self.assertEqual(obj.best.value,7)
        self.assertEqual(calls[:4],[('A','relocate'),('A','swap'),('C','relocate'),('D','relocate')])
        self.assertEqual(obj.stats['vnd_accepts'],2);self.assertEqual(obj.local_optima[0]['complete_neighborhoods'],list(g.KINDS))
        self.assertTrue(all(s['complete'] for s in obj.scans))

    def test_equal_best_tie_is_lexical(self):
        def neighbors(routes,kind,counters):
            if routes==key('A') and kind=='relocate':yield key('C');yield key('B')
        obj=self.engine({'A':0,'B':5,'C':5},neighbors);answer=obj.vnd(obj.current)
        self.assertEqual(answer.routes,key('B'))

    def test_cutoff_scan_never_claims_local_optimum_and_preserves_best(self):
        clock=[0.]
        def neighbors(routes,kind,counters):
            yield key('B');clock[0]=60.001;yield key('C')
        obj=self.engine(neighbors=neighbors,clock=lambda:clock[0])
        with self.assertRaises(g.Cutoff):obj.vnd(obj.current)
        self.assertEqual(obj.best.routes,key('B'));self.assertEqual(obj.descent.routes,key('A'))
        self.assertTrue(obj.scans[-1]['truncated']);self.assertFalse(obj.local_optima)

    def test_late_audit_cannot_update_any_state(self):
        clock=[0.];obj=self.engine(clock=lambda:clock[0]);before=obj.best
        def late(r):clock[0]=60.001;return score(5)
        obj.audit=late
        with self.assertRaises(g.Cutoff):obj.validated(g.State(key('C'),5),'mock_late')
        self.assertEqual(obj.best,before);self.assertEqual(obj.current,before);self.assertEqual(len(obj.history),1)

    def test_audit_finishing_exactly_on_deadline_is_valid(self):
        clock=[0.];obj=self.engine(clock=lambda:clock[0])
        def exact(r):clock[0]=60.;return score(5)
        obj.audit=exact;obj.validated(g.State(key('C'),5),'exact')
        self.assertEqual(obj.best.routes,key('C'));self.assertEqual(obj.history[-1]['elapsed_s'],60.)

    def test_incomplete_audit_cannot_commit(self):
        obj=self.engine();obj.audit=lambda r:score(5,False)
        with self.assertRaisesRegex(RuntimeError,'incomplete'):obj.validated(g.State(key('C'),5),'incomplete')
        self.assertEqual(obj.best.routes,key('A'))

    def test_shake_allows_worse_separate_from_current_and_best(self):
        obj=self.engine({'A':10,'B':2},draw=lambda *a:key('B'));proposal=obj.shake(obj.current,1)
        self.assertEqual(proposal.value,2);self.assertEqual(obj.current.value,10);self.assertEqual(obj.best.value,10)
        self.assertIsNot(obj.shaken,obj.current)

    def test_64_failed_shake_attempts_recorded(self):
        obj=self.engine(draw=lambda *a:None);self.assertIsNone(obj.shake(obj.current,1))
        self.assertEqual(obj.stats['shake_attempts'],64);self.assertEqual(obj.stats['shake_failures'],1)
        self.assertEqual(obj.best.routes,key('A'))

    def test_infeasible_oracle_never_updates(self):
        obj=self.engine(draw=lambda *a:key('B'));obj.oracle=Mock(side_effect=ValueError('infeasible'))
        self.assertIsNone(obj.shake(obj.current,1));self.assertEqual(obj.stats['infeasible_evaluations'],64)
        self.assertEqual(obj.current.routes,key('A'))

    def test_rvns_limit_k_expansion_and_outer_k_restart(self):
        obj=self.engine();calls=[]
        def shake(source,k):
            calls.append(k)
            if len(calls)<=16:return source
            if len(calls)==17:return g.State(key('B'),2)
            if len(calls)==18:raise g.Cutoff()
        with patch.object(obj,'shake',side_effect=shake),patch.object(obj,'vnd',side_effect=lambda s:s):obj.run(lambda:key('A'))
        self.assertEqual(calls[:16],[1,2,3,4]*4);self.assertEqual(calls[16:],[1,1])
        self.assertEqual(obj.stats['rvns_proposals'],16);self.assertEqual(obj.stats['outer_accepts'],1)

    def test_scope_denial_precedes_case_read(self):
        import experiment_scope as scope
        import profit_core
        allowed=scope.Scope('abstract',frozenset({(0,'train','r101')}),frozenset({'search'}))
        with patch.object(scope,'current_scope',return_value=allowed),patch.object(profit_core,'load_original') as reader:
            with self.assertRaises(scope.ScopeViolation):profit_core.ProfitTask('r102',fold=0,role='train')
            reader.assert_not_called()

    def test_qualification_entry_rejects_role_before_task_construction(self):
        import experiment_scope as scope
        import profit_core
        import run_gvns_qualification as runner
        allowed=scope.Scope('abstract',frozenset({(0,'train','r101')}),frozenset({'initialize','search'}))
        with patch.object(scope,'current_scope',return_value=allowed),patch.object(profit_core,'ProfitTask') as constructor:
            with self.assertRaises(scope.ScopeViolation):runner.solve(dict(case='r102',seed=1000,method='gvns'))
            constructor.assert_not_called()

if __name__=='__main__':unittest.main()
