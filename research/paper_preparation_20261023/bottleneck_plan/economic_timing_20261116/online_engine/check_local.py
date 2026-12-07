"""Artificial-state acceptance; no dataset loading or route oracle calls."""
import datetime as dt
import importlib.util
import json
import math
from pathlib import Path
import sys
from collections import Counter
from types import SimpleNamespace
from unittest.mock import patch

import numpy as np

HERE = Path(__file__).resolve().parent
ROOT = next(p for p in HERE.parents if (p/'C-VRP_Cold-chainVehicleRoutingProblem').is_dir())
EXT = ROOT/'C-VRP_Cold-chainVehicleRoutingProblem'
sys.path.insert(0, str(EXT/'comparisons/static_coldchain/upstream/ALNS'))
sys.path.insert(0, str(EXT/'scripts/static_profit'))
from alns import ALNS
from alns.Result import Result
from alns.Statistics import Statistics
from alns.accept import SimulatedAnnealing
from alns.select import RouletteWheel
import timed_search as timed
import profit_search as search
from timing_engine import Schedule, bind_session, iterate_scheduled


class Time:
    def __init__(self, t=0.): self.t = t
    def __call__(self): return self.t


class State:
    def __init__(self, value):
        self.value = float(value)
        self.routes, self.pending, self.fallback = ((1,),), (), None
    def objective(self): return self.value


class Task:
    role = 'train'
    model = SimpleNamespace(price=1.)
    ins = dict(nodes=[[0, 0, 0, 100.]])
    def __init__(self): self.audit_count = 0
    def evaluate(self, routes, *, audit=False):
        self.audit_count += int(audit)
        return dict(net_benefit_U=float(routes[0][0]), independently_audited=audit)
    def initial(self): return ((1,),)
    def identity(self): return dict(artificial=True)


def setup_schedule(arm='INTERLEAVED', pipeline=None):
    now, task = Time(), Task()
    clock = timed.SearchClock(task, 60., now=now)
    clock.offer(((1,),), 0)
    quota = SimpleNamespace(mode='alns', strict_cap=math.inf)
    if pipeline is None:
        def pipeline(*args, **kwargs):
            assert quota.mode == 'economic'
            assert task.evaluate == original
            kwargs['state']['calls'] += 1
            now.t += .2
            return dict(history=[], late=False)
    original = task.evaluate
    schedule = Schedule(task, clock, pipeline, 'CORE', quota, None, arm,
                        evaluate=original, state=dict(calls=0), now=now)
    return schedule, now, task, clock, quota


def equivalence():
    class EmptySchedule:
        def boundary(self, best, current): return best, current
        def close(self): pass
    def run(custom):
        engine = ALNS(np.random.default_rng(1234))
        for i in range(3):
            def destroy(state, rng, i=i):
                return State(state.value + float(rng.integers(-3, 4)) + i)
            engine.add_destroy_operator(destroy, name=str(i))
        for i in range(2):
            def repair(state, rng, i=i):
                return State(state.value + float(rng.integers(-2, 3)) - i)
            engine.add_repair_operator(repair, name=str(i))
        select = RouletteWheel([25, 5, 1, 0], .8, 3, 2)
        accept = SimulatedAnnealing(5., .01, .98)
        calls = [0]
        def stop(*args):
            calls[0] += 1
            return calls[0] > 100
        if custom:
            result = iterate_scheduled(engine, State(100), select, accept, stop,
                schedule=EmptySchedule(), statistics_type=Statistics, result_type=Result)
        else:
            result = engine.iterate(State(100), select, accept, stop)
        return (result.best_state.value, result.statistics.objectives.tolist(),
                select.destroy_weights.tolist(), select.repair_weights.tolist(),
                accept._temperature, engine._rng.bit_generator.state, calls)
    assert run(False) == run(True)


def schedule_checks():
    schedule, now, task, clock, quota = setup_schedule()
    best, current = State(99), State(105)
    now.t = 28.99
    assert schedule.boundary(best, current) == (best, current)
    assert schedule.records == []
    now.t = 29.2
    assert schedule.boundary(best, current) == (best, current)
    assert schedule.state['calls'] == 1 and quota.mode == 'alns'
    assert task.audit_count == 1  # no duplicate audit for an empty pipeline
    now.t = 58.1
    schedule.boundary(best, current)
    assert schedule.state['calls'] == 2
    assert [r['scheduled_end_s'] for r in schedule.records] == [30., 59.]
    assert abs(schedule.records[0]['delay_s']-.2) < 1e-10

    schedule, now, task, clock, quota = setup_schedule(arm='LATE')
    now.t = 59.2
    schedule.boundary(best, current)
    assert schedule.records[0]['status'] == 'MISSED_WINDOW'
    assert schedule.records[0]['actual_start_s'] is None
    assert schedule.records[1]['scheduled_end_s'] == 60.
    assert schedule.state['calls'] == 1

    schedule, now, *_ = setup_schedule()
    now.t = 60.2
    schedule.boundary(best, current)
    assert all(r['status'] == 'MISSED_WINDOW' for r in schedule.records)
    assert schedule.state['calls'] == 0


