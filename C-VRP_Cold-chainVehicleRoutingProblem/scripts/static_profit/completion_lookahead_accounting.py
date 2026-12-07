"""Amended request pools and durable subprocess accounting for completion repair."""
from collections import Counter
from contextlib import ExitStack
import datetime as dt
import json
import os
from pathlib import Path
import signal
import subprocess
import sys
import time
import traceback
from unittest.mock import patch

from contextual_removal_worker import Quota as BaseQuota, jsonl, read
from economic_shortlist_phaseB import save
from action_calibration_search import Meter

LIMITS = dict(core_strict=1200000000, post_closing_strict=4000000,
              independent=12000000, total=1216000000, cell_core_strict=30000000)
POOLS = ('core_strict', 'post_closing_strict', 'independent')


def write_state(path, value):
    path.write_text(json.dumps(value, ensure_ascii=False, indent=2, allow_nan=False), encoding='utf-8')


class Quota(BaseQuota):
    def __init__(self, ledger, *, limits=None, cells=None):
        super().__init__(ledger)
        self.limits = dict(LIMITS, **(limits or {}))
        self.cells = dict(cells or {})
        self.merged = set()
        self.operations = Counter()
        self.failure_context = None

    def reject(self, reason):
        if self.first_failure is None:
            self.first_failure = reason
            self.failure_context = dict(reason=reason, phase=self.phase,
                utc=dt.datetime.now(dt.timezone.utc).isoformat(), stack=traceback.format_stack())
        raise RuntimeError(reason)

    def _admit(self, pool, n):
        if n < 0: raise ValueError('negative request count')
        if pool == 'core_strict' and self.first_failure:
            raise RuntimeError(self.first_failure)
        current = {'core_strict': self.core, 'post_closing_strict': self.post_requests,
                   'independent': self.independent}
        if current[pool] + n > self.limits[pool]: self.reject(pool + ' pool exhausted')
        if sum(current.values()) + n > self.limits['total']: self.reject('total request pool exhausted')
        if pool == 'core_strict' and self.cell_active:
            if self.cell_requests + n > self.limits['cell_core_strict']:
                self.reject('logical cell online strict request cap')

    def route(self, n=1):
        pool = 'post_closing_strict' if self.phase in ('closing', 'post') else 'core_strict'
        self._admit(pool, n)
        if pool == 'core_strict':
            self.core += n
            if self.cell_active:
                self.cell_requests += n
                self.cells[self.cell_id] = self.cell_requests
        else: self.post_requests += n

    def independent_route(self, n=1):
        self._admit('independent', n)
        self.independent += n

    def check_total(self):
        for key, value in zip(POOLS, (self.core, self.post_requests, self.independent)):
            if value > self.limits[key]: self.reject(key + ' pool exhausted')
        if self.core + self.post_requests + self.independent > self.limits['total']:
            self.reject('total request pool exhausted')

    def begin_cell(self, cid):
        super().begin_cell(cid)
        self.cell_requests = self.cells.get(cid, 0)

    def snapshot(self):
        return dict(super().snapshot(), cell_core_strict=self.cell_requests,
                    logical_cells=dict(self.cells), operations=dict(self.operations),
                    failure_context=self.failure_context, merged_children=sorted(self.merged))

    def remaining(self):
        return {key: self.limits[key] - value for key, value in
                zip((*POOLS, 'total'), (self.core, self.post_requests, self.independent,
                                      self.core + self.post_requests + self.independent))}

    def child_request(self, cid):
        self.check_total()
        return dict(limits=dict(self.remaining(), cell_core_strict=self.limits['cell_core_strict']),
                    prior_cell_core=self.cells.get(cid, 0))

    def merge_child(self, token, usage):
        if token in self.merged: raise ValueError('child usage already merged: ' + token)
        values = [usage[k] for k in POOLS]
        if any(not isinstance(v, int) or v < 0 for v in values) or sum(values) != usage['total']:
            raise ValueError('invalid child ledger')
        self.core += values[0]; self.post_requests += values[1]; self.independent += values[2]
        self.cells[token] = usage['logical_cells'][token]
        self.operations.update(usage.get('operations', {}))
        self.merged.add(token)
        self.check_total()


