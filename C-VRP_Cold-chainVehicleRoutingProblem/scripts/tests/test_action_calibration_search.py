"""Data-free interface checks for the fixed calibration search integration."""
from functools import lru_cache
import json
from pathlib import Path
import sys
import tempfile
from types import SimpleNamespace
import unittest
from unittest.mock import patch

sys.path.insert(0, str(Path(__file__).resolve().parents[1] / 'static_profit'))
import numpy as np
import action_calibration_search as s


class Rows:
    def __getitem__(self, node):
        return {3: 1, 4: 2, 5: 3, 6: 1}


class Oracle:
    def __init__(self):
        self.calls = []
    def route(self, route):
        self.calls.append(tuple(route))
        return SimpleNamespace(feasible=True, net_benefit=float(len(route)**2))


class Task:
    def __init__(self, *args, **kwargs):
        self.ins = dict(nodes=Rows())
        self.model = Oracle()
        self.route = lru_cache(maxsize=30000)(self.model.route)
        self.role = 'train'
    def evaluate(self, routes, audit=False):
        return dict(net_benefit_U=sum(self.route(tuple(r)).net_benefit for r in routes),
                    independently_audited=audit, used_vehicles=len(routes))
    def initial(self):
        return (tuple(range(1, 101)),)
    def identity(self):
        return dict(case='mock-oracle')


class Provider:
    arm = 'B'
    def sync(self):
        pass
    def heatmap(self, *args):
        return np.zeros((101, 101), np.float32)


def policy():
    from experiment_scope import Scope
    return Scope('data-free-test', frozenset((0, 'train', c) for c in s.CASES),
                 frozenset(('search', 'initialize', 'infer', 'warmup')))


