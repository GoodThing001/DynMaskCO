"""One audited 60-second clock for two parent searches, crossover and repair."""
import datetime as dt
from contextlib import ExitStack
from dataclasses import replace
import time
import traceback

import pilot_worker as worker
from pilot_worker import TailQuota, qualify
configure_base = worker.configure_runtime

ARMS=('OFS_C','BEST_REPAIR','MIX_REPAIR','OVERLAP_REPAIR','ALNS')
COMPOUND=ARMS[1:4]
EPS=1e-7


def budget(cells):
    limits={a:dict(core_strict=16_000_000 if a in COMPOUND else 15_000_000,
                   post_closing_strict=100, independent=18_000 if a in COMPOUND else 8_000,
                   forward_attempts=0 if a=='ALNS' else 15_000) for a in ARMS}
    states={a:410 if a in COMPOUND else 200 for a in ARMS}
    post={a:dict(post_closing_strict=100*n,independent=100*n,forward_attempts=0) for a,n in states.items()}
    stages=dict(load=dict(prep_strict=20_000,independent=1000,forward_attempts=2))
    for name,caps in (('online',limits),('post',post)):
        stages[name]={k:sum(caps[c['arm']].get(k,0) for c in cells) for k in worker.KEYS}
    totals={k:sum(x.get(k,0) for x in stages.values()) for k in worker.KEYS}
    totals['total']=sum(totals[k] for k in worker.KEYS[:-1])
    return dict(limits=totals,stage_limits=stages,cell_limits=limits,state_limits=states,post_limits=post)


def origin_reader(t0, now=time.perf_counter):
    first=True

    def clock():
        nonlocal first
        if first:
            first=False
            return t0
        return now()

    return clock


def append_state(clock, event, elapsed, cause):
    if elapsed>60 or not event['score']['independently_audited']:
        raise ValueError('invalid credited state')
    if event['score']['net_benefit_U'] <= clock.events[-1]['score']['net_benefit_U']+EPS:
        return False
    clock.events.append(dict(event,elapsed_s=elapsed,cause=cause,
        completed_at_utc=(clock.utc+dt.timedelta(seconds=elapsed)).isoformat()))
    return True