def injection_and_restore():
    schedule, now, task, clock, quota = setup_schedule()
    def pipeline(*args, **kwargs):
        assert quota.mode == 'economic'
        kwargs['state']['calls'] += 1
        quota.strict_cap = 42
        now.t += .2
        return dict(history=[dict(elapsed_s=now.t, routes=[[10]], component='native',
            score=dict(net_benefit_U=10., independently_audited=True))], late=False)
    schedule.pipeline = pipeline
    now.t = 29.1
    best, current = schedule.boundary(State(99), State(105))
    assert best is current and best.value == 90. and best.routes == ((10,),)
    assert len(clock.events) == 2 and task.audit_count == 1
    assert quota.strict_cap == math.inf and quota.mode == 'alns'
    assert clock.events[-1]['elapsed_s'] == 29.3
    original = task.evaluate
    def broken(*args, **kwargs):
        quota.strict_cap = 7
        raise RuntimeError('artificial component failure')
    schedule.pipeline = broken
    now.t = 58.1
    try:
        schedule.boundary(best, current)
    except RuntimeError as error:
        assert str(error) == 'artificial component failure'
    else:
        raise AssertionError('Failure must propagate')
    assert task.evaluate == original and quota.mode == 'alns' and quota.strict_cap == math.inf


def invalid_events():
    for elapsed, audited in ((30.01, True), (29.2, False)):
        schedule, now, *_ = setup_schedule()
        now.t = 29.1
        schedule.pipeline = lambda *a, **k: dict(history=[dict(elapsed_s=elapsed,
            routes=[[10]], component='native', score=dict(net_benefit_U=10.,
            independently_audited=audited))])
        try:
            schedule.boundary(State(99), State(105))
        except ValueError:
            pass
        else:
            raise AssertionError('Late/unaudited improvement accepted')


def continuous_session():
    now, task, holder = Time(), Task(), {}
    quota = SimpleNamespace(mode='alns', strict_cap=math.inf)
    boundaries, temperatures, state_ids, rng_ids = [], [], [], []
    calls = []
    old_clock, old_iterate = timed.SearchClock, ALNS.iterate
    closed = []
    def pipeline(*args, **kwargs):
        calls.append((kwargs['window_start'], kwargs['deadline'], id(kwargs['state'])))
        kwargs['state']['calls'] += 1
        now.t += .1
        return dict(history=[dict(elapsed_s=now.t, routes=[[10]], component='rr',
            score=dict(net_benefit_U=10., independently_audited=True))] if len(calls)==1 else [], late=False)
    def artificial_search(task, *, seconds, iterations, seed):
        assert abs(seconds-60.) < 1e-9
        task.initial()
        engine = ALNS(np.random.default_rng(seed))
        def destroy(state, rng):
            state_ids.append(id(state)); rng_ids.append(id(rng)); boundaries.append(now.t)
            now.t += 1.
            return state
        engine.add_destroy_operator(destroy)
        engine.add_repair_operator(lambda state, rng: state)
        select = RouletteWheel([25, 5, 1, 0], .8, 1, 1)
        accept = SimulatedAnnealing(5., .01, .98)
        count = [0]
        def stop(*args):
            temperatures.append(accept._temperature)
            if now.t >= 60.: return True
            count[0] += 1
            return False
        result = engine.iterate(State(99.), select, accept, stop)
        assert result.best_state.value == 90.
        return dict(iterations=count[0])
    with patch.object(search, 'alns_search', artificial_search), \
         patch.object(timed, 'single_cpu_guard', lambda: [0]), \
         patch.object(timed, 'require_operation', lambda *a: None):
        with bind_session(task, holder, timed=timed, search=search, alns_class=ALNS,
            statistics_type=Statistics, result_type=Result, pipeline=pipeline,
            create_state=lambda: dict(calls=0), recipe='CORE', arm='INTERLEAVED',
            quota=quota, cached=None, origin=0., origin_utc=dt.datetime.now(dt.timezone.utc),
            enter_closing=lambda: closed.append(True), now=now):
            result = timed.classical_search(task, 'alns', seconds=60., iterations=1000, seed=77)
    assert result['failure'] is None, result['failure']
    assert result['final']['net_benefit_U'] == 10.
    assert len(calls) == 2 and calls[0][:2] == (29., 30.) and calls[1][:2] == (58., 59.)
    assert calls[0][2] == calls[1][2]
    assert len(set(rng_ids)) == 1 and len(set(state_ids)) == 2
    assert all(b <= a for a, b in zip(temperatures, temperatures[1:]))
    assert any(29. < t < 30. for t in boundaries)  # early completion returns to ALNS
    assert closed == [True]
    assert timed.SearchClock is old_clock and ALNS.iterate is old_iterate
    assert all(e['elapsed_s'] <= 60. for e in result['history'])