def instrument(task, quota, meter, stack):
    import profit_core as core
    cached, direct, evaluate, audit = task.route, task.model.route, task.evaluate, core.independent_audit
    task.last_evaluation = None
    def route(r, *a, **kw):
        quota.route(); meter.count['route_requests'] += 1; before = cached.cache_info().misses
        try:
            with meter.timing('route_oracle_inclusive_s'): result = cached(r, *a, **kw)
        finally:
            key = 'cache_miss' if cached.cache_info().misses > before else 'cache_hit'
            meter.count[key] += 1; quota.operations[key] += 1
        return result
    def direct_route(*a, **kw):
        quota.route(); meter.count['direct_model_requests'] += 1
        quota.operations['strict_actual_computation_attempts'] += 1
        with meter.timing('direct_model_s'): return direct(*a, **kw)
    def evaluation(r, *, audit=False):
        with meter.timing('evaluation_with_audit_s' if audit else 'evaluation_s'):
            result = evaluate(r, audit=audit)
        task.last_evaluation = result
        return result
    def independent(model, scores, *a, **kw):
        quota.independent_route(len(scores)); meter.count['online_independent_routes'] += len(scores)
        quota.operations['independent_computation_attempts'] += len(scores)
        with meter.timing('online_independent_audit_s'): return audit(model, scores, *a, **kw)
    stack.enter_context(patch.object(task, 'route', route))
    stack.enter_context(patch.object(task.model, 'route', direct_route))
    stack.enter_context(patch.object(task, 'evaluate', evaluation))
    stack.enter_context(patch.object(core, 'independent_audit', independent))
    return cached


def persist_child(out, cell, quota, clock, meter, *, status, error=None, raw_error=None):
    state = dict(status=status, cell=cell, utc=dt.datetime.now(dt.timezone.utc).isoformat(),
        phase=quota.phase, quota=quota.snapshot(), counts=dict(meter.count),
        phase_seconds=dict(meter.seconds), error=error, raw_error=raw_error,
        history=clock.events if clock else [],
        incumbent=(clock.events[-1] if clock and clock.events else None),
        clock_failure=clock.failure if clock else None,
        elapsed_s=clock.elapsed() if clock else None)
    write_state(out/'diagnostics'/(cell['id']+'_child_state.json'), state)
    jsonl(out/'diagnostics'/(cell['id']+'_child_events.jsonl'), state)
    return state


def solve_classical(cell, quota, out):
    from profit_core import ProfitTask
    import timed_search as timed
    import profit_search as search
    task = ProfitTask(cell['case'], fold=0, role='train')
    meter = Meter(); quota.begin_cell(cell['id']); holder = {}; original_error = {}
    old_clock, old_search = timed.SearchClock, search.alns_search
    def capture_search(*a, **kw):
        try: return old_search(*a, **kw)
        except BaseException as exc:
            original_error.update(error=type(exc).__name__+': '+str(exc), raw_error=traceback.format_exc())
            persist_child(out, cell, quota, holder.get('clock'), meter, status='CORE_EXCEPTION', **original_error)
            raise
    with ExitStack() as stack:
        cached = instrument(task, quota, meter, stack)
        class Clock(old_clock):
            def __init__(self, *a, **kw):
                super().__init__(*a, **kw); holder['clock'] = self
            def finish(self, *a, **kw):
                persist_child(out, cell, quota, self, meter, status='CORE_STOPPED', **original_error)
                quota.phase = 'closing'
                try: return super().finish(*a, **kw)
                except BaseException as exc:
                    persist_child(out, cell, quota, self, meter, status='CLOSING_EXCEPTION',
                        error=original_error.get('error') or type(exc).__name__+': '+str(exc),
                        raw_error=(original_error.get('raw_error', '')+'\nClosing:\n'+traceback.format_exc()))
                    raise
        stack.enter_context(patch.object(timed, 'SearchClock', Clock))
        stack.enter_context(patch.object(search, 'alns_search', capture_search))
        try:
            result = timed.classical_search(task, 'alns', seconds=60, iterations=1000000, seed=cell['seed'])
            result.update(cell, counts=dict(meter.count), phase_seconds=dict(meter.seconds),
                          cache_info=cached.cache_info()._asdict(), quota=quota.snapshot())
            if result['failure'] or not result['selected_incumbent_in_budget']:
                raise RuntimeError('failed ALNS unit '+cell['id']+': '+str(result['failure']))
            persist_child(out, cell, quota, holder.get('clock'), meter, status='COMPLETE')
            quota.end_cell()
            return result
        except BaseException as exc:
            persist_child(out, cell, quota, holder.get('clock'), meter, status='FAILED',
                error=original_error.get('error') or type(exc).__name__+': '+str(exc),
                raw_error=original_error.get('raw_error') or traceback.format_exc())
            raise


class ParentStop(Exception): pass


