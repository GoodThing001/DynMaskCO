"""Abstract DAG, arc-table, clock and interface tests; no physical customer instances."""
import ast
import copy
import datetime
import itertools
import json
import gzip
import math
from pathlib import Path
import random
import tempfile
from types import SimpleNamespace
import unittest

from split_core import (EPS, Budget, NecessaryBounds, SplitDeadline, SplitWork,
                        StrictArcProvider, concatenate, dag_partition, economic_split,
                        enumerate_arcs)
from split_records import CellRecorder
from split_search import (AfterBAccept, Bindings, run_guided, frozen_bounds, run_online_cell,
                          OnlineOrigin, anchored_clock_factory)
from split_reporting import stage_report


HERE = Path(__file__).resolve().parent
ROOT = next(p for p in HERE.parents if (p / 'AGENTS.md').is_file())
FROZEN = ROOT / 'C-VRP_Cold-chainVehicleRoutingProblem/scripts/static_profit/timed_search.py'


class SimTime:
    def __init__(self):
        self.t = 0.0

    def now(self):
        return self.t


def graph_partition(n, arcs, original=None):
    work = SplitWork()
    return dag_partition(tuple(range(1, n + 1)), arcs,
                         tuple(range(1, n + 1)) if original is None else original,
                         budget=Budget(math.inf, lambda: 0), work=work)


def exhaustive(n, arcs):
    alternatives = []
    for bits in itertools.product((False, True), repeat=n - 1):
        cuts = tuple(i + 1 for i, take in enumerate(bits) if take) + (n,)
        left, values = 0, []
        for right in cuts:
            if (left, right) not in arcs:
                break
            values.append(arcs[left, right])
            left = right
        else:
            alternatives.append((sum(values), cuts))
    return min(alternatives, key=lambda row: (-row[0], row[1]))


