"""Artificial state tests for feedback, audit separation and continuous ALNS."""
import datetime as dt
import importlib.util
import json
import math
from pathlib import Path
import sys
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
from alns.Outcome import Outcome
import timed_search as timed
import profit_search as search
from feedback import MODES, apply_feedback, best_source, output_frontier
from timing_engine import Schedule, bind_session, iterate_scheduled


class Time:
    def __init__(self, t=0.): self.t = t
    def __call__(self): return self.t


class State:
    def __init__(self, value):
        self.value = float(value)
        self.routes, self.pending, self.fallback = ((100.-self.value,),), (), None
    def objective(self): return self.value


class Cache:
    def __init__(self): self.clears = 0
    def cache_clear(self): self.clears += 1


class Task:
    role = 'train'
    model = SimpleNamespace(price=1.)
    ins = dict(nodes=[[0, 0, 0, 100.]])
    def __init__(self): self.audits = []
    def evaluate(self, routes, *, audit=False):
        value = float(routes[0][0])
        if audit: self.audits.append(value)
        return dict(net_benefit_U=value, independently_audited=audit)
    def initial(self): return ((10,),)
    def identity(self): return dict(artificial=True)


def event(value, elapsed, component=None):
    result = dict(routes=[[value]], elapsed_s=elapsed, iteration=-1,
                  score=dict(net_benefit_U=value, independently_audited=True))
    if component:
        result.update(component=component, cause='ECONOMIC_'+component)
    return result


def feedback_references():
    for mode in MODES:
        best, current = State(90), State(92)
        new_best, new_current, receipt = apply_feedback(best, current, event(20, 29.2), 100, mode)
        assert best.value == 90 and current.value == 92
        assert (new_best is best) == (mode == 'ARCHIVE_ONLY')
        assert (new_current is current) == (mode != 'RESET_BOTH')
        assert receipt['before_best_U'] == 10 and receipt['before_current_U'] == 8
        if mode == 'RESET_BOTH': assert new_best is new_current
        same_best, same_current, unchanged = apply_feedback(new_best, new_current, None, 100, mode)
        assert same_best is new_best and same_current is new_current and not unchanged['injected']
        best = current = State(90)
        after_best, after_current, _ = apply_feedback(best, current, event(20, 29.2), 100, mode)
        assert best.value == 90  # original alias is never mutated
        if mode == 'BEST_ONLY': assert after_best is not after_current and after_current is current


def best_only_reward():
    results = []
    for mode in ('ARCHIVE_ONLY', 'BEST_ONLY'):
        best, current, _ = apply_feedback(State(90), State(92), event(20, 29.2), 100, mode)
        engine = ALNS(np.random.default_rng(71))
        accept = SimulatedAnnealing(5., .01, .98)
        candidate = State(85)
        _, _, outcome = engine._eval_cand(accept, best, current, candidate)
        select = RouletteWheel([25, 5, 1, 0], .8, 1, 1)
        select.update(candidate, 0, 0, outcome)
        results.append((outcome, accept._temperature, engine._rng.bit_generator.state,
                        select.destroy_weights[0]))
    assert results[0][0] == Outcome.BEST and results[1][0] == Outcome.BETTER
    assert results[0][1:3] == results[1][1:3]
    assert results[0][3] > results[1][3]


def archive_frontier():
    native = [event(10, 0), event(15, 31)]
    economic = [event(20, 29.2, 'native')]
    assert best_source(native, economic) is economic[0]
    assert [e['score']['net_benefit_U'] for e in output_frontier(native, economic)] == [10, 20]
    native.append(event(25, 57))
    assert best_source(native, economic) is native[-1]
    assert [e['score']['net_benefit_U'] for e in output_frontier(native, economic)] == [10, 20, 25]
    for bad in (event(30, 60.1), dict(event(30, 58), score=dict(net_benefit_U=30, independently_audited=False))):
        try: output_frontier(native, [bad])
        except ValueError: pass
        else: raise AssertionError('Invalid archive accepted')


def continuous_sessions():
    for mode in MODES:
        now, task, holder, cache = Time(), Task(), {}, Cache()
        quota = SimpleNamespace(mode='alns', strict_cap=math.inf)
        calls, closed, returned, temperatures, rng_ids = [], [], [], [], []
        old_clock, old_iterate = timed.SearchClock, ALNS.iterate
        def pipeline(task, routes, value, *args, **kwargs):
            assert quota.mode == 'economic'
            calls.append((value, kwargs['window_start'], kwargs['deadline'], id(kwargs['state'])))
            kwargs['state']['calls'] += 1
            now.t += .1
            return dict(history=[event(20 if len(calls)==1 else 21, now.t, 'native')], late=False)
        def artificial_search(task, *, seconds, iterations, seed):
            task.initial()
            engine = ALNS(np.random.default_rng(seed))
            steps = [0]
            def destroy(state, rng):
                rng_ids.append(id(rng)); steps[0] += 1
                now.t = (29.1, 31., 58.1, 60.1)[steps[0]-1]
                if steps[0] == 2:
                    task.evaluate(((15,),))
                    return State(85)
                return state
            engine.add_destroy_operator(destroy)
            engine.add_repair_operator(lambda state, rng: state)
            select = RouletteWheel([25, 5, 1, 0], .8, 1, 1)
            accept = SimulatedAnnealing(5., .01, .98)
            def stop(*args):
                temperatures.append(accept._temperature)
                return now.t >= 60.
            result = engine.iterate(State(90), select, accept, stop)
            returned.append(100.-result.best_state.objective())
            return dict(iterations=steps[0])
        with patch.object(search, 'alns_search', artificial_search), \
             patch.object(timed, 'single_cpu_guard', lambda: [0]), \
             patch.object(timed, 'require_operation', lambda *a: None):
            with bind_session(task, holder, timed=timed, search=search, alns_class=ALNS,
                statistics_type=Statistics, result_type=Result, pipeline=pipeline,
                create_state=lambda: dict(calls=0), recipe='FULL', feedback_mode=mode,
                quota=quota, cached=cache, origin=0., origin_utc=dt.datetime.now(dt.timezone.utc),
                enter_closing=lambda: closed.append(True), now=now):
                result = timed.classical_search(task, 'alns', seconds=60., iterations=1000, seed=77)
        assert result['failure'] is None, result['failure']
        assert returned == [15. if mode == 'ARCHIVE_ONLY' else 21.]
        assert result['final']['net_benefit_U'] == 21.
        assert [e['score']['net_benefit_U'] for e in holder['alns_native_history']] == [10., 15.]
        assert 15. in task.audits  # economic archive U20 did not raise the ALNS offer threshold
        assert [e['score']['net_benefit_U'] for e in result['history']] == [10., 20., 21.]
        assert calls[0][:3] == (10., 29., 30.) and calls[1][:3] == (20., 58., 59.)
        assert calls[0][3] == calls[1][3]
        assert cache.clears == 2 and holder['schedule'].state['calls'] == 2
        assert len(set(rng_ids)) == 1 and all(b <= a for a, b in zip(temperatures, temperatures[1:]))
        assert closed == [True] and timed.SearchClock is old_clock and ALNS.iterate is old_iterate