def child_main(request, out, *, regression=False):
    allocation = request['allocation']; cell = request['cell']
    quota = Quota({}, limits=allocation['limits'], cells={cell['id']: allocation['prior_cell_core']})
    def stopped(*_): raise ParentStop('parent outer protection requested bounded exit')
    if hasattr(signal, 'SIGTERM'): signal.signal(signal.SIGTERM, stopped)
    try:
        if regression:
            result = regression_search(request, quota, out)
        else: result = solve_classical(cell, quota, out)
        result['child_usage'] = quota.snapshot()
        save(out/'cells'/(cell['id']+'.json'), result)
    except BaseException:
        state = out/'diagnostics'/(cell['id']+'_child_state.json')
        previous = read(state) if state.exists() else dict(history=[], incumbent=None)
        previous.update(status='FAILED', quota=quota.snapshot(), phase=quota.phase,
            utc=dt.datetime.now(dt.timezone.utc).isoformat(), exit_status=1,
            outer_error=traceback.format_exc())
        write_state(state, previous)
        raise
    finally:
        save(out/'diagnostics'/(cell['id']+'_usage.json'), dict(quota=quota.snapshot(),
             utc=dt.datetime.now(dt.timezone.utc).isoformat(), complete=True))


def launch_child(cell, quota, out, env, worker, *, regression=None, timeout=70, outer=75):
    request = dict(cell=cell, allocation=quota.child_request(cell['id']))
    if regression is not None: request['regression'] = regression
    path = out/(cell['id']+'_request.json'); save(path, request)
    args = [sys.executable, '-B', str(worker), '--alns', str(path), '--out', str(out)]
    if regression is not None: args.append('--regression-child')
    started = time.monotonic(); process = None; outer_error = None
    try:
        with (out/(cell['id']+'_child.log')).open('xb') as stream:
            process = subprocess.Popen(args, env=env, stdout=stream, stderr=subprocess.STDOUT)
            try: code = process.wait(timeout=timeout)
            except BaseException as exc:
                outer_error = type(exc).__name__+': '+str(exc)
                process.terminate()
                try: process.wait(timeout=max(.001, min(3, outer-(time.monotonic()-started)-.5)))
                except subprocess.TimeoutExpired: process.kill(); process.wait()
                code = process.returncode
    finally:
        usage_path = out/'diagnostics'/(cell['id']+'_usage.json')
        if usage_path.exists():
            usage = read(usage_path)['quota']; quota.merge_child(cell['id'], usage)
            save(out/'diagnostics'/(cell['id']+'_merged.json'), dict(token=cell['id'],
                 usage=usage, parent=quota.snapshot(), exit_status=process.returncode if process else None))
        else:
            save(out/'diagnostics'/(cell['id']+'_unknown_usage.json'), dict(status='UNKNOWN_STOP',
                 allocation=request['allocation'], error=outer_error))
            raise RuntimeError('child usage unknown; no further cells allowed')
    if outer_error or code:
        raise RuntimeError('ALNS child failed '+cell['id']+': '+str(outer_error or code))
    return read(out/'cells'/(cell['id']+'.json'))


def regression_search(request, quota, out):
    """No-data exercise of the actual clock, recorder, scope and child lifecycle."""
    from functools import lru_cache
    from types import SimpleNamespace
    from experiment_scope import require_case, require_operation
    import profit_core as core
    import profit_search as search
    cell = request['cell']; require_case('r101', 0, 'train'); require_operation('search')
    mode = request['regression']
    class Task:
        role = 'train'
        def __init__(self, *a, **kw):
            require_case('r101', 0, 'train')
            self.model = SimpleNamespace(route=lambda r: SimpleNamespace(net_benefit=1))
            self.route = lru_cache(maxsize=8)(lambda r: self.model.route(r))
        def initial(self): return ((1,),)
        def evaluate(self, routes, *, audit=False):
            scores = [self.route(tuple(r)) for r in routes]
            if audit: core.independent_audit(self.model, scores, True)
            return dict(net_benefit_U=1, independently_audited=audit)
        def identity(self): return dict(data_free_fixture=True)
    def fixture_search(task, **kwargs):
        task.initial(); task.evaluate(((1,),))
        if mode == 'cap': quota.route(quota.limits['core_strict'])
        elif mode == 'cell': quota.route(quota.limits['cell_core_strict'])
        elif mode == 'exception': raise ValueError('data-free child exception')
        elif mode == 'parent':
            save(out/'diagnostics'/(cell['id']+'_ready.json'), dict(ready=True))
            while True: time.sleep(.05)
        elif mode != 'normal': raise ValueError(mode)
        return dict(iterations=1)
    with patch.object(core, 'ProfitTask', Task), patch.object(search, 'alns_search', fixture_search), \
         patch.object(core, 'independent_audit', lambda *a, **kw: 1):
        return solve_classical(cell, quota, out)