class CoreTests(unittest.TestCase):
    def test_dag_matches_exhaustive_abstract_graphs(self):
        rng = random.Random(27031)
        for n in range(1, 9):
            for _ in range(12):
                arcs = {(i, j): rng.randrange(-9, 10)
                        for i in range(n) for j in range(i + 1, n + 1)
                        if j == i + 1 or rng.random() < .65}
                expected = exhaustive(n, arcs)
                actual = graph_partition(n, arcs)
                self.assertEqual((actual.value, actual.cuts), expected)

    def test_multiple_boundaries_change_and_original_lower_bound(self):
        arcs = {(0, 2): 2, (2, 4): 2, (4, 6): 2,
                (0, 1): 3, (1, 3): 7, (3, 6): 8}
        p = graph_partition(6, arcs, (2, 4, 6))
        self.assertEqual(p.cuts, (1, 3, 6))
        self.assertGreaterEqual(p.value, p.original_value)
        self.assertEqual(tuple(x for r in p.routes for x in r), tuple(range(1, 7)))

    def test_negative_rewards_and_ties_have_no_vehicle_priority(self):
        p = graph_partition(3, {(0, 1): -2, (1, 2): -2, (2, 3): -2, (0, 3): -6})
        self.assertEqual(p.value, -6)
        self.assertEqual(p.cuts, (1, 2, 3))

    def test_dp_does_not_apply_acceptance_epsilon(self):
        p = graph_partition(2, {(0, 1): 0, (1, 2): 0, (0, 2): EPS / 2})
        self.assertEqual(p.cuts, (2,))

    def test_missing_original_arc_is_an_error(self):
        with self.assertRaisesRegex(ValueError, 'original partition arc'):
            graph_partition(2, {(0, 2): 1})

    def test_all_concatenation_rules_and_internal_order(self):
        routes = ((5, 6), (3, 4), (1, 2))
        b = Budget(math.inf, lambda: 0)
        c = concatenate(routes, 'S_C', expected=range(1, 7), budget=b)
        d = concatenate(routes, 'S_D', expected=range(1, 7), budget=b,
                        endpoint_value=lambda a, z: 0 if z == 5 else 1)
        h = concatenate(routes, 'S_H', expected=range(1, 7), budget=b,
                        endpoint_value=lambda a, z: 2 if z == 3 else 1)
        self.assertEqual(c[0], ((1, 2), (3, 4), (5, 6)))
        self.assertEqual(d[0], ((1, 2), (5, 6), (3, 4)))
        self.assertEqual(h[0], c[0])
        tied = concatenate(routes, 'S_D', expected=range(1, 7), budget=b,
                           endpoint_value=lambda a, z: 1)
        self.assertEqual(tied, c)

    def test_coverage_rejected_before_oracle(self):
        for routes in (((1, 2), (2, 3)), ((1,), (2,))):
            with self.assertRaisesRegex(ValueError, 'coverage'):
                concatenate(routes, 'S_C', expected=(1, 2, 3),
                            budget=Budget(math.inf, lambda: 0))

    def test_arbitrary_infeasible_prefix_does_not_prune_extensions(self):
        requested = []
        work = SplitWork()
        def provider(i, j, route):
            requested.append((i, j))
            return None if (i, j) == (0, 2) else 1
        arcs = enumerate_arcs((1, 2, 3), provider,
                              budget=Budget(math.inf, lambda: 0), work=work)
        self.assertIn((0, 3), arcs)
        self.assertIn((0, 3), requested)

    def test_capacity_tolerance_and_monotone_only_pruning(self):
        b = Budget(math.inf, lambda: 0)
        bounds = NecessaryBounds({1: 1, 2: EPS, 3: 1}, {1: 0, 2: 0, 3: 0},
                                 1, 0, .8)
        calls = []
        work = SplitWork()
        arcs = enumerate_arcs((1, 2, 3), lambda i, j, r: calls.append((i, j)) or 1,
                              budget=b, bounds=bounds, work=work)
        self.assertIn((0, 2), arcs)
        self.assertNotIn((0, 3), calls)
        self.assertGreater(work.capacity_pruned_segments, 0)
        with self.assertRaisesRegex(ValueError, 'nonnegative'):
            NecessaryBounds({1: -1}, {1: 0}, 1, 0, .8).validate((1,))

    def test_quality_tolerance_is_retention_not_minutes(self):
        bound = NecessaryBounds({1: 0}, {1: 1}, 1, .01, .8)
        edge = (1 - .8 + EPS) / .01
        self.assertGreaterEqual(bound.maximum_age, edge)
        for service, allowed in ((edge, True), (edge + 1e-5, False)):
            bounds = NecessaryBounds({1: 0}, {1: service}, 1, .01, .8)
            arcs = enumerate_arcs((1,), lambda i, j, r: 1,
                budget=Budget(math.inf, lambda: 0), bounds=bounds, work=SplitWork())
            self.assertEqual(bool(arcs), allowed)

    def test_condition_derived_route_size_and_segment_bounds(self):
        ids = tuple(range(1, 101))  # Abstract graph labels, without customer attributes.
        for rate, minimum, size in ((60 * 3.08e-6, .8, 12),
                                   (60 * 3.08e-6, .85, 9),
                                   (60 * 1.96e-6, .8, 18), (0, .8, 100)):
            bounds = NecessaryBounds(dict.fromkeys(ids, 0), dict.fromkeys(ids, 90),
                                     1, rate, minimum)
            self.assertEqual(bounds.route_size_bound(ids), size)
            work = SplitWork()
            enumerate_arcs(ids, lambda i, j, r: setattr(work, 'segment_requests',
                work.segment_requests + 1) or 1,
                budget=Budget(math.inf, lambda: 0), bounds=bounds, work=work)
            self.assertEqual(work.segment_requests, sum(min(size, 100 - i) for i in range(100)))
            if size == 12:
                self.assertEqual(work.segment_requests, 1134)
            if size == 100:
                self.assertEqual(work.segment_requests, 5050)

    def test_arc_timeout_and_exception_preserve_attempt_cost(self):
        sim = SimTime()
        work = SplitWork()
        def route(segment):
            sim.t = 2
            return SimpleNamespace(feasible=True, reason='abstract', net_benefit=3)
        provider = StrictArcProvider(route, Budget(1, sim.now), work)
        with self.assertRaises(SplitDeadline):
            provider(0, 1, (1,))
        self.assertEqual(work.segment_requests, 1)
        self.assertEqual(work.records[0]['status'], 'COMPLETED_LATE')
        self.assertEqual(work.arc_seconds, 2)


class HeatTable:
    def __getitem__(self, pair):
        a, b = pair
        return float(-b)

    def tolist(self):
        return [[0, -1], [-1, 0]]