def separate_quota():
    old = HERE.parents[1]/'autonomous_5h_20261115/long_tail_online'
    sys.path.append(str(old))
    spec = importlib.util.spec_from_file_location('timing_worker_under_test', HERE/'ejection_worker.py')
    module = importlib.util.module_from_spec(spec)
    spec.loader.exec_module(module)
    class Parent:
        def __init__(self): self.requests = 0
        def route(self): self.requests += 1
        def reject(self, why): raise RuntimeError(why)
    parent = Parent()
    quota = module.SessionQuota(parent)
    quota.operations['alns_strict_requests'] = 15_000_000
    quota.mode = 'economic'
    quota.route()
    assert parent.requests == 1 and quota.operations['economic_strict_requests'] == 1
    quota.mode = 'alns'
    try:
        quota.route()
    except RuntimeError:
        pass
    else:
        raise AssertionError('ALNS pool exceeded')
    assert parent.requests == 1


def configuration_install():
    old = HERE.parents[1]/'autonomous_5h_20261115/long_tail_online'
    sys.path.append(str(old))
    spec = importlib.util.spec_from_file_location('timing_config_under_test', HERE/'ejection_worker.py')
    module = importlib.util.module_from_spec(spec)
    spec.loader.exec_module(module)
    runtime = SimpleNamespace(**{name: {} for name in
        ('LIMITS', 'STAGES', 'CELL', 'POST', 'STATE_LIMIT')})
    plan = dict(limits={'total': 1}, stage_limits={'load': {}},
                cell_limits={'ALNS': {}, 'LATE': {}, 'INTERLEAVED': {}},
                post_limits={}, state_limits={})
    installed = []
    with patch.dict(sys.modules, canonical_split_runtime=runtime), \
         patch.object(module.xtw_adapter, 'install', lambda value: installed.append(value)), \
         patch.object(Path, 'read_text', lambda *a, **k: '{"component":"CORE"}'):
        module.configure_runtime(plan)
    assert installed == [plan]
    assert module.COMPONENT == 'CORE'
    assert module.worker.ARMS == ('ALNS', 'LATE', 'INTERLEAVED')
    assert module.worker.solve_tail is module.solve_timing
    assert runtime.CELL == plan['cell_limits']
    # Both normal and --alns execution enter configure before the branch.
    import ast
    tree = ast.parse((old/'pilot_worker.py').read_text(encoding='utf-8'))
    main = next(node for node in tree.body if isinstance(node, ast.FunctionDef) and node.name == 'main')
    configure_line = next(node.lineno for node in ast.walk(main) if isinstance(node, ast.Call)
        and isinstance(node.func, ast.Name) and node.func.id == 'configure_runtime')
    child_branch = next(node.lineno for node in main.body if isinstance(node, ast.If)
        and isinstance(node.test, ast.Attribute) and node.test.attr == 'alns')
    assert configure_line < child_branch


def main():
    checks = {}
    for check in (equivalence, schedule_checks, injection_and_restore, invalid_events,
                  continuous_session, separate_quota, configuration_install):
        check()
        checks[check.__name__] = 'PASS'
    report = dict(status='PASS', checks=checks, actual_data_loaded=False,
                  real_route_evaluations=0, server_connections=0,
                  pinned_upstream_loop_equivalence_iterations=100)
    (HERE/'local_acceptance.json').write_text(json.dumps(report, indent=2)+'\n', encoding='utf-8')
    print(json.dumps(report))


if __name__ == '__main__': main()
