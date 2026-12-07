"""Abstract states, fake time/oracle only; no actual dataset/weights/forward."""
from collections import namedtuple
from pathlib import Path
import sys
import unittest
from unittest.mock import Mock,patch
sys.path.insert(0,str(Path(__file__).resolve().parents[1]/'static_profit'))
import wm_mechanism as w
import experiment_scope as g

def score(value):return dict(net_benefit_U=value,independently_audited=True)
def initialized(policy):
    obj=w.WorkingBest(policy);obj.consider([['initial']],lambda r:score(10),lambda:0.,60,0);return obj

class WorkingTransactions(unittest.TestCase):
    def test_worse_working_does_not_replace_best(self):
        obj=initialized('unconditional_feasible')
        result=obj.consider([['worse']],lambda r:score(9),lambda:1.,60,1)
        self.assertTrue(result['accepted']);self.assertEqual(obj.current,(('worse',),));self.assertEqual(obj.best,(('initial',),));self.assertEqual(len(obj.events),1)

    def test_best_only_rejects_worse_and_equal(self):
        obj=initialized('best_only')
        for value in (9,10):self.assertFalse(obj.consider([['other']],lambda r:score(value),lambda:1.,60,1)['accepted'])
        self.assertEqual(obj.current,obj.best)

    def test_later_improvement_replaces_both(self):
        obj=initialized('unconditional_feasible');obj.consider([['worse']],lambda r:score(9),lambda:1.,60,1)
        result=obj.consider([['win']],lambda r:score(12),lambda:2.,60,2)
        self.assertTrue(result['best_improved']);self.assertEqual(obj.current,obj.best);self.assertEqual(obj.best_score['net_benefit_U'],12)

    def test_caller_routes_and_scores_cannot_pollute_states(self):
        obj=w.WorkingBest('unconditional_feasible');routes=[['initial']];value=score(10);value['nested']=[1]
        obj.consider(routes,lambda r:value,lambda:0.,60,0)
        routes[0][0]='mutated';value['nested'][0]=999
        obj.current_score['nested'][0]=888
        self.assertEqual(obj.best,(('initial',),));self.assertEqual(obj.best_score['nested'],[1]);self.assertEqual(obj.events[0]['score']['nested'],[1])

    def test_infeasible_candidate_never_updates(self):
        obj=initialized('unconditional_feasible')
        def invalid(r):raise ValueError('mock hard constraint violation')
        self.assertEqual(obj.consider([['bad']],invalid,lambda:1.,60,1)['status'],'infeasible')
        self.assertEqual(obj.current,obj.best);self.assertEqual(len(obj.events),1)

    def test_unaudited_candidate_never_updates(self):
        for result in (None,dict(net_benefit_U=99),dict(net_benefit_U=99,independently_audited=False)):
            obj=initialized('unconditional_feasible')
            self.assertEqual(obj.consider([['bad']],lambda r:result,lambda:1.,60,1)['status'],'unaudited')
            self.assertEqual(obj.current,(('initial',),))

    def test_audit_failure_does_not_partially_commit(self):
        obj=initialized('unconditional_feasible')
        def unfinished(r):raise TimeoutError('mock unfinished audit')
        with self.assertRaises(TimeoutError):obj.consider([['bad']],unfinished,lambda:1.,60,1)
        self.assertEqual(obj.current,obj.best);self.assertEqual(len(obj.events),1)

    def test_post_audit_clock_not_pre_audit_clock_controls_acceptance(self):
        obj=initialized('unconditional_feasible');clock=[59.9]
        def audit(r):clock[0]=60.001;return score(99)
        result=obj.consider([['late']],audit,lambda:clock[0],60,1)
        self.assertEqual(result['status'],'late');self.assertEqual(obj.current,(('initial',),));self.assertEqual(len(obj.events),1)

    def test_exact_deadline_can_be_accepted(self):
        obj=initialized('unconditional_feasible')
        self.assertTrue(obj.consider([['valid']],lambda r:score(11),lambda:60.,60,1)['accepted'])

    def test_scope_violations_not_swallowed_as_infeasibility(self):
        obj=initialized('best_only')
        def denied(r):raise g.ScopeViolation('deny before read')
        with self.assertRaises(g.ScopeViolation):obj.consider([['bad']],denied,lambda:0,60,1)
        self.assertEqual(obj.current,obj.best)

    def test_nonfinite_candidate_does_not_commit(self):
        obj=initialized('unconditional_feasible');self.assertEqual(obj.consider([['bad']],lambda r:score(float('nan')),lambda:1,60,1)['status'],'nonfinite')
        self.assertEqual(obj.current,obj.best)

    def test_search_loop_reconstructs_from_current_not_best(self):
        import profit_core
        import timed_search
        cache=namedtuple('Cache','hits misses maxsize currsize')(0,0,30000,0)
        for policy,expected in [('unconditional_feasible',(('worse',),)),('best_only',(('initial',),))]:
            fake=Mock();fake.initial.return_value=(('initial',),);fake.identity.return_value={'case':'r101'}
            fake.route=Mock();fake.route.cache_info.return_value=cache
            values={'initial':10,'worse':9,'win':12}
            fake.evaluate.side_effect=lambda routes,**kw:score(values[routes[0][0]])
            seen=[]
            def reconstruct(task,routes,*args):
                seen.append(routes);return (('worse' if len(seen)==1 else 'win',),)
            provider=Mock();provider.calls=0;provider.seconds=0
            def heat(*args):provider.calls+=1;return {}
            provider.heatmaps.side_effect=heat
            scope=g.Scope('abstract-test',frozenset({(0,'train','r101')}),frozenset({'search'}))
            with patch.object(g,'current_scope',return_value=scope),patch.object(profit_core,'ProfitTask',return_value=fake),patch.object(timed_search,'single_cpu_guard',return_value=[0]),patch.object(w,'MatchedProvider',return_value=provider),patch.object(w,'reconstruct',side_effect=reconstruct):
                result=w.execute_cell(dict(case='r101',seed=1000,regime='fixed',policy=policy,ranking='trained'),None)
            self.assertEqual(seen[1],expected);self.assertEqual(result['iterations'],32);self.assertIsNone(result['failure']);self.assertEqual(result['final']['net_benefit_U'],12)

    def test_matched_repair_preserves_original_choices_and_counts_actual_calls(self):
        import numpy as np
        import profit_search as search
        class Demand:
            def __getitem__(self,index):
                if index!=3:raise AssertionError('No coordinates in abstract test')
                return 1
        task=Mock();task.ins={'nodes':{i:Demand() for i in (1,2,3)}}
        task.route.side_effect=lambda route:Mock(feasible=True,net_benefit=-len(route))
        task.evaluate.return_value={};maps={key:np.zeros((4,4)) for key in ('trained','shuffled','distance_top8')}
        scope=g.Scope('abstract-repair',frozenset({(0,'train','r101')}),frozenset({'search'}))
        original=search.InsertionIndex;stats={}
        with patch.object(g,'current_scope',return_value=scope):
            actual=w.reconstruct(task,((1,2),),(3,),maps,'trained',float('inf'),stats)
            expected=search.repair(task,((1,2),),(3,),heatmap=maps['trained'],topk=8,implementation='vectorized',fallback=False)
        self.assertEqual(actual,expected);self.assertIs(search.InsertionIndex,original)
        self.assertEqual(stats['exact_positions'],3);self.assertEqual(stats['singleton_checks'],1)  # Never pad to top8.

    def test_interrupted_options_do_not_count_an_unperformed_singleton(self):
        import numpy as np
        import profit_search as search
        class Demand:
            def __getitem__(self,index):return 1
        task=Mock();task.ins={'nodes':{i:Demand() for i in (1,2,3)}};task.route.side_effect=search.BudgetExpired()
        maps={key:np.zeros((4,4)) for key in ('trained','shuffled','distance_top8')};stats={};original=search.InsertionIndex
        with w.matched_index(maps,'trained'):
            index=search.InsertionIndex(task,((1,2),),maps['trained'],8,stats=stats,fallback=False)
            with self.assertRaises(search.BudgetExpired):index.options(3)
        self.assertIs(search.InsertionIndex,original);self.assertEqual(stats.get('singleton_checks',0),0)

if __name__=='__main__':unittest.main()
