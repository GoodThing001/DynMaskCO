"""ALNS58 plus native LABELLED and bounded economic tail, with the no-native ALNS58 tail as confirmation control."""
import datetime as dt
import os
import sys
import time
import traceback
from pathlib import Path
from contextlib import ExitStack
from unittest.mock import patch
import native_screen
import pilot_worker as worker
import native_pipeline
import iter_candidate as control_pipeline
import xtw_adapter

configure_base=worker.configure_runtime
solve_neural_tail=worker.solve_tail


def classical_tail(task,cell,quota,bridge,meter,recorder,holder,*,timed,search,polish,origin,origin_utc):
    """Preserve the frozen ALNS origin; append the tail before closing audit."""
    old_clock,old_alns=timed.SearchClock,search.alns_search
    class Clock(old_clock):
        def __init__(self,*args,**kwargs):
            super().__init__(*args,**kwargs)
            self.start,self.utc=origin,origin_utc
            self.seconds,self.deadline=58.,origin+58.
            holder['clock']=self
        def finish(self,*args,**kwargs):
            if self.failure:
                raise RuntimeError('ALNS58 failed: '+str(self.failure))
            holder['tail']=worker.append_tail(self,holder['cached'],bridge,cell['arm'],polish=polish)
            recorder.progress(self.events,status='CORE_STOPPED',split_count=0,consumption=quota.snapshot())
            quota.phase='closing'
            return super().finish(*args,**kwargs)
    def bounded(task,**kwargs):
        remaining=origin+58-time.perf_counter()
        if remaining<=0:
            raise TimeoutError('ALNS58 initialization consumed search budget')
        kwargs['seconds']=remaining
        return old_alns(task,**kwargs)
    with patch.object(timed,'SearchClock',Clock),patch.object(search,'alns_search',bounded):
        return timed.classical_search(task,'alns',seconds=58,iterations=1000000,seed=cell['search_seed'])


def solve_alns_tail(cell,predictor,quota,out):
    from canonical_split_entry import meter_new,produce
    from canonical_split_runtime import cell_limits,recorder_type
    from ofs_accounting import instrument
    from profit_core import ProfitTask,EXTENSION_ROOT
    import timed_search as timed
    import profit_search as search
    from tail_kernel import polish
    from swap_split_core import solution_mileage
    meter=meter_new();bridge=worker.TailQuota(quota);holder={}
    before=quota.snapshot();result=error=recorder=None
    quota.begin(cell['id'],domain='online',limits=cell_limits(cell['arm']))
    try:
        sys.path.insert(0,str(EXTENSION_ROOT/'comparisons/static_coldchain/upstream/ALNS'))
        import alns
        from alns.accept import SimulatedAnnealing
        from alns.select import RouletteWheel
        recorder=recorder_type()(out/'cells'/cell['id'],cell)
        with ExitStack() as stack:
            origin=time.perf_counter()
            origin_utc=dt.datetime.now(dt.timezone.utc)
            task=ProfitTask(cell['case'],fold=cell['fold'],role=cell['role'])
            holder['cached']=instrument(task,bridge,meter,stack)
            result=classical_tail(task,cell,quota,bridge,meter,recorder,holder,
                                  timed=timed,search=search,polish=polish,origin=origin,origin_utc=origin_utc)
        eligible=[e for e in result['history'] if e['elapsed_s']<=30]
        result['anytime']['30']=dict(status='VALID' if eligible else 'NO_VALID_INCUMBENT',incumbent=eligible[-1] if eligible else None)
        if result['failure'] or not result['selected_incumbent_in_budget']:
            raise RuntimeError('ALNS tail incomplete')
        result.update(research_arm=cell['arm'],tail=holder['tail'],counts=dict(meter.count),
                      phase_seconds=dict(meter.seconds),split=dict(enabled=False,triggered=0))
        result['distance_decomposition']=solution_mileage(result['routes'],task.ins['distance'],result['final']['distance_km'])
        recorder.finish(result)
        recorder.progress(result['history'],status='FINISHED',split_count=0,consumption=quota.snapshot())
        return result
    except BaseException:
        error=traceback.format_exc()
        if recorder is not None:
            recorder.fail(error,holder['clock'].events if 'clock' in holder else [],split_count=0,consumption=quota.snapshot())
        raise
    finally:
        for key in ('cache_hit','cache_miss','strict_actual_computation_attempts','independent_computation_attempts'):
            quota.operations[key]+=bridge.operations[key]
        try:
            produce(out,'search',cell['id'],before,quota,meter,status='COMPLETE' if result is not None and not error else 'FAILED',history=holder['clock'].events if 'clock' in holder else None,error=error)
        finally:quota.end()


def configure_runtime(plan):
    import tail_kernel
    native_pipeline.configure_runtime(plan)
    worker.ARMS=tuple(plan['cell_limits'])
    original_polish=tail_kernel.polish
    def polish(task,routes,value,mode,quota,cached,*,start,deadline):
        if mode=='E0':
            quota.strict_cap=quota.operations['strict_requests']+800000
            addon=control_pipeline.polish(task,routes,value,start=start,deadline=deadline,iterative=False)
            result=dict(history=addon['history'],gain_U=sum(entry['gain_U'] for entry in addon['history']),
                        late=addon['late'],ejection=addon,elapsed_s=time.perf_counter()-start)
        else:
            result=original_polish(task,routes,value,'EJECTION',quota,cached,start=start,deadline=deadline)
        result['arm']=mode
        return result
    tail_kernel.polish=polish
    worker.solve_tail=solve_alns_tail


if __name__=='__main__':
    worker.WORKER_SECONDS=int(os.environ['ROUTE_WORKER_SECONDS'])
    worker.POST_SECONDS=int(os.environ['ROUTE_POST_SECONDS'])
    worker.configure_runtime=configure_runtime
    worker.main()