class AbstractTask:
    initial_routes = ((1, 2), (3, 4), (5, 6))
    repaired_routes = ((1,), (2, 3), (4, 5, 6))

    def __init__(self, sim, log):
        self.sim, self.log = sim, log
        self.role = 'ABSTRACT_INTERFACE'
        self.weights = {(1, 2): 1, (3, 4): 1, (5, 6): 1,
                        (1,): 3, (2, 3): 3, (4, 5, 6): 3,
                        (1, 2, 3): 10, (4, 5): 10, (6,): 10}
        self.audit_delay = 0
        self.arc_failure = False

    def initial(self):
        self.log.append(('initial',))
        return self.initial_routes

    def evaluate(self, routes, *, audit=False):
        routes = tuple(tuple(r) for r in routes)
        self.log.append(('evaluate', routes, audit))
        if audit and routes == ((1, 2, 3), (4, 5), (6,)):
            self.sim.t += self.audit_delay
        return dict(net_benefit_U=math.fsum(self.weights[r] for r in routes),
                    independently_audited=audit)

    def route(self, route):
        if self.arc_failure:
            raise RuntimeError('injected strict interface failure')
        value = self.weights.get(tuple(route))
        return SimpleNamespace(feasible=value is not None, reason='abstract_arc_table',
                               net_benefit=value)

    def identity(self):
        return dict(kind='ABSTRACT_GRAPH_NO_CUSTOMER_DATA')


def abstract_runtime():
    sim, log, random_calls = SimTime(), [], []
    task = AbstractTask(sim, log)
    heat = HeatTable()
    class Provider:
        arm = 'B'
        def sync(self): log.append(('sync',))
        def heatmap(self, task, routes, removed, variant, step):
            log.append(('heatmap', routes, removed, step))
            return heat
    class RNG:
        def __init__(self, seed):
            self.rng = random.Random(seed)
        def choice(self, population, size, replace):
            result = tuple(self.rng.sample(list(population), size))
            random_calls.append(result)
            return result
    def remove(routes, removed):
        log.append(('remove', routes, removed))
        return tuple(tuple(c for c in r if c not in removed) for r in routes)
    def repair(task, partial, removed, **kwargs):
        log.append(('repair', partial, removed, kwargs['heatmap'] is heat,
                    kwargs['topk'], kwargs['regret'], kwargs['fallback']))
        return task.repaired_routes
    # Extract the actual frozen clock and B loop without executing its imports.
    tree = ast.parse(FROZEN.read_text(encoding='utf-8'))
    selected = [node for node in tree.body if isinstance(node, (ast.ClassDef, ast.FunctionDef))
                and node.name in ('SearchClock', 'guided_search')]
    class ExistingBudgetExpired(Exception): pass
    class FixedDateTime(datetime.datetime):
        @classmethod
        def now(cls, tz=None):
            return cls(2026, 10, 31, tzinfo=datetime.timezone.utc)
    env = dict(datetime=SimpleNamespace(datetime=FixedDateTime, timezone=datetime.timezone,
                                       timedelta=datetime.timedelta),
               math=math, time=SimpleNamespace(perf_counter=sim.now),
               require_operation=lambda operation: log.append(('scope', operation)),
               repair=repair, remove_customers=remove, BudgetExpired=ExistingBudgetExpired,
               np=SimpleNamespace(random=SimpleNamespace(default_rng=RNG),
                                  arange=lambda a, b: list(range(1, 7))))
    exec(compile(ast.Module(body=selected, type_ignores=[]), str(FROZEN), 'exec'), env)
    bindings = Bindings(lambda: env['require_operation']('search'), env['SearchClock'], RNG,
                        lambda rng, count: tuple(rng.choice(range(1, 7), size=count, replace=False)),
                        remove, repair, (ExistingBudgetExpired,), lambda x: x.tolist())
    return sim, log, random_calls, task, Provider(), bindings, env


