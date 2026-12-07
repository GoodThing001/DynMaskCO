"""Explicit synthetic state/oracle tests; no instances, weights or device calls."""
from functools import lru_cache
import copy
import json
from pathlib import Path
import sys
from types import SimpleNamespace
import unittest
from unittest.mock import Mock, patch

sys.path.insert(0, str(Path(__file__).resolve().parents[1] / 'static_profit'))
import economic_shortlist_phaseB as b


class FakeTime:
    def __init__(self):
        self.value = 0.

    def __call__(self):
        return self.value


def score(value, feasible=True):
    return SimpleNamespace(net_benefit=value, feasible=feasible)


class FakeTask:
    """Abstract route-state oracle, without a customer instance or physics."""
    def __init__(self, clock):
        self.clock = clock
        self.route = lru_cache(None)(lambda nodes: score(len(nodes)))

    def initial(self):
        return [list(range(1, 13))]

    def evaluate(self, routes, audit=False):
        return dict(net_benefit_U=100., independently_audited=audit)


class FakeProvider:
    def __init__(self, clock, advance=.1):
        self.clock, self.advance = clock, advance
        self.sources = []

    def sync(self):
        pass

    def forward(self, task, routes, removed, arm, meter):
        self.clock.value += self.advance
        meter.counts['forward_attempts'] += 1
        meter.counts['forward_completions'] += 1
        self.sources.append(b.frozen_routes(routes))
        return None


def singleton_index(task, routes, arm, heat, check, meter):
    class Index:
        def options(self, customer):
            return [(1., len(routes), 0, (customer,))]
    return Index()