class Integration(unittest.TestCase):
    def test_matrix(self):
        cells = s.matrix()
        self.assertEqual(len(cells), 64)
        self.assertEqual(len({c['id'] for c in cells}), 64)
        self.assertEqual([c['arm'] for c in cells[:8]], ['B','C','N','A','C','N','A','B'])
        self.assertEqual(set(c['seed'] for c in cells), {1002, 1003})

    def test_baseline_index_exact_choices_calls(self):
        from profit_search import InsertionIndex
        routes = [(1, 2), (3,)]
        for fallback in (False, True):
            old, new = Task(), Task()
            heat = np.zeros((101,101), np.float32)
            stats1, stats2 = {}, {}
            original = InsertionIndex(old, routes, heat, 8, stats=stats1, fallback=fallback)
            wrapped = s.index_class(InsertionIndex, 'B', None, s.Meter())(
                new, routes, heat, 8, stats=stats2, fallback=fallback)
            self.assertEqual(original.options(4), wrapped.options(4))
            self.assertEqual(old.model.calls, new.model.calls)
            self.assertEqual(stats1, stats2)

    def test_baseline_full_loop_decisions(self):
        from experiment_scope import restricted_scope
        import timed_search
        import action_calibration_mechanism as worker
        with restricted_scope(policy()):
            original = timed_search.guided_search(Task(), Provider(), 'maskco_base',
                seconds=60, iterations=2, seed=1002, remove_count=10, topk=8)
            cell = dict(s.matrix()[0], regime='wall60', seconds=60, iterations=2)
            with tempfile.TemporaryDirectory(dir=Path(__file__).resolve().parents[2]) as folder:
                out = Path(folder)
                (out/'cells').mkdir(); (out/'candidates').mkdir()
                with patch('profit_core.ProfitTask', Task), patch.object(worker, 'Provider', lambda *a: Provider()):
                    new = worker.solve(cell, None, None, s.Quota(), out)
                self.assertEqual(original['routes'], new['routes'])
                self.assertEqual(original['final'], new['final'])
                self.assertEqual(original['operator_counts'], new['operator_counts'])
                self.assertEqual([r['removed'] for r in original['attempts']], [r['removed'] for r in new['attempts']])
                self.assertEqual([r['candidate_net_benefit_U'] for r in original['attempts']],
                                 [r['candidate_net_benefit_U'] for r in new['attempts']])
                self.assertEqual(new['completed_reconstructions_in_budget'], 2)
                rows = [json.loads(x) for x in (out/'candidates'/f"{cell['id']}.jsonl").read_text().splitlines()]
                self.assertEqual(sum(r['kind']=='candidate' for r in rows), 2)

    def test_feature_definition_matches_t2(self):
        from action_utility_calibration import feature_matrix
        # Opaque deterministic indexing doubles; no customer-instance or coordinate file.
        distance = np.ones((6, 6))
        heat = np.arange(36, dtype=np.float32).reshape((6,6)) / 10
        task = SimpleNamespace(ins=dict(nodes=Rows(), distance=distance),
            c=dict(routing=dict(speed_km_per_min=1), money=dict(distance_U_per_km=1)),
            model=SimpleNamespace(price=1, rate=1))
        routes = [(1,2), (3,)]
        edges = np.array([(0,0,0,1,2),(0,1,1,2,2),(0,2,2,0,2),(1,1,3,0,1)])
        actual = s.features(task, routes, 4, edges, heat, s.summaries(task,routes))
        expected = feature_matrix(Rows(), distance, routes, 4, edges[:,:4], heat,
                                  speed=1,price=1,rate=1,distance_cost=1)
        np.testing.assert_array_equal(actual, expected)

    def test_mapping_rejects_own_instance(self):
        models = [dict(target_case=c,arm=a,training_cases=list(set(s.CASES)-{c}),
                       coefficients=[0]*5,scales=[1]*5) for c in s.CASES for a in s.ARMS[1:]]
        p = dict(models=models, deployable_full_data_ranker=False)
        self.assertEqual(len(s.models_by_target(p)),12)
        models[0]['training_cases'].append(models[0]['target_case'])
        with self.assertRaises(ValueError): s.models_by_target(p)

    def test_range_rejected_before_reader(self):
        from experiment_scope import restricted_scope, ScopeViolation
        import profit_core
        with restricted_scope(policy()), patch.object(profit_core,'load_original') as reader:
            with self.assertRaises(ScopeViolation): profit_core.ProfitTask('c101',fold=0,role='train')
            with self.assertRaises(ScopeViolation): profit_core.ProfitTask('r101',fold=0,role='validation')
            reader.assert_not_called()

    def test_audit_or_output_late_not_accepted(self):
        for late in ('audit', 'output'):
            now = [0]
            def evaluate(*a, **kw):
                self.assertTrue(kw['audit'])
                if late=='audit': now[0]=61
                return dict(net_benefit_U=10)
            clock = SimpleNamespace(task=SimpleNamespace(evaluate=evaluate), seconds=60,
                initial_score=None,events=[],rejected_late=0,elapsed=lambda:now[0])
            def emit(row):
                if late=='output': now[0]=61
            self.assertFalse(s.audited_offer(clock, [(1,)], 0, emit))
            self.assertEqual(clock.events,[])
            self.assertEqual(clock.rejected_late,1)

    def test_audit_failure_not_accepted(self):
        clock=SimpleNamespace(task=SimpleNamespace(evaluate=lambda *a,**kw: (_ for _ in ()).throw(ValueError('infeasible'))),events=[])
        with self.assertRaises(ValueError): s.audited_offer(clock,[(1,)],1,lambda x:None)
        self.assertEqual(clock.events,[])

    def test_quota_actual_calls(self):
        q=s.Quota();q.forward();self.assertEqual(q.forwards,1)
        q.forwards=60000
        with self.assertRaises(RuntimeError):q.forward()
        q.cell_active=True;q.cell_requests=1200000
        with self.assertRaises(RuntimeError):q.route()
        self.assertEqual(q.total,0)
        q.cell_active=False;q.online=31200000
        with self.assertRaises(RuntimeError):q.route()
        q.post=True;q.route();self.assertEqual(q.total,1)

    def test_required_states_no_selective_deletion(self):
        rows=[dict(kind='candidate',case='r101',id='a',regime='fixed32',routes=[[1]],score=dict(net_benefit_U=1)),
              dict(kind='candidate',case='r101',id='b',regime='wall60',routes=[[2]],score=dict(net_benefit_U=2)),
              dict(kind='initial',case='r101',id='b',regime='wall60',routes=[[3]],score=dict(net_benefit_U=3))]
        states=s.required_states([], rows)
        self.assertEqual(len(states),2)
        self.assertEqual(states[0]['routes'],[[1]])
        many=(dict(rows[0],routes=[[i]]) for i in range(8001))
        with self.assertRaises(RuntimeError):s.required_states([],many)

    def test_no_fitting_in_worker(self):
        import inspect
        import action_calibration_mechanism
        source=inspect.getsource(action_calibration_mechanism)
        self.assertNotIn('fit_one(',source)
        self.assertNotIn('.step(',source)
        self.assertNotIn('save_checkpoint(',source)


if __name__ == '__main__':
    unittest.main()
