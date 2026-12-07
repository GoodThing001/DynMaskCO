"""Frozen operator bindings with RBS failure receipts."""
import datetime as dt
from contextlib import ExitStack
import gzip,math,os,signal,subprocess,sys,time,traceback
from pathlib import Path
from unittest.mock import patch
from canonical_split_runtime import *
def meter_new():
    from action_calibration_search import Meter
    meter = Meter()
    for key in ('route_requests', 'direct_model_requests', 'cache_hit', 'cache_miss',
                'online_independent_routes', 'independent_route_requests', 'forward_attempts', 'forward_completed', 'independent_route_recomputations','strict_actual_computation_attempts'):
        meter.count[key] = 0
    return meter

def solve_alns(request, out, quota):
    from profit_core import ProfitTask
    import timed_search as timed
    import profit_search as search
    from rbs_accounting import instrument
    from block_search import OnlineOrigin
    cell = request['cell']; meter = meter_new()
    recorder = recorder_type()(out / 'cells' / cell['id'], cell)
    holder = {}; result = None; error = None
    quota.begin(cell['id'], domain='online', limits=cell_limits('ALNS'))
    old_clock = timed.SearchClock; old_alns = search.alns_search
    try:
        sys.path.insert(0, str(Path(__file__).resolve().parents[2] / 'comparisons/static_coldchain/upstream/ALNS'))
        import alns
        from alns.accept import SimulatedAnnealing
        from alns.select import RouletteWheel
        origin = OnlineOrigin(time.perf_counter(), dt.datetime.now(dt.timezone.utc))
        task = ProfitTask(cell['case'], fold=cell['fold'], role=cell['role'])
        class Clock(old_clock):
            def __init__(self, *args, **kw):
                super().__init__(*args, **kw); self.start = origin.start; self.utc = origin.utc
                self.deadline = self.start + 60; holder['clock'] = self
            def finish(self, *args, **kw):
                recorder.progress(self.events, status='CORE_STOPPED', split_count=0, consumption=quota.snapshot())
                quota.phase = 'closing'; return super().finish(*args, **kw)
        def bounded_search(task, **kwargs):
            kwargs['seconds'] = max(.000001, origin.start + 60 - time.perf_counter())
            return old_alns(task, **kwargs)
        with ExitStack() as stack:
            instrument(task, quota, meter, stack)
            stack.enter_context(patch.object(timed, 'SearchClock', Clock))
            stack.enter_context(patch.object(search, 'alns_search', bounded_search))
            result = timed.classical_search(task, 'alns', seconds=60, iterations=1000000, seed=cell['search_seed'])
        eligible = [e for e in result['history'] if e['elapsed_s'] <= 30]
        result['anytime']['30'] = dict(status='VALID' if eligible else 'NO_VALID_INCUMBENT', incumbent=eligible[-1] if eligible else None)
        if result['failure'] or not result['selected_incumbent_in_budget']: raise RuntimeError('ALNS failed: ' + str(result['failure']))
        result.update(counts=dict(meter.count), phase_seconds=dict(meter.seconds), split=dict(enabled=False, triggered=0))
        from swap_split_core import solution_mileage
        result['distance_decomposition'] = solution_mileage(
            result['routes'], task.ins['distance'], result['final']['distance_km'])
        recorder.finish(result); recorder.progress(result['history'], status='FINISHED', split_count=0, consumption=quota.snapshot())
    except BaseException:
        error = traceback.format_exc()
        recorder.fail(error, holder['clock'].events if 'clock' in holder else [], split_count=0, consumption=quota.snapshot())
        raise
    finally:
        write(out / 'cells' / cell['id'] / 'receipt.json', dict(status='FAILED' if error else 'COMPLETE',cost=delta(quota.ticket_before,quota.snapshot()),counts=dict(meter.count),phase_seconds=dict(meter.seconds),history=holder['clock'].events if 'clock' in holder else [],error=error),new=True)