def skipped_and_failure():
    for mode in MODES:
        now, task, cache = Time(), Task(), Cache()
        clock = timed.SearchClock(task, 60., now=now)
        clock.offer(((10,),), 0)
        quota = SimpleNamespace(mode='alns', strict_cap=math.inf)
        original = task.evaluate
        def broken(*args, **kwargs):
            quota.strict_cap = 5
            raise RuntimeError('artificial pipeline error')
        schedule = Schedule(task, clock, broken, 'FULL', quota, cache, mode,
                            evaluate=original, state={}, now=now)
        now.t = 29.2
        try: schedule.boundary(State(90), State(92))
        except RuntimeError as error: assert str(error) == 'artificial pipeline error'
        else: raise AssertionError('Failure suppressed')
        assert quota.mode == 'alns' and quota.strict_cap == math.inf
        assert task.evaluate == original and cache.clears == 1
        now.t = 60.2
        schedule.boundary(State(90), State(92))
        assert schedule.records[-1]['status'] == 'MISSED_WINDOW'
        assert cache.clears == 1  # no economic segment was executed


def official_loop_equivalence():
    class EmptySchedule:
        def boundary(self, best, current): return best, current
        def close(self): pass
    def run(custom):
        engine = ALNS(np.random.default_rng(1234))
        for i in range(3):
            def destroy(state, rng, i=i): return State(state.value+float(rng.integers(-3, 4))+i)
            engine.add_destroy_operator(destroy, name=str(i))
        for i in range(2):
            def repair(state, rng, i=i): return State(state.value+float(rng.integers(-2, 3))-i)
            engine.add_repair_operator(repair, name=str(i))
        select, accept, count = RouletteWheel([25, 5, 1, 0], .8, 3, 2), SimulatedAnnealing(5., .01, .98), [0]
        def stop(*args): count[0] += 1; return count[0] > 100
        result = iterate_scheduled(engine, State(100), select, accept, stop, schedule=EmptySchedule(),
            statistics_type=Statistics, result_type=Result) if custom else engine.iterate(State(100), select, accept, stop)
        return (result.best_state.value, result.statistics.objectives.tolist(), select.destroy_weights.tolist(),
                select.repair_weights.tolist(), accept._temperature, engine._rng.bit_generator.state, count)
    assert run(False) == run(True)


def configuration_install():
    old = HERE.parents[1]/'autonomous_5h_20261115/long_tail_online'
    sys.path.append(str(old))
    spec = importlib.util.spec_from_file_location('feedback_config_under_test', HERE/'ejection_worker.py')
    module = importlib.util.module_from_spec(spec); spec.loader.exec_module(module)
    runtime = SimpleNamespace(**{name: {} for name in ('LIMITS', 'STAGES', 'CELL', 'POST', 'STATE_LIMIT')})
    plan = dict(limits={}, stage_limits={}, cell_limits={name: {} for name in ('ALNS', 'RESET_BOTH', 'SELECTED')},
                post_limits={}, state_limits={})
    installed = []
    with patch.dict(sys.modules, canonical_split_runtime=runtime), \
         patch.object(module.xtw_adapter, 'install', lambda value: installed.append(value)), \
         patch.object(Path, 'read_text', lambda *a, **k: '{"component":"FULL","feedback":"ARCHIVE_ONLY"}'):
        module.configure_runtime(plan)
    assert installed == [plan] and module.COMPONENT == 'FULL' and module.FEEDBACK == 'ARCHIVE_ONLY'
    assert module.worker.solve_tail is module.solve_timing and runtime.CELL == plan['cell_limits']


def main():
    checks = {}
    for check in (feedback_references, best_only_reward, archive_frontier, continuous_sessions,
                  skipped_and_failure, official_loop_equivalence, configuration_install):
        check(); checks[check.__name__] = 'PASS'
    result = dict(status='PASS', checks=checks, real_route_evaluations=0, server_connections=0,
                  actual_data_loaded=False, modes=list(MODES), upstream_equivalence_iterations=100)
    (HERE/'local_acceptance.json').write_text(json.dumps(result, indent=2)+'\n', encoding='utf-8')
    print(json.dumps(result))


if __name__ == '__main__': main()
