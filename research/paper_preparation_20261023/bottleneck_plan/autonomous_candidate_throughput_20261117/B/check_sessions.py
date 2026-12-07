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
plan=json.loads((HERE/'plan.json').read_text())
EXT=Path(plan['frozen_root'])/'C-VRP_Cold-chainVehicleRoutingProblem'
sys.path[:0]=[str(EXT/'comparisons/static_coldchain/upstream/ALNS'),str(EXT/'scripts/static_profit')]
from alns import ALNS
from alns.Result import Result
from alns.Statistics import Statistics
from alns.accept import SimulatedAnnealing
from alns.select import RouletteWheel
from alns.Outcome import Outcome
import timed_search as timed
import profit_search as search
from feedback import best_source, output_frontier
from state_feedback import ARMS as MODES, apply as apply_feedback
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
        for candidate in (None,7.,9.,20.):
            best,current=State(90),State(92)
            ev=None if candidate is None else event(candidate,0.)
            nb,nc,r=apply_feedback(best,current,ev,100,mode)
            injected=candidate is not None and candidate>(8. if mode=='CURRENT_LOCAL' else 10.)+1e-7
            assert r['injected']==injected
            assert (100-nc.value)==(candidate if injected else 8.)
            assert (100-nb.value)==(candidate if injected and candidate>10 else 10.)
            assert best.value==90 and current.value==92
        best=current=State(90)
        nb,nc,r=apply_feedback(best,current,event(20,0),100,mode)
        assert nb is nc and best.value==90


def local_source():
    for mode in MODES:
        now,task,cache=Time(),Task(),Cache()
        clock=timed.SearchClock(task,60.,now=now);clock.offer(((10,),),0)
        quota=SimpleNamespace(mode='alns',strict_cap=math.inf)
        seen=[]
        def pipeline(task,routes,value,*args,**kwargs):
            seen.append(value);now.t+=.1
            return dict(history=[event(value+1,now.t,'native')],late=False)
        schedule=Schedule(task,clock,pipeline,'FULL',quota,cache,mode,evaluate=task.evaluate,state={},now=now)
        now.t=29.2
        nb,nc=schedule.boundary(State(90),State(92))
        assert seen==([10.] if mode=='BEST_GLOBAL' else [8.])
        assert (100-nb.value)==(11. if mode=='BEST_GLOBAL' else 10.)
        assert (100-nc.value)==({'BEST_GLOBAL':11.,'CURRENT_GLOBAL':8.,'CURRENT_LOCAL':9.}[mode])
        frontier=output_frontier(clock.events,schedule.economic_events)
        assert frontier[-1]['score']['net_benefit_U']==(11. if mode=='BEST_GLOBAL' else 10.)
        assert cache.clears==1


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
        assert returned == [21.]
        assert result['final']['net_benefit_U'] == 21.
        assert [e['score']['net_benefit_U'] for e in holder['alns_native_history']] == [10., 15.]
        assert 15. in task.audits  # economic archive U20 did not raise the ALNS offer threshold
        assert [e['score']['net_benefit_U'] for e in result['history']] == [10., 20., 21.]
        assert calls[0][:3] == (10.,29.,30.)
        assert calls[1][1:3] == (58.,59.)
        assert calls[1][0] == holder['schedule'].records[1]['source_net_benefit_U']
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
        records=[];intervention='STANDARD'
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


def main():
    checks = {}
    for check in (feedback_references, local_source, archive_frontier, continuous_sessions,
                  skipped_and_failure, official_loop_equivalence):
        check(); checks[check.__name__] = 'PASS'
    result = dict(status='PASS', checks=checks, real_route_evaluations=0, server_connections=0,
                  actual_data_loaded=False, modes=list(MODES), upstream_equivalence_iterations=100)
    (HERE/'qualification/session_acceptance.json').write_text(json.dumps(result, indent=2)+'\n', encoding='utf-8')
    print(json.dumps(result))


if __name__ == '__main__': main()