def launch_alns(cell, quota, out, plan):
    path = out / 'children' / (cell['id'] + '_request.json')
    write(path, dict(cell=cell, remaining=quota.remaining(),remaining_stages=quota.remaining_stages(),approved_limits=plan['limits']), new=True)
    env = dict(os.environ, JAX_PLATFORMS='cpu', CUDA_VISIBLE_DEVICES='', STATIC_PROFIT_SCOPE_FILE=plan['paths']['workspace'] + '/scope.json')
    begin = time.monotonic(); process = None; error = None
    try:
        with (path.parent / (cell['id'] + '.log')).open('xb') as log:
            process = subprocess.Popen([sys.executable, '-B', '-X','utf8',plan['worker_entry'], '--plan', plan['paths']['workspace']+'/execution.json', '--out', str(out), '--alns', str(path)],
                env=env, stdout=log, stderr=subprocess.STDOUT)
            try: code = process.wait(timeout=70)
            except BaseException as exc:
                error = type(exc).__name__ + ': ' + str(exc); process.terminate()
                try: process.wait(timeout=max(.001, min(3., 74.5 - (time.monotonic()-begin))))
                except subprocess.TimeoutExpired: process.kill(); process.wait()
                code = process.returncode
    finally:
        usage = path.parent / (cell['id'] + '_usage.json')
        if usage.exists():
            quota.merge(cell['id'], read(usage)['quota'])
            append(out/'receipts.jsonl',dict(kind='search',id=cell['id'],cost={k:read(usage)['quota'][k] for k in KEYS}))
            write(path.parent / (cell['id'] + '_merged.json'), dict(parent=quota.snapshot(), returncode=process.returncode if process else None), new=True)
        else:
            write(path.parent / (cell['id'] + '_unknown.json'), dict(status='UNKNOWN', error=error), new=True)
            raise RuntimeError('child consumption unknown: no further starts')
    if error or code: raise RuntimeError('ALNS child exit: ' + str(error or code))
    return read(out / 'cells' / cell['id'] / 'terminal.json.gz')

def audit_cell(cell, result, quota, out, *, source_attempt=None):
    from profit_core import ProfitTask
    from rbs_accounting import instrument
    from economic_shortlist_phaseA import independent_route
    meter = meter_new(); started = time.perf_counter(); before = quota.snapshot(); succeeded=False; error=None
    quota.begin('post_' + cell['id'], domain='post', limits=POST[cell['arm']])
    quota.phase = 'post'; states = []; maximum = 0.
    try:
        states = required_states(result)
        task = ProfitTask(cell['case'], fold=cell['fold'], role=cell['role'])
        from swap_split_core import solution_mileage
        if result['distance_decomposition'] != solution_mileage(
                result['routes'], task.ins['distance'], result['final']['distance_km']):
            raise ValueError('post directed mileage decomposition mismatch')
        class Independent:
            count = meter.count
            timing = meter.timing
            @staticmethod
            def request(_): quota.independent_route()
        with ExitStack() as stack:
            instrument(task, quota, meter, stack)
            with gzip.open(out / 'audit' / (cell['id'] + '.jsonl.gz'), 'xt', encoding='utf-8') as log:
                for si, state in enumerate(states):
                    amounts = []
                    if sorted(x for r in state['routes'] for x in r) != list(range(1,101)): raise ValueError('post coverage')
                    for ri, route in enumerate(state['routes']):
                        score = task.route(tuple(route))
                        if not score.feasible: raise ValueError('post infeasible route')
                        actual, error = independent_route(task, route, score, Independent(), log, dict(cell=cell['id'], state=si, route=ri))
                        amounts.append(actual); maximum = max(maximum, error)
                    sums = dict(net_benefit_U=math.fsum(v['net_benefit'] for v in amounts),
                        quality_loss_value_U=math.fsum(v['quality_loss_value'] for v in amounts),
                        distance_km=math.fsum(v['distance'] for v in amounts),
                        refrigeration_cost_U=math.fsum(v['refrigeration_cost'] for v in amounts))
                    for key, value in sums.items():
                        err = abs(value-state['score'][key]); maximum = max(maximum, err)
                        if err > 1e-7: raise ValueError('post state mismatch ' + key)
                    if len(amounts) != state['score']['used_vehicles']: raise ValueError('post vehicle mismatch')
        succeeded=True
    except BaseException:
        error=traceback.format_exc();raise
    finally:
        cost = delta(before, quota.snapshot()); quota.end()
        append(out / 'receipts.jsonl', dict(kind='post', id=cell['id'], cost=cost))
        write(out / 'audit' / (cell['id'] + '_receipt.json'), dict(status='COMPLETE' if succeeded else 'FAILED',error=error,cost=cost, counts=dict(meter.count),
            states=len(states), maximum_absolute_error=maximum, elapsed_s=time.perf_counter()-started,
            slot_id=cell['id'], source_attempt=source_attempt, audited_U=result['final']['net_benefit_U'] if succeeded else None), new=True)
    return dict(id=cell['id'], status='COMPLETE', audit_complete=True, credited_seconds=60,
                accepted_after_deadline=0, U=result['final']['net_benefit_U'])
