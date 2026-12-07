"""OFS-only post-C hook and frozen B loop; old dispersal J is never selected."""
import datetime as dt
import time
import traceback
from c_search import (AfterBAccept, OnlineOrigin, anchored_clock_factory,
                      frozen_bindings, frozen_bounds)
from ofs_core import ARMS, EPS, Window, bounded_offer, fixed_partition, refine


def bound_features(task):
    rows=task.ins['nodes'];model=task.model
    return dict(service={i:r[6] for i,r in enumerate(rows) if i},
        weight={i:model.price*model.rate*r[3] for i,r in enumerate(rows) if i},
        nominal={i:model.price*r[3] for i,r in enumerate(rows) if i},
        distance=task.ins['distance'],distance_price=task.c['money']['distance_U_per_km'],
        cold_price=model.cold,speed=task.c['routing']['speed_km_per_min'])


class JointHook:
    def __init__(self, mode, task, clock, recorder, *, expected,bounds,
                 snapshot_consumption,serialize_heatmap,now, c_factory=AfterBAccept):
        if mode not in ARMS[:4]:raise ValueError('OFS arm identity')
        self.mode,self.task,self.clock,self.recorder=mode,task,clock,recorder
        self.bounds,self.now,self.snapshot=bounds,now,snapshot_consumption
        self.c=c_factory('S_C',task,clock,recorder,expected=expected,bounds=bounds,distance=None,
            snapshot_consumption=snapshot_consumption,serialize_heatmap=serialize_heatmap,now=now)
        self.events=[];self.selected_orders=set();self.submitted=set()

    @property
    def triggered(self):return self.c.triggered

    def on_accept(self,routes,value,**kw):
        self.selected_orders.intersection_update(tuple(r) for r in routes)
        before=self.c.triggered
        routes,value=self.c.on_accept(routes,value,**kw)
        t_c=self.now()
        self.selected_orders.intersection_update(tuple(r) for r in routes)
        if self.c.triggered!=before+1:return routes,value
        if not 1<=self.c.triggered<=8:raise ValueError('OFS opportunity ordinal')
        record=self.c.events[-1]
        event=dict(ordinal=self.c.triggered,module=self.mode,t_C_s=t_c-self.clock.start,
            local_deadline_s=min(self.clock.deadline,t_c+.5)-self.clock.start,
            c_status=record['status'],input_routes=[list(r) for r in routes],invoked=False)
        self.events.append(event)
        if self.mode=='OFS_C' or record['status']!='COMPLETE' or t_c>=self.clock.deadline:
            reason='C_ONLY' if self.mode=='OFS_C' else 'C_TRUNCATED' if record['status']!='COMPLETE' else 'NO_INCREMENT_TIME'
            event.update(status=reason,elapsed_s=0.,overrun_s=0.)
            return routes,value
        try:
            pi=tuple(record['permutation'])
            event['c_actual_cuts']=fixed_partition(pi,routes)
            original={(r['i'],r['j']):r['U'] for r in record['work']['records']}
            event['invoked']=True
            routes,value=refine(self.mode,pi,routes,value,original,task=self.task,bounds=self.bounds,
                window=Window(t_c,self.clock.deadline,self.now),
                offer=lambda candidate,w:bounded_offer(self.clock,self.task,candidate,kw['iteration'],w),
                features_factory=lambda:bound_features(self.task),event=event,submitted=self.submitted)
            self.selected_orders.intersection_update(tuple(r) for r in routes)
            self.selected_orders.update(tuple(r) for r in event['final_new_orders'])
            return routes,value
        finally:
            begin=self.now()
            self.recorder.event(dict(origin='OFS_AFTER_C',**event))
            self.recorder.progress(self.clock.events,status=event.get('status','FAILED'),
                split_count=self.triggered,consumption=self.snapshot())
            event['log_s']=self.now()-begin
            event['elapsed_s']=self.now()-t_c
            event['overrun_s']=max(0.,self.now()-min(self.clock.deadline,t_c+.5))

    def summary(self):
        return dict(c=self.c.summary(),triggered=self.triggered,module=self.mode,events=self.events,
            final_new_orders=[list(r) for r in sorted(self.selected_orders)],extra_backbone_forwards=0)