class HookAndStorageTests(unittest.TestCase):
    def setUp(self):
        self.temporary = tempfile.TemporaryDirectory(dir=HERE.parent)
        self.addCleanup(self.temporary.cleanup)

    def recorder(self, name='cell'):
        return CellRecorder(Path(self.temporary.name) / name, dict(cell='abstract'))

    def run_arm(self, mode, *, audit_delay=0):
        sim, log, rng_calls, task, provider, bindings, env = abstract_runtime()
        task.audit_delay = audit_delay
        recorder = self.recorder(mode)
        result = run_guided(task, provider, 'abstract', seconds=60, iterations=2, seed=77,
                   mode=mode, recorder=recorder, snapshot_consumption=lambda: dict(abstract=1),
                   enter_closing=lambda: None, expected=range(1, 7), bindings=bindings,
                   now=sim.now, remove_count=2)
        return result, recorder, rng_calls, log

    def test_split_disabled_matches_actual_frozen_loop_and_rng(self):
        sim, log, rng_calls, task, provider, bindings, env = abstract_runtime()
        old = env['guided_search'](task, provider, 'abstract', seconds=60,
                                   iterations=2, seed=77, remove_count=2, topk=8)
        result, _, actual_rng, actual_calls = self.run_arm('B')
        self.assertEqual(actual_calls, log)
        self.assertEqual(actual_rng, rng_calls)
        self.assertEqual(result['history'], old['history'])
        self.assertEqual(result['attempts'], old['attempts'])
        self.assertEqual(result['routes'], old['routes'])

    def test_split_reuses_heatmap_provenance_and_does_not_recurse(self):
        result, recorder, rng, _ = self.run_arm('S_H')
        split = result['split']
        self.assertEqual((split['triggered'], split['accepted']), (1, 1))
        event = split['events'][0]
        self.assertEqual(event['source_routes'], [[1, 2], [3, 4], [5, 6]])
        self.assertEqual(event['removed'], list(rng[0]))
        with gzip.open(recorder.directory / 'events.jsonl.gz', 'rt', encoding='utf-8') as f:
            raw = json.loads(f.readline())
        self.assertEqual(raw['reused_heatmap'], [[0, -1], [-1, 0]])
        self.assertEqual(event['full_record'], 'events.jsonl.gz#line=1')
        self.assertEqual(event['heatmap_origin'], 'B_REPAIR_PRE_SOURCE_STATE_AND_REMOVED_SET')
        self.assertEqual([e.get('cause') for e in result['history']], [None, 'B', 'SPLIT'])
        self.assertEqual(len(rng), 2)
        self.assertEqual(split['extra_backbone_forwards'], 0)

    def test_audit_completed_after_deadline_is_not_accepted(self):
        result, _, _, _ = self.run_arm('S_C', audit_delay=60.001)
        self.assertEqual(result['final']['net_benefit_U'], 9)
        self.assertEqual(result['split']['accepted'], 0)
        self.assertEqual(result['split']['timeouts'], 1)
        self.assertEqual(result['anytime']['60']['incumbent']['score']['net_benefit_U'], 9)

    def test_audit_completed_exactly_at_deadline_is_accepted(self):
        result, _, _, _ = self.run_arm('S_C', audit_delay=60)
        self.assertEqual(result['anytime']['60']['incumbent']['score']['net_benefit_U'], 30)
        self.assertEqual(result['split']['accepted'], 1)
        self.assertEqual(result['anytime']['30']['incumbent']['score']['net_benefit_U'], 9)

    def test_first_eight_b_events_only(self):
        sim, log, rng, task, provider, bindings, env = abstract_runtime()
        clock = env['SearchClock'](task, 60)
        clock.initialize()
        clock.offer(task.repaired_routes, 1)
        hook = AfterBAccept('S_C', task, clock, self.recorder(), expected=range(1, 7),
              bounds=None, distance=None, snapshot_consumption=lambda: dict(abstract=0),
              serialize_heatmap=lambda h: h.tolist(), now=sim.now)
        for i in range(12):
            hook.on_accept(task.repaired_routes, 9, source_routes=task.initial_routes,
                           removed=(1, 2), heatmap=HeatTable(), iteration=i + 1)
        self.assertEqual(hook.triggered, 8)
        self.assertEqual(len(hook.events), 8)

    def test_input_b_is_saved_before_arc_failure_and_recovery_is_read_only(self):
        sim, log, rng, task, provider, bindings, env = abstract_runtime()
        task.arc_failure = True
        recorder = self.recorder()
        with self.assertRaisesRegex(RuntimeError, 'strict interface'):
            run_guided(task, provider, 'abstract', seconds=60, iterations=2, seed=77,
                mode='S_C', recorder=recorder, snapshot_consumption=lambda: dict(attempted=1),
                enter_closing=lambda: None, expected=range(1, 7), bindings=bindings,
                now=sim.now, remove_count=2)
        recovered = CellRecorder.recover(recorder.directory)
        self.assertEqual(recovered['progress']['incumbent']['score']['net_benefit_U'], 9)
        self.assertEqual(recovered['failure']['consumption'], dict(attempted=1))
        self.assertIsNone(recovered['terminal'])
        with gzip.open(recorder.directory / 'events.jsonl.gz', 'rt', encoding='utf-8') as f:
            events = [json.loads(x) for x in f]
        self.assertEqual(events[0]['work']['segment_requests'], 1)
        self.assertEqual(events[0]['status'], 'FAILED')

    def test_b_progress_exists_before_first_split_route_request(self):
        sim, log, rng, task, provider, bindings, env = abstract_runtime()
        recorder = self.recorder()
        original_route = task.route
        witnessed = []
        def route(segment):
            progress = json.loads((recorder.directory / 'progress.json').read_text())
            if not witnessed:
                self.assertEqual(progress['status'], 'B_ACCEPTED')
                self.assertEqual(progress['incumbent']['score']['net_benefit_U'], 9)
                witnessed.append(True)
            return original_route(segment)
        task.route = route
        run_guided(task, provider, 'abstract', seconds=60, iterations=1, seed=77,
            mode='S_C', recorder=recorder, snapshot_consumption=lambda: dict(core=1),
            enter_closing=lambda: None, expected=range(1, 7), bindings=bindings,
            now=sim.now, remove_count=2)
        self.assertTrue(witnessed)

    def test_first_write_progress_update_terminal_and_duplicate_directory(self):
        recorder = self.recorder()
        recorder.progress([], status='FIRST', split_count=0, consumption=dict(core=0))
        recorder.progress([dict(score=1)], status='NEXT', split_count=1, consumption=dict(core=3))
        recorder.finish(dict(status='ABSTRACT_TEST_COMPLETE'))
        recovered = CellRecorder.recover(recorder.directory)
        self.assertEqual(recovered['progress']['consumption']['core'], 3)
        self.assertEqual(recovered['terminal']['status'], 'ABSTRACT_TEST_COMPLETE')
        with self.assertRaises(FileExistsError):
            CellRecorder(recorder.directory, dict(cell='abstract'))
        with self.assertRaises(FileExistsError):
            recorder.finish(dict(status='OVERWRITE'))

    def test_terminal_persistence_failure_is_not_success(self):
        sim, log, rng, task, provider, bindings, env = abstract_runtime()
        recorder = self.recorder()
        recorder.finish = lambda result: (_ for _ in ()).throw(OSError('injected disk error'))
        with self.assertRaisesRegex(OSError, 'disk error'):
            run_guided(task, provider, 'abstract', seconds=60, iterations=1, seed=77,
                mode='B', recorder=recorder, snapshot_consumption=lambda: dict(core=3),
                enter_closing=lambda: None, expected=range(1, 7), bindings=bindings,
                now=sim.now, remove_count=2)
        self.assertEqual(CellRecorder.recover(recorder.directory)['failure']['status'], 'FAILED')

    def test_closing_phase_failure_preserves_history_and_ledger(self):
        sim, log, rng, task, provider, bindings, env = abstract_runtime()
        recorder = self.recorder()
        def closing():
            raise RuntimeError('injected phase ledger failure')
        with self.assertRaisesRegex(RuntimeError, 'phase ledger'):
            run_guided(task, provider, 'abstract', seconds=60, iterations=1, seed=77,
                mode='B', recorder=recorder, snapshot_consumption=lambda: dict(core=7),
                enter_closing=closing, expected=range(1, 7), bindings=bindings,
                now=sim.now, remove_count=2)
        recovered = CellRecorder.recover(recorder.directory)
        self.assertEqual(recovered['failure']['consumption']['core'], 7)
        self.assertEqual(recovered['progress']['incumbent']['score']['net_benefit_U'], 9)

    def test_online_origin_precedes_task_construction(self):
        sim, log, rng, task, provider, bindings, env = abstract_runtime()
        recorder = self.recorder()
        def build_task():
            sim.t = 7
            return task
        result = run_online_cell(build_task, provider, 'abstract', bindings=bindings,
            now=sim.now, seconds=60, iterations=1, seed=77, mode='B', recorder=recorder,
            snapshot_consumption=lambda: dict(core=0), enter_closing=lambda: None,
            expected=range(1, 7), remove_count=2)
        self.assertEqual(result['history'][0]['elapsed_s'], 7)
        self.assertEqual(result['timing']['initialization_s'], 7)
        self.assertEqual(log.count(('sync',)), 1)

    def test_expired_task_preparation_does_not_start_initializer(self):
        sim, log, rng, task, provider, bindings, env = abstract_runtime()
        recorder = self.recorder()
        def build_task():
            sim.t = 61
            return task
        with self.assertRaisesRegex(RuntimeError, 'preparation exhausted'):
            run_online_cell(build_task, provider, 'abstract', bindings=bindings,
                now=sim.now, seconds=60, iterations=1, seed=77, mode='B', recorder=recorder,
                snapshot_consumption=lambda: dict(core=0), enter_closing=lambda: None,
                expected=range(1, 7), remove_count=2)
        self.assertNotIn(('initial',), log)
        self.assertIsNone(CellRecorder.recover(recorder.directory)['failure']['incumbent'])

    def test_anchored_cpu_clock_does_not_claim_gpu_sync(self):
        sim, log, rng, task, provider, bindings, env = abstract_runtime()
        origin = OnlineOrigin(0, datetime.datetime(2026, 10, 31, tzinfo=datetime.timezone.utc))
        sim.t = 5
        clock = anchored_clock_factory(bindings.clock_factory, origin)(task, 60)
        self.assertFalse(clock.sync_used)
        self.assertEqual(clock.elapsed(), 5)
        self.assertEqual(clock.deadline, 60)

    def test_frozen_parameter_binding_uses_services_and_current_condition(self):
        task = SimpleNamespace(ins=dict(nodes=[{3: 0, 6: 0}, {3: 3, 6: 90}]),
                 c=dict(routing=dict(capacity_kg=20000)),
                 model=SimpleNamespace(rate=.001, minimum=.85))
        bounds = frozen_bounds(task)
        self.assertEqual(bounds.demands[1], 3)
        self.assertEqual(bounds.services[1], 90)
        self.assertEqual(bounds.minimum_quality, .85)


