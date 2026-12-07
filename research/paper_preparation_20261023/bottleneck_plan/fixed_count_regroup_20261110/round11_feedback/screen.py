"""Paired shadow and feedback repair under the frozen single search clock."""
from contextlib import ExitStack
import datetime as dt
import time
import traceback

import pilot_worker as worker
from pilot_worker import TailQuota, qualify

ARMS=('OFS_C','SHADOW','FEEDBACK','ALNS')
EPS=1e-7
configure_base=worker.configure_runtime


def budget(cells):
    adaptive={'SHADOW','FEEDBACK'}
    online={a:dict(core_strict=15_800_000 if a in adaptive else 15_000_000,
                   post_closing_strict=100,independent=9600 if a in adaptive else 8000,
                   forward_attempts=0 if a=='ALNS' else 15000) for a in ARMS}
    states={a:216 if a in adaptive else 200 for a in ARMS}
    post={a:dict(post_closing_strict=100*n,independent=100*n,forward_attempts=0) for a,n in states.items()}
    stages=dict(load=dict(prep_strict=20000,independent=1000,forward_attempts=2))
    for stage,caps in (('online',online),('post',post)):
        stages[stage]={k:sum(caps[c['arm']].get(k,0) for c in cells) for k in worker.KEYS}
    limits={k:sum(s.get(k,0) for s in stages.values()) for k in worker.KEYS}
    limits['total']=sum(limits[k] for k in worker.KEYS[:-1])
    return dict(limits=limits,stage_limits=stages,cell_limits=online,state_limits=states,post_limits=post)


def archive_history(working, shadow):
    best=[]
    for event in sorted((*working,*shadow),key=lambda x:x['elapsed_s']):
        if not best or event['score']['net_benefit_U'] > best[-1]['score']['net_benefit_U']+EPS:
            best.append(event)
    return best


def repair_window(clock, routes, value, quota, cached, iteration, *, at, end, polish):
    started=clock.elapsed()
    result=polish(clock.task,routes,value,'ORDERED',quota,cached,
                  start=clock.start+at,deadline=clock.start+end)
    events=[]
    for event in result['history']:
        elapsed=at+event['elapsed_s']
        if elapsed>end or not event['score']['independently_audited']:
            raise ValueError('late or unaudited window event')
        events.append(dict(event,elapsed_s=elapsed,iteration=iteration,cause=f'REANCHOR_{at}',
            completed_at_utc=(clock.utc+dt.timedelta(seconds=elapsed)).isoformat()))
    clock.rejected_late+=int(result['late'])
    return dict(result,started_s=started,wall_s=clock.elapsed()-started,scheduled_start_s=at,deadline_s=end),events