def run_online_cell(task_factory,provider,variant,*,mode,recorder,snapshot_consumption,
                    enter_closing,seconds=60,iterations=1000000,seed,bindings=None,
                    now=time.perf_counter,expected=tuple(range(1,101)),bounds=None):
    if mode not in ARMS[:4]:raise ValueError('unregistered OFS neural arm')
    bindings=frozen_bindings() if bindings is None else bindings
    bindings.require_search();provider.sync()
    origin=OnlineOrigin(now(),dt.datetime.now(dt.timezone.utc),True)
    clock=None;hook=None;stats={};attempts=[];completed=0
    try:
        task=task_factory()
        if bounds is None:bounds=frozen_bounds(task)
        clock=anchored_clock_factory(bindings.clock_factory,origin)(task,seconds,sync=None)
        hook=JointHook(mode,task,clock,recorder,expected=expected,bounds=bounds,
            snapshot_consumption=snapshot_consumption,serialize_heatmap=bindings.serialize_heatmap,now=now)
        def persist(status):recorder.progress(clock.events,status=status,split_count=hook.triggered,consumption=snapshot_consumption())
        routes=clock.initialize();value=task.evaluate(routes)['net_benefit_U'];persist('INITIALIZED')
        rng=bindings.rng_factory(seed)
        try:
            for step in range(iterations):
                if clock.elapsed()>=seconds:break
                removed=bindings.sample_removed(rng,10)
                attempt=dict(iteration=step+1,removed=list(removed),started_s=clock.elapsed(),completed_s=None)
                attempts.append(attempt);source_routes=routes
                heatmap=provider.heatmap(task,routes,removed,variant,step)
                partial=bindings.remove_customers(routes,removed)
                candidate=bindings.repair(task,partial,removed,heatmap=heatmap,topk=8,regret=True,
                    deadline=clock.deadline,implementation='vectorized',stats=stats,fallback=False)
                score=task.evaluate(candidate)['net_benefit_U']
                if score>value+EPS and clock.offer(candidate,step+1):
                    routes,value=candidate,score;clock.events[-1]['cause']='B';persist('B_ACCEPTED')
                    routes,value=hook.on_accept(routes,value,source_routes=source_routes,
                        removed=removed,heatmap=heatmap,iteration=step+1)
                attempt.update(completed_s=clock.elapsed(),candidate_net_benefit_U=score,within_budget=clock.elapsed()<=seconds)
                if clock.elapsed()>=seconds:break
                completed+=1
        except bindings.budget_errors:
            pass
        enter_closing()
        result=clock.finish(provider.arm,completed,operator_counts=stats,task=task.identity(),attempts=attempts,
            removal_stream=dict(seed=seed,remove_count=10,policy='seeded masks; adaptive trajectories may diverge'))
        eligible=[e for e in clock.events if e['elapsed_s']<=30]
        result['anytime']['30']=dict(status='VALID' if eligible else 'NO_VALID_INCUMBENT',incumbent=eligible[-1] if eligible else None)
        result.update(split=hook.summary(),research_arm=mode,consumption=snapshot_consumption())
        from swap_split_core import solution_mileage
        result['distance_decomposition']=solution_mileage(result['routes'],task.ins['distance'],result['final']['distance_km'])
        recorder.finish(result);persist('FINISHED');return result
    except BaseException:
        error=traceback.format_exc()
        if clock is not None:clock.failure=error
        recorder.fail(error,clock.events if clock else [],split_count=hook.triggered if hook else 0,consumption=snapshot_consumption())
        raise