class PhaseBTests(unittest.TestCase):
    def index(self, routes, priorities, oracle, fits=lambda c, r: True, check=lambda: None):
        meter = b.Meter(lambda: 0.)
        return b.PositionIndex(routes, fits, priorities, oracle, check, meter), meter

    def test_equal_priority_route_and_position_order(self):
        entries = [(2, 1, 0, 0), (0, 2, 0, 0), (0, 0, 0, 0), (1, 0, 0, 0)]
        self.assertEqual(b.rank(entries, [1.] * 4), [2, 1, 3, 0])

    def test_exactly_top8_and_singleton_no_fallback(self):
        routes = (tuple(range(1, 11)),)
        visited = []

        def oracle(route):
            visited.append(route)
            return score(2., feasible=len(route) == 1)

        index, meter = self.index(routes, lambda c, e: [0.] * len(e), oracle)
        self.assertEqual(index.options(20), [(2., 1, 0, (20,))])
        self.assertEqual(meter.counts['top8_position_requests'], 8)
        self.assertEqual(meter.counts['singleton_requests'], 1)
        self.assertEqual(len(visited), 9)

    def test_capacity_filter_before_ranking(self):
        observed = []

        def priorities(customer, entries):
            observed.extend(entries)
            return [0.] * len(entries)

        index, _ = self.index(((1, 2), (3,)), priorities, lambda r: score(1.), fits=lambda c, rid: rid == 1)
        index.options(4)
        self.assertEqual(observed, [(1, 0, 0, 3), (1, 1, 3, 0)])

    def test_singleton_only_when_no_existing_position(self):
        index, meter = self.index(((1,),), lambda c, e: [], lambda r: score(3.), fits=lambda c, rid: False)
        self.assertEqual(index.options(2), [(3., 1, 0, (2,))])
        self.assertEqual(meter.counts['top8_position_requests'], 0)

    def test_exact_delta_and_tie_choose_existing_first(self):
        def oracle(route):
            return score(2. if len(route) == 1 else 4.)
        index, _ = self.index(((1,),), lambda c, e: [0.] * len(e), oracle)
        self.assertEqual(index.options(2)[0], (2., 0, 0, (2, 1)))

    def test_regret2_and_customer_tie_match_legacy_contract(self):
        chosen = []

        def factory(routes):
            class Index:
                def options(self, c):
                    return [(5., len(routes), 0, (c,)), (4., 0, 0, (c, 9))]
            chosen.append(routes)
            return Index()

        meter = b.Meter(lambda: 0.)
        result = b.reconstruct(((9,),), (2, 1), factory, lambda: None, meter)
        self.assertEqual(result, ((9,), (1,), (2,)))
        self.assertEqual(chosen, [((9,),), ((9,), (1,))])
        self.assertEqual(meter.counts['repair_indices'], 2)

    def test_index_source_rebuilt_after_insertion_no_alias(self):
        original = [[9]]
        states = []

        def factory(routes):
            states.append(routes)
            class Index:
                def options(self, c):
                    return [(10. if c == 2 else 1., 0, 0, (c,) + routes[0])]
            return Index()

        result = b.reconstruct(original, (1, 2), factory, lambda: None, b.Meter(lambda: 0.))
        self.assertEqual(states, [((9,),), ((2, 9),)])
        self.assertEqual(result, ((1, 2, 9),))
        self.assertEqual(original, [[9]])

    def test_E_delegates_only_to_fixed_phaseA_formula(self):
        task = SimpleNamespace(ins={'nodes': {i: {3: 0} for i in (1, 2, 3)}, 'distance': object()},
                               c={'routing': {'speed_km_per_min': object()}, 'money': {'distance_U_per_km': object()}},
                               model=SimpleNamespace(price=object(), rate=object(), cold=object()),
                               route=lru_cache(None)(lambda route: score(1.)))
        task.model.route = lambda route: score(1.)
        meter = b.Meter(lambda: 0.)
        meter.instrument(task)
        with patch.object(b, 'propagate_fixed_departure', return_value=1.) as propagate:
            index = b.make_index(task, ((1,),), 'E', None, lambda: None, meter)
            index.options(2)
            second = b.make_index(task, ((2, 1),), 'E', None, lambda: None, meter)
            second.options(3)
        self.assertEqual(propagate.call_args_list[0].args[:3], ((1,), 2, 0))
        self.assertEqual(propagate.call_args_list[-1].args[:3], ((2, 1), 3, 2))
        self.assertEqual(meter.counts['route_requests_E_baseline_summary'], 2)

    def test_D_and_H_do_not_compute_E_summaries(self):
        task = SimpleNamespace(ins={'nodes': {1: {3: 0}}, 'distance': object()}, route=Mock())
        for arm in ('H', 'D'):
            b.make_index(task, ((1,),), arm, None, lambda: None, b.Meter(lambda: 0.))
        task.route.assert_not_called()

    def test_nonfinite_priority_rejected(self):
        with self.assertRaises(ValueError):
            b.rank([(0, 0, 0, 1)], [float('nan')])

    def test_late_last_infeasible_candidate_stops_before_singleton(self):
        clock = FakeTime()

        def check():
            if clock() >= 1:
                raise b.Deadline()

        def oracle(route):
            clock.value = 2
            return score(0, False)

        index, meter = self.index(((1,),), lambda c, e: [0., 0.], oracle, check=check)
        with self.assertRaises(b.Deadline):
            index.options(2)
        self.assertEqual(meter.counts['top8_position_requests'], 1)
        self.assertEqual(meter.counts['singleton_requests'], 0)

    def test_score_and_audit_counts_include_cache_hits(self):
        task = SimpleNamespace(route=lru_cache(None)(lambda r: score(3.)))
        meter = b.Meter(lambda: 0.)
        meter.instrument(task)
        with meter.route_role('singleton'):
            task.route((1,))
            task.route((1,))
        self.assertEqual(meter.counts['route_requests'], 2)
        self.assertEqual(meter.counts['route_cache_hits'], 1)
        self.assertEqual(meter.counts['route_cache_misses'], 1)
        self.assertEqual(meter.counts['route_requests_singleton'], 2)

    def test_direct_initializer_requests_are_counted_without_double_counting_cache_miss(self):
        underlying = Mock(return_value=score(3.))
        task = SimpleNamespace(model=SimpleNamespace(route=underlying), route=lru_cache(None)(underlying))
        meter = b.Meter(lambda: 0.)
        meter.instrument(task)
        task.model.route((1,), True, departure=None)
        task.route((1,))
        task.route((1,))
        self.assertEqual(meter.counts['direct_model_route_requests'], 1)
        self.assertEqual(meter.counts['route_requests'], 2)
        self.assertEqual(meter.counts['total_route_requests'], 3)
        self.assertEqual(meter.counts['route_cache_hits'], 1)
        self.assertEqual(underlying.call_count, 2)
        self.assertEqual(underlying.call_args_list[0].args, ((1,), True))
        self.assertEqual(underlying.call_args_list[0].kwargs, {'departure': None})

    def test_tasks_have_independent_caches(self):
        one, two = FakeTask(FakeTime()), FakeTask(FakeTime())
        m1, m2 = b.Meter(lambda: 0.), b.Meter(lambda: 0.)
        m1.instrument(one)
        m2.instrument(two)
        one.route((1,))
        one.route((1,))
        two.route((1,))
        self.assertEqual(m1.counts['route_cache_hits'], 1)
        self.assertEqual(m2.counts['route_cache_hits'], 0)

    def test_ten_customer_quotas_are_actual_requests_not_route_totals(self):
        meter = b.Meter(lambda: 0.)
        oracle = lambda route: score(1.)

        def index(routes):
            return b.PositionIndex(routes, lambda c, rid: True,
                                   lambda c, edges: [0.] * len(edges), oracle, lambda: None, meter)

        b.reconstruct((tuple(range(20, 30)),), tuple(range(1, 11)), index, lambda: None, meter)
        self.assertEqual(meter.counts['top8_position_requests'], 440)
        self.assertEqual(meter.counts['singleton_requests'], 55)
        self.assertEqual(meter.counts['repair_indices'], 10)

    def test_no_extra_independent_audit_for_nonimprovement(self):
        clock = FakeTime()
        state = b.Incumbents(60, 'wall60', clock, 0.)
        audit = Mock(return_value={'net_benefit_U': 5., 'independently_audited': True})
        self.assertTrue(state.offer(((1,),), {'net_benefit_U': 5.}, audit, 0))
        self.assertFalse(state.offer(((2,),), {'net_benefit_U': 5. + b.EPS/2}, audit, 1))
        self.assertEqual(audit.call_count, 1)

    def test_late_audit_cannot_replace_best(self):
        clock = FakeTime()
        state = b.Incumbents(60, 'wall60', clock, 0.)
        state.offer(((1,),), {'net_benefit_U': 5.}, lambda _: {'net_benefit_U': 5., 'independently_audited': True}, 0)

        def audit(_):
            clock.value = 60.001
            return {'net_benefit_U': 6., 'independently_audited': True}

        self.assertFalse(state.offer(((2,),), {'net_benefit_U': 6.}, audit, 1))
        self.assertEqual(state.events[-1]['routes'], ((1,),))
        self.assertEqual(state.rejected_late, 1)

    def test_exact_60_audit_is_valid_then_no_late_candidate(self):
        clock = FakeTime()
        state = b.Incumbents(60, 'wall60', clock, 0.)

        def audit(_):
            clock.value = 60
            return {'net_benefit_U': 6., 'independently_audited': True}

        self.assertTrue(state.offer(((2,),), {'net_benefit_U': 6.}, audit, 1))
        self.assertEqual(state.endpoints()['60']['status'], 'VALID')
        clock.value = 60.1
        forbidden = Mock()
        self.assertFalse(state.offer(((3,),), {'net_benefit_U': 7.}, forbidden, 2))
        forbidden.assert_not_called()

    def test_incomplete_or_infeasible_audit_never_admitted(self):
        for audit in [lambda r: {'net_benefit_U': 1.}, Mock(side_effect=ValueError('infeasible'))]:
            state = b.Incumbents(60, 'wall60', lambda: 0., 0.)
            with self.assertRaises(ValueError):
                state.offer(((1,),), {'net_benefit_U': 1.}, audit, 0)
            self.assertFalse(state.events)

    def test_nonfinite_audit_never_admitted(self):
        state = b.Incumbents(60, 'wall60', lambda: 0., 0.)
        with self.assertRaises(ValueError):
            state.offer(((1,),), {'net_benefit_U': 1.},
                        lambda _: {'net_benefit_U': float('nan'), 'independently_audited': True}, 0)
        self.assertFalse(state.events)

    def test_mutable_input_cannot_pollute_incumbent(self):
        routes, result = [[1]], {'net_benefit_U': 1., 'independently_audited': True, 'nested': [2]}
        state = b.Incumbents(60, 'wall60', lambda: 0., 0.)
        state.offer(routes, result, lambda _: result, 0)
        routes[0].append(3)
        result['nested'].append(4)
        self.assertEqual(state.events[0]['routes'], ((1,),))
        self.assertEqual(state.events[0]['score']['nested'], [2])

    def test_fixed32_uses_final_work_not_60_second_endpoint(self):
        clock = FakeTime()
        provider = FakeProvider(clock)
        cell = dict(unit_id='mock', seconds=180, regime='fixed32', complete_reconstruction_limit=32, arm='E')
        events = []
        result = b.solve_cell(cell, lambda: FakeTask(clock), provider,
                              iter([tuple(range(1, 11))] * 32), events.append,
                              now=clock, index_builder=singleton_index)
        self.assertEqual(result['complete_reconstructions'], 32)
        self.assertEqual(result['counts']['forward_attempts'], 32)
        self.assertEqual(len(events), 33)
        self.assertEqual(len(provider.sources), 32)
        self.assertEqual(result['anytime']['60'], {'status': 'NOT_REQUESTED', 'incumbent': None})
        self.assertTrue(all(source == provider.sources[0] for source in provider.sources))

    def test_fixed32_partial_work_not_filled_or_complete(self):
        clock = FakeTime()
        provider = FakeProvider(clock, advance=100.)
        cell = dict(unit_id='mock', seconds=180, regime='fixed32', complete_reconstruction_limit=32, arm='D')
        events = []
        result = b.solve_cell(cell, lambda: FakeTask(clock), provider,
                              iter([tuple(range(1, 11))] * 32), events.append,
                              now=clock, index_builder=singleton_index)
        self.assertEqual(result['status'], 'FIXED32_TIMEOUT')
        self.assertEqual(result['complete_reconstructions'], 1)
        self.assertEqual(result['counts']['forward_attempts'], 2)

    def test_instance_preparation_is_inside_clock(self):
        clock = FakeTime()

        def factory():
            clock.value = 61
            return FakeTask(clock)

        cell = dict(unit_id='mock', seconds=60, regime='wall60', complete_reconstruction_limit=1000000, arm='H')
        with self.assertRaises(TimeoutError):
            b.solve_cell(cell, factory, FakeProvider(clock), iter(()), Mock(), now=clock)

    def test_D_E_forward_projects_only_visible_interface(self):
        batch = {k: object() for k in ('features', 'adjacency', 'timestep', 'targets', 'row_weights')}
        core = SimpleNamespace(partial_batch=Mock(return_value=(batch, ())))
        neural = SimpleNamespace(predict=Mock(return_value=object()))
        scope = SimpleNamespace(require_operation=Mock())
        with patch.dict(sys.modules, profit_core=core, profit_neural=neural, experiment_scope=scope, numpy=SimpleNamespace()):
            for arm in ('D', 'E'):
                meter = b.Meter(lambda: 0.)
                self.assertIsNone(b.Predictor(object()).forward(object(), ((1,),), (2,), arm, meter))
                self.assertEqual(meter.counts['forward_attempts'], 1)
                self.assertEqual(meter.counts['forward_completions'], 1)
                passed = neural.predict.call_args.args[1]
                self.assertEqual(set(passed), {'features', 'adjacency', 'timestep'})
                self.assertTrue(all(passed[k] is batch[k] for k in passed))
        self.assertEqual(neural.predict.call_count, 2)  # mocked callbacks, no device/model forward

    def test_draft_rejected_before_scope_or_runtime(self):
        with patch.object(b, '_execute') as execute, patch.object(b, 'bind_cpu') as cpu:
            with self.assertRaises(PermissionError):
                b.run_authorized({'status': 'DRAFT_NOT_ACTIVE', 'execution_authorized': False}, {}, Path('unused'))
            execute.assert_not_called()
            cpu.assert_not_called()

    def test_out_of_role_rejected_before_runtime(self):
        scope = SimpleNamespace(allowed=frozenset({(0, 'validation', 'c205')}), operations=frozenset())
        with patch('experiment_scope.Scope.from_dict', return_value=scope), patch.object(b, '_execute') as execute:
            with self.assertRaises(ValueError):
                b.run_authorized({'status': 'AUTHORIZED_PHASE_B_ONCE', 'execution_authorized': True}, {}, Path('unused'))
            execute.assert_not_called()

    def test_matrix_order_and_limits_are_fixed_metadata(self):
        path = b.WORKSPACE_ROOT / 'research/paper_preparation_20261023/economic_shortlist_phaseB_plan_20261024/MATRIX_DRAFT.json'
        plan = json.loads(path.read_text(encoding='utf-8'))
        plan.update(status='AUTHORIZED_PHASE_B_ONCE', execution_authorized=True)
        scope = SimpleNamespace(allowed=frozenset((0, 'train', c) for c in b.CASES),
                                operations=frozenset(('initialize', 'warmup', 'infer', 'search')))
        with patch('experiment_scope.Scope.from_dict', return_value=scope):
            self.assertIs(b.validate_execution(plan, {}), scope)
            changed = copy.deepcopy(plan)
            changed['cells'][0], changed['cells'][1] = changed['cells'][1], changed['cells'][0]
            with self.assertRaises(ValueError):
                b.validate_execution(changed, {})
            changed = copy.deepcopy(plan)
            changed['cells'][0]['complete_reconstruction_limit'] = 33
            with self.assertRaises(ValueError):
                b.validate_execution(changed, {})

    def test_parent_cpu_and_thread_settings_before_children(self):
        with patch.object(b.os, 'sched_setaffinity', create=True) as affinity, patch.dict(b.os.environ, {}, clear=True):
            b.bind_cpu(7)
            affinity.assert_called_once_with(0, {7})
            self.assertEqual(b.os.environ['OMP_NUM_THREADS'], '1')
            self.assertEqual(b.os.environ['OPENBLAS_NUM_THREADS'], '1')

    def test_every_owned_resource_subprocess_has_taskset_and_inherited_cpu(self):
        child = Mock(returncode=0)
        child.communicate.return_value = ('mock', '')
        popen = Mock(return_value=child)
        with patch.object(b.os, 'sched_getaffinity', return_value={7}, create=True):
            self.assertEqual(b.bound_command(['nvidia-smi'], 7, popen=popen), 'mock')
        self.assertEqual(popen.call_args.args[0], ['taskset', '-c', '7', 'nvidia-smi'])

    def test_child_creation_refused_if_parent_unbound(self):
        popen = Mock()
        with patch.object(b.os, 'sched_getaffinity', return_value={7, 8}, create=True):
            with self.assertRaises(RuntimeError):
                b.bound_command(['nvidia-smi'], 7, popen=popen)
        popen.assert_not_called()

    def test_descendant_affinity_deviation_is_failure(self):
        child = Mock(pid=2)
        child.cpu_affinity.return_value = [7, 8]
        parent = Mock(pid=1)
        parent.cpu_affinity.return_value = [7]
        parent.children.return_value = [child]
        with self.assertRaises(RuntimeError):
            b.tree_affinity(7, parent)

    def test_resource_thresholds_do_not_require_empty_gpu(self):
        self.assertTrue(b.resource_admitted(dict(gpu_free_mib=5120, available_ram_gib=4, free_disk_gib=5)))
        self.assertFalse(b.resource_admitted(dict(gpu_free_mib=5119, available_ram_gib=4, free_disk_gib=5)))

    def test_nested_envelopes_not_exclusive_times(self):
        clock = FakeTime()
        meter = b.Meter(clock)
        with meter.timing('repair_inclusive_nested_s'):
            clock.value = 1
            with meter.timing('route_call_envelope_nested_s'):
                clock.value = 3
        self.assertEqual(meter.seconds['repair_inclusive_nested_s'], 3)
        self.assertEqual(meter.seconds['route_call_envelope_nested_s'], 2)

    def test_missing_cells_remain_not_complete(self):
        result = b.summarize([], True, True)
        self.assertEqual(result['status'], 'NOT_COMPLETE')
        self.assertIsNone(result['primary_mean_E_minus_H_U'])

    def test_locked_gates_and_case_seed_hierarchy(self):
        rows = []
        for case in b.CASES:
            for seed in (1000, 1001):
                for arm in b.ARMS:
                    for regime in ('fixed32', 'wall60'):
                        value = {'H': 100., 'D': 99., 'E': 102.}[arm]
                        rows.append(dict(status='COMPLETE', cell=dict(case=case, search_seed=seed, arm=arm, regime=regime), final=dict(net_benefit_U=value)))
        result = b.summarize(rows, True, True)
        self.assertEqual(result['primary_mean_E_minus_H_U'], 2)
        self.assertTrue(all(result['gates'].values()))
        self.assertFalse(result['validation_authorized'])
        self.assertEqual(b.summarize(rows, True, False)['decision'], 'STOP_PHASE_B_RULE')
        for row in rows:
            if row['cell']['arm'] == 'E' and row['cell']['regime'] == 'wall60':
                row['final']['net_benefit_U'] = 101.
        self.assertFalse(b.summarize(rows, True, True)['gates']['wall60_E_minus_H_gt_1'])


if __name__ == '__main__':
    unittest.main()