def solve_compound(cell, predictor, quota, out):
    from action_calibration_mechanism_v2 import Provider
    from c_search import frozen_bindings
    from canonical_split_entry import meter_new, produce
    from canonical_split_runtime import cell_limits, recorder_type
    from conflict import optimize
    from ofs_accounting import instrument
    from ofs_search import run_online_cell
    from profit_core import ProfitTask
    from swap_split_core import solution_mileage
    from tail_kernel import polish
    from two_parent_overlap import best_route_mix

    meter=meter_new()
    bridge=TailQuota(quota)
    before=quota.snapshot()
    quota.begin(cell['id'],domain='online',limits=cell_limits(cell['arm']))
    holder={}
    result=error=recorder=None
    try:
        rec=recorder_type()
        recorder=rec(out/'cells'/cell['id'],cell)
        bindings=frozen_bindings()

        class PrimedProvider(Provider):
            def sync(self):
                # The caller synchronizes immediately before choosing each origin.
                pass

        provider=PrimedProvider('B',predictor,quota,meter)
        with ExitStack() as stack:
            def parent_run(number, origin, cutoff, seed, instrumentation):
                recorder_child=rec(recorder.directory/f'parent_{number}',dict(cell,arm='OFS_C',search_seed=seed))
                def factory():
                    task=ProfitTask(cell['case'],fold=0,role='train')
                    holder['cached']=instrument(task,bridge,meter,instrumentation)
                    return task
                def capture(*args,**kwargs):
                    clock=bindings.clock_factory(*args,**kwargs)
                    holder[f'clock{number}']=clock
                    return clock
                parent=run_online_cell(factory,provider,'maskco_base',mode='OFS_C',
                    recorder=recorder_child,seconds=cutoff-origin,seed=seed,
                    snapshot_consumption=quota.snapshot,enter_closing=lambda:None,
                    bindings=replace(bindings,clock_factory=capture),now=origin_reader(origin))
                if parent['failure'] or not parent['selected_incumbent_in_budget']:
                    raise ValueError('parent did not produce a timely audited endpoint')
                return parent

            Provider.sync(provider)
            start=time.perf_counter()
            with ExitStack() as first_instrumentation:
                first=parent_run(1,start,start+39,cell['search_seed'],first_instrumentation)
            clock=holder['clock1']
            Provider.sync(provider)
            start2=time.perf_counter()
            second=parent_run(2,start2,start+55,cell['search_seed']+1_000_003,stack)
            if time.perf_counter()<start+55:
                raise RuntimeError('parent phase returned before its boundary')
            clock.task=task=holder['clock2'].task
            clock.seconds,clock.deadline=60.,start+60
            second_shift=start2-start
            for event in second['history']:
                append_state(clock,event,second_shift+event['elapsed_s'],'PARENT_2')
            parents=tuple(tuple(map(tuple,p['routes'])) for p in (first,second))
            parent_U=tuple(p['final']['net_benefit_U'] for p in (first,second))
            entry=clock.events[-1]
            routes=tuple(map(tuple,entry['routes']))
            value=entry['score']['net_benefit_U']
            phase=dict(parent_U=parent_U,parent_two_start_s=second_shift,mix_gain_U=0.,
                       fresh_gain_U=0.,mechanism={},fresh_routes=[])

            def offer(candidate,cause,expected=None):
                nonlocal routes,value
                if time.perf_counter()>=clock.deadline:
                    return 0.
                score=task.evaluate(candidate,audit=True)
                elapsed=time.perf_counter()-start
                if expected is not None and abs(score['net_benefit_U']-expected)>EPS:
                    raise ValueError('crossover cost mismatch')
                if elapsed>60:
                    clock.rejected_late+=1
                    return 0.
                if append_state(clock,dict(routes=candidate,score=score,iteration=-2),elapsed,cause):
                    old=value
                    routes,value=candidate,score['net_benefit_U']
                    return value-old
                return 0.

            if cell['arm']!='BEST_REPAIR' and time.perf_counter()<start+55.8:
                if cell['arm']=='OVERLAP_REPAIR':
                    base,base_U,fresh,phase['mechanism']=optimize(task,parents,deadline=start+55.8)
                else:
                    base,base_U,_=best_route_mix(*parents,lambda r:task.route(r).net_benefit)
                    fresh=base
                phase['mix_gain_U']=offer(base,'PARENT_MIX',base_U)
                if fresh!=base:
                    phase['fresh_gain_U']=offer(fresh,'FRESH_COVER')
                    if phase['fresh_gain_U']>EPS:
                        phase['fresh_routes']=sorted(set(fresh)-set(base))
            tail=polish(task,routes,value,'ORDERED',bridge,holder['cached'],start=start+55,deadline=clock.deadline)
            for event in tail['history']:
                append_state(clock,dict(event,iteration=-3),55+event['elapsed_s'],'REANCHOR')
            clock.rejected_late+=int(tail['late'])
            phase.update(tail=tail,retained_fresh=len(set(phase['fresh_routes']) & set(map(tuple,clock.events[-1]['routes']))))
            recorder.progress(clock.events,status='CORE_STOPPED',split_count=0,consumption=quota.snapshot())
            quota.phase='closing'
            candidate=clock.finish('B',first['iterations']+second['iterations'],task=task.identity(),
                                   research_arm=cell['arm'],blend=phase,auxiliary_audit_states=second['history'])
            eligible=[e for e in clock.events if e['elapsed_s']<=30]
            candidate['anytime']['30']=dict(status='VALID' if eligible else 'NO_VALID_INCUMBENT',
                                            incumbent=eligible[-1] if eligible else None)
            candidate['distance_decomposition']=solution_mileage(
                candidate['routes'],task.ins['distance'],candidate['final']['distance_km'])
            recorder.finish(candidate)
            recorder.progress(clock.events,status='FINISHED',split_count=0,consumption=quota.snapshot())
            result=candidate
        return result
    except BaseException:
        error=traceback.format_exc()
        if recorder is not None:
            first=holder.get('clock1')
            recorder.fail(error,first.events if first else [],split_count=0,consumption=quota.snapshot())
        raise
    finally:
        for key in ('cache_hit','cache_miss','strict_actual_computation_attempts','independent_computation_attempts'):
            quota.operations[key]+=bridge.operations[key]
        first=holder.get('clock1')
        try:
            produce(out,'search',cell['id'],before,quota,meter,status='COMPLETE' if result else 'FAILED',
                    history=first.events if first else None,error=error)
        finally:
            quota.end()


def configure_runtime(plan):
    worker.budget=budget
    configure_base(plan)
    from canonical_split_bindings import audit_cell
    import canonical_split_bindings as bindings

    def audit(cell,result,quota,out):
        if cell['arm'] in COMPOUND:
            result=dict(result,history=result['history']+result['auxiliary_audit_states'])
        return audit_cell(cell,result,quota,out)

    bindings.audit_cell=audit
    worker.solve_tail=solve_compound


if __name__=='__main__':
    worker.configure_runtime=configure_runtime
    worker.main()