def solve_feedback(cell,predictor,quota,out):
    from action_calibration_mechanism_v2 import Provider
    from c_search import OnlineOrigin,anchored_clock_factory,frozen_bindings,frozen_bounds
    from canonical_split_entry import meter_new,produce
    from canonical_split_runtime import cell_limits,recorder_type
    from ofs_accounting import instrument
    from ofs_search import JointHook
    from profit_core import ProfitTask
    from swap_split_core import solution_mileage
    from tail_kernel import polish

    meter=meter_new()
    bridge=TailQuota(quota)
    before=quota.snapshot()
    quota.begin(cell['id'],domain='online',limits=cell_limits(cell['arm']))
    result=error=recorder=clock=hook=None
    try:
        recorder=recorder_type()(out/'cells'/cell['id'],cell)
        provider=Provider('B',predictor,quota,meter)
        bindings=frozen_bindings()
        bindings.require_search()
        provider.sync()
        origin=OnlineOrigin(time.perf_counter(),dt.datetime.now(dt.timezone.utc),True)
        with ExitStack() as stack:
            task=ProfitTask(cell['case'],fold=0,role='train')
            cached=instrument(task,bridge,meter,stack)
            bounds=frozen_bounds(task)
            clock=anchored_clock_factory(bindings.clock_factory,origin)(task,60,sync=None)
            hook=JointHook('OFS_C',task,clock,recorder,expected=tuple(range(1,101)),bounds=bounds,
                           snapshot_consumption=quota.snapshot,serialize_heatmap=bindings.serialize_heatmap,
                           now=time.perf_counter)

            def persist(status):
                recorder.progress(clock.events,status=status,split_count=hook.triggered,consumption=quota.snapshot())

            routes=clock.initialize()
            value=task.evaluate(routes)['net_benefit_U']
            persist('INITIALIZED')
            rng=bindings.rng_factory(cell['search_seed'])
            stats,attempts,phases={},[],{}
            shadow=[]
            complete=0
            for step in range(1000000):
                elapsed=clock.elapsed()
                if elapsed>=25 and 'middle' not in phases:
                    phase,events=repair_window(clock,routes,value,bridge,cached,step,at=25,end=28,polish=polish)
                    phases['middle']=phase
                    if events and cell['arm']=='FEEDBACK':
                        clock.events.extend(events)
                        routes=tuple(map(tuple,events[-1]['routes']))
                        value=events[-1]['score']['net_benefit_U']
                    elif events:
                        shadow=events
                    recorder.event(dict(origin='FCR_WINDOW',phase='middle',details=phase))
                    persist('MIDDLE_FINISHED')
                if clock.elapsed()>=55:
                    break
                removed=bindings.sample_removed(rng,10)
                attempt=dict(iteration=step+1,removed=list(removed),started_s=clock.elapsed(),completed_s=None)
                attempts.append(attempt)
                source=routes
                try:
                    heatmap=provider.heatmap(task,routes,removed,'maskco_base',step)
                    partial=bindings.remove_customers(routes,removed)
                    candidate=bindings.repair(task,partial,removed,heatmap=heatmap,topk=8,regret=True,
                        deadline=clock.deadline,implementation='vectorized',stats=stats,fallback=False)
                    score=task.evaluate(candidate)['net_benefit_U']
                    if score>value+EPS and clock.offer(candidate,step+1):
                        routes,value=candidate,score
                        clock.events[-1]['cause']='B'
                        persist('B_ACCEPTED')
                        routes,value=hook.on_accept(routes,value,source_routes=source,
                                                    removed=removed,heatmap=heatmap,iteration=step+1)
                    attempt.update(completed_s=clock.elapsed(),candidate_net_benefit_U=score,within_budget=clock.elapsed()<=60)
                    if clock.elapsed()<60:
                        complete+=1
                except bindings.budget_errors:
                    break
            auxiliaries=[]
            if shadow:
                auxiliaries=[*clock.events,*shadow]
                clock.events[:]=archive_history(clock.events,shadow)
            entry=clock.events[-1]
            routes=tuple(map(tuple,entry['routes']))
            value=entry['score']['net_benefit_U']
            if clock.elapsed()>=55:
                phase,events=repair_window(clock,routes,value,bridge,cached,complete,at=55,end=60,polish=polish)
                phases['tail']=phase
                clock.events.extend(events)
                recorder.event(dict(origin='FCR_WINDOW',phase='tail',details=phase))
            persist('CORE_STOPPED')
            quota.phase='closing'
            candidate=clock.finish('B',complete,operator_counts=stats,task=task.identity(),attempts=attempts,
                removal_stream=dict(seed=cell['search_seed'],remove_count=10,policy='same ordered mask stream'),
                research_arm=cell['arm'],split=hook.summary(),phases=phases,auxiliary_audit_states=auxiliaries)
            eligible=[e for e in clock.events if e['elapsed_s']<=30]
            candidate['anytime']['30']=dict(status='VALID' if eligible else 'NO_VALID_INCUMBENT',
                                            incumbent=eligible[-1] if eligible else None)
            candidate['distance_decomposition']=solution_mileage(
                candidate['routes'],task.ins['distance'],candidate['final']['distance_km'])
            recorder.finish(candidate)
            persist('FINISHED')
            result=candidate
        return result
    except BaseException:
        error=traceback.format_exc()
        if recorder:
            recorder.fail(error,clock.events if clock else [],split_count=hook.triggered if hook else 0,
                          consumption=quota.snapshot())
        raise
    finally:
        for key in ('cache_hit','cache_miss','strict_actual_computation_attempts','independent_computation_attempts'):
            quota.operations[key]+=bridge.operations[key]
        try:
            produce(out,'search',cell['id'],before,quota,meter,status='COMPLETE' if result else 'FAILED',
                    history=clock.events if clock else None,error=error)
        finally:
            quota.end()


def configure_runtime(plan):
    worker.budget=budget
    configure_base(plan)
    from canonical_split_bindings import audit_cell
    import canonical_split_bindings as bindings

    def audit(cell,result,quota,out):
        if 'auxiliary_audit_states' in result:
            result=dict(result,history=result['history']+result['auxiliary_audit_states'])
        return audit_cell(cell,result,quota,out)

    bindings.audit_cell=audit
    worker.solve_tail=solve_feedback


if __name__=='__main__':
    worker.WORKER_SECONDS=2900
    worker.configure_runtime=configure_runtime
    worker.main()
