"""CPU-only ALNS timing arms on the existing strict accounting and audit path."""
import datetime as dt
import json
import os
import sys
import time
import traceback
from functools import partial
from contextlib import ExitStack
from pathlib import Path

import pilot_worker as worker
import xtw_adapter
from timing_engine import bind_session
from state_feedback import ARMS

COMPONENT = None
SELECTED_VARIANT = None


class SessionQuota(worker.TailQuota):
    """A separate 15M ALNS pool inside the common cell request ticket."""
    def __init__(self, parent):
        super().__init__(parent)
        self.mode = 'alns'

    def route(self):
        if self.mode == 'alns' and self.operations['alns_strict_requests'] >= 15_000_000:
            self.parent.reject('ALNS strict request protection')
        super().route()
        self.operations[self.mode+'_strict_requests'] += 1


def solve_timing(cell, predictor, quota, out):
    from canonical_split_entry import meter_new, produce
    from canonical_split_runtime import cell_limits, recorder_type
    from ofs_accounting import instrument
    from profit_core import ProfitTask, EXTENSION_ROOT
    from swap_split_core import solution_mileage
    import profit_search as search
    import timed_search as timed
    import timing_pipeline
    feedback_mode = 'ALNS' if cell['arm']=='ALNS' else 'BEST_GLOBAL'
    policy = cell['policy']
    variant = cell['variant']
    recipe = 'RR_RESERVE' if variant=='RR_RESERVE' else 'FULL'
    intervention = 'REHEAT' if variant=='REHEAT' else 'STANDARD'

    sys.path.insert(0, str(EXTENSION_ROOT/'comparisons/static_coldchain/upstream/ALNS'))
    from alns import ALNS
    from alns.Statistics import Statistics
    from alns.Result import Result
    from alns.accept import SimulatedAnnealing
    from alns.select import RouletteWheel

    meter, bridge, holder = meter_new(), SessionQuota(quota), {}
    before = quota.snapshot()
    result = error = recorder = None
    quota.begin(cell['id'], domain='online', limits=cell_limits(cell['arm']))
    try:
        recorder = recorder_type()(out/'cells'/cell['id'], cell)
        with ExitStack() as stack:
            origin, origin_utc = time.perf_counter(), dt.datetime.now(dt.timezone.utc)
            task = ProfitTask(cell['case'], fold=cell['fold'], role=cell['role'])
            cached = instrument(task, bridge, meter, stack)
            if cell['arm'] in ('PREFILTER','SPLIT_PREFILTER'):
                import filtered_long_tail_exchange
                stack.enter_context(timing_pipeline.bind_attribute(timing_pipeline,'long_tail_exchange',filtered_long_tail_exchange))

            def closing():
                recorder.progress(holder['clock'].events, status='CORE_STOPPED',
                                  split_count=0, consumption=quota.snapshot())
                quota.phase, bridge.mode = 'closing', 'closing'

            with bind_session(task, holder, timed=timed, search=search, alns_class=ALNS,
                    statistics_type=Statistics, result_type=Result,
                    pipeline=(partial(__import__('route_split').run,meter=meter) if cell['arm']=='SPLIT_PREFILTER' else timing_pipeline.run), create_state=timing_pipeline.create_state,
                    recipe=recipe, feedback_mode=feedback_mode, quota=bridge, cached=cached,
                    origin=origin, origin_utc=origin_utc, enter_closing=closing, policy=policy, intervention=intervention):
                result = timed.classical_search(task, 'alns', seconds=60.,
                    iterations=1_000_000, seed=cell['search_seed'])
        if result['failure'] or not result['selected_incumbent_in_budget']:
            raise RuntimeError('Scheduled ALNS incomplete: '+str(result['failure']))
        schedule = holder['schedule']
        result.update(research_arm=cell['arm'], component=recipe, variant=variant,
                      feedback_mode=feedback_mode, timing_policy=policy,
                      alns_native_history=holder['alns_native_history'],
                      economic_events=holder['economic_events'],
                      economic_calls=schedule.records,
                      economic_usage=dict(schedule.state),
                      session_requests={k: bridge.operations[k] for k in
                          ('alns_strict_requests', 'economic_strict_requests', 'closing_strict_requests')},
                      counts=dict(meter.count), phase_seconds=dict(meter.seconds),
                      split=dict(enabled=False, triggered=0))
        eligible = [event for event in result['history'] if event['elapsed_s'] <= 30.]
        result['anytime']['30'] = dict(status='VALID' if eligible else 'NO_VALID_INCUMBENT',
                                      incumbent=eligible[-1] if eligible else None)
        result['distance_decomposition'] = solution_mileage(
            result['routes'], task.ins['distance'], result['final']['distance_km'])
        result['output_frontier']=list(result['history'])
        result['history']=list(result['history'])+list(schedule.source_events)+list(schedule.economic_events)
        recorder.finish(result)
        recorder.progress(result['history'], status='FINISHED', split_count=0,
                          consumption=quota.snapshot())
        return result
    except BaseException:
        error = traceback.format_exc()
        if recorder is not None:
            recorder.fail(error, holder['clock'].events if 'clock' in holder else [],
                          split_count=0, consumption=quota.snapshot())
        raise
    finally:
        for key in ('cache_hit', 'cache_miss', 'strict_actual_computation_attempts',
                    'independent_computation_attempts'):
            quota.operations[key] += bridge.operations[key]
        try:
            produce(out, 'search', cell['id'], before, quota, meter,
                    status='COMPLETE' if result is not None and error is None else 'FAILED',
                    history=holder['clock'].events if 'clock' in holder else None, error=error)
        finally:
            quota.end()


def configure_runtime(plan):
    global COMPONENT, SELECTED_VARIANT
    import canonical_split_runtime as runtime
    from timing_engine import WINDOWS
    COMPONENT, SELECTED_VARIANT = plan['selected_component'], plan.get('selected_variant')
    if COMPONENT != 'FULL':raise ValueError('Registered component required')
    if plan['timing_contract']['policy_windows'] != {k:[list(w) for w in v] for k,v in WINDOWS.items()}:
        raise ValueError('Runtime windows differ from the registered plan')
    for cell in plan['cells']:
        if cell['arm'] not in ('ALNS','REFERENCE','PREFILTER','SPLIT_PREFILTER') or cell['variant']!=cell['arm']:
            raise ValueError('Unregistered variant')
        if cell['policy'] != (None if cell['arm']=='ALNS' else 'SPLIT'):
            raise ValueError('Timing policy differs')
    worker.WORKER_SECONDS=plan['worker_s'];worker.POST_SECONDS=plan['post_s'];worker.CELL_OUTER=plan['cell_protection_s']
    xtw_adapter.install(plan)
    worker.ARMS = tuple(plan['cell_limits'])
    for attr, key in (('LIMITS', 'limits'), ('STAGES', 'stage_limits'),
                      ('CELL', 'cell_limits'), ('POST', 'post_limits'), ('STATE_LIMIT', 'state_limits')):
        getattr(runtime, attr).update(plan[key])
    worker.solve_tail = solve_timing


if __name__ == '__main__':
    worker.configure_runtime = configure_runtime
    worker.main()