class ReportingTests(unittest.TestCase):
    def fixture(self, stage='A'):
        matrix, records = [], []
        cases = [('abstract_a', 'g1'), ('abstract_b', 'g1'), ('abstract_c', 'g2')]
        if stage == 'B':
            cases += [('abstract_d', 'g3'), ('abstract_e', 'g4')]
        for case, geometry in cases:
            for seed in (1, 2):
                for arm in ('B', 'S_D', 'S_H', 'ALNS'):
                    for rep in (('',) if arm == 'ALNS' else (range(3) if stage == 'B' else (0,))):
                        key = f'{case}_{seed}_{arm}_{rep}'
                        matrix.append(dict(id=key, stage=stage, case=case, geometry=geometry,
                            search_seed=seed, arm=arm, training_repeat=rep))
                        delta = 0 if arm in ('B', 'ALNS') else 10 if arm == 'S_D' else 40
                        records.append(dict(id=key, U=100 + delta, status='COMPLETE',
                            audit_complete=True, credited_seconds=60, accepted_after_deadline=0))
        return matrix, records

    def test_geometry_macro_not_instance_weighted(self):
        matrix, records = self.fixture()
        lookup = {r['id']: r for r in records}
        for m in matrix:
            if m['arm'] == 'S_H' and m['geometry'] == 'g1':
                lookup[m['id']]['U'] = 120
        result = stage_report(matrix, records, stage='A', accounting_closed=True)
        self.assertEqual(result['comparisons']['B']['macro'], 30)
        self.assertTrue(result['gate_passed'])

    def test_missing_and_audit_failure_never_become_zero(self):
        matrix, records = self.fixture()
        result = stage_report(matrix, records[:-1], stage='A', accounting_closed=True)
        self.assertEqual(result['status'], 'NOT_COMPLETE')
        self.assertIsNone(result['decision'])
        records[0]['audit_complete'] = False
        self.assertEqual(stage_report(matrix, records, stage='A', accounting_closed=True)['status'],
                         'NOT_COMPLETE')

    def test_final_three_repeats_and_single_alns_identity(self):
        matrix, records = self.fixture('B')
        result = stage_report(matrix, records, stage='B', accounting_closed=True)
        self.assertEqual(result['comparisons']['ALNS']['macro'], 40)
        self.assertEqual(set(result['by_training_repeat']), {'0', '1', '2'})
        self.assertTrue(result['gate_passed'])

    def test_h_not_replaced_by_distance_when_h_guidance_gate_fails(self):
        matrix, records = self.fixture()
        lookup = {r['id']: r for r in records}
        for m in matrix:
            if m['arm'] == 'S_D':
                lookup[m['id']]['U'] = 150
        result = stage_report(matrix, records, stage='A', accounting_closed=True)
        self.assertEqual(result['decision'], 'STOP_ECONOMIC_SPLIT_RULE')


if __name__ == '__main__':
    unittest.main(verbosity=2)
