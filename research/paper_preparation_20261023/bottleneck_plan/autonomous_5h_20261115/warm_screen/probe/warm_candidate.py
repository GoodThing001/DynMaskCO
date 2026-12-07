"""Audited short ALNS refinement followed by route reinsertion and SWAP*."""
from contextlib import ExitStack
from collections import Counter
import datetime as dt
from time import perf_counter
from unittest.mock import patch

import reinsertion
import swap_economic


class WarmStop(Exception):
    pass


def warm_alns(task,routes,value,*,start,deadline,now=perf_counter,iterations=100):
    warm_deadline=min(deadline,now()+2)
    history=[]
    holder={}
    requests=0
    result=None
    stop_reason=None
    began=now()
    # All first-use imports occur after the outer replay origin.
    import timed_search as timed
    import profit_search as search
    original_clock=timed.SearchClock
    original_search=search.alns_search
    original_route=task.route

    class Clock(original_clock):
        def __init__(self,*args,**kwargs):
            kwargs['now']=now
            super().__init__(*args,**kwargs)
            self.start=start
            self.utc=dt.datetime.now(dt.timezone.utc)-dt.timedelta(seconds=now()-start)
            self.deadline=warm_deadline
            self.seconds=warm_deadline-start
            holder['clock']=self

        def offer(self,routes,iteration):
            if len(self.events)>=33:
                raise WarmStop('WARM_STATE_LIMIT')
            return super().offer(routes,iteration)

    def route(*args,**kwargs):
        nonlocal requests
        if now()>=warm_deadline:
            raise WarmStop('TIME')
        if requests>=400_000:
            raise WarmStop('WARM_REQUEST_LIMIT')
        requests+=1
        return original_route(*args,**kwargs)

    def bounded_search(task,**kwargs):
        remaining=warm_deadline-.1-now()
        if remaining<=0:
            raise WarmStop('TIME')
        kwargs.update(seconds=remaining,iterations=min(100,iterations),seed=20261115)
        return original_search(task,**kwargs)

    if now()>=warm_deadline-.1:
        return dict(history=[],counts=dict(route_requests=0),cuts=[],exit='TIME',late=False,
                    seed=20261115,elapsed_s=now()-began)
    with ExitStack() as stack:
        stack.enter_context(patch.object(task,'initial',lambda:tuple(map(tuple,routes))))
        stack.enter_context(patch.object(task,'route',route))
        stack.enter_context(patch.object(timed,'SearchClock',Clock))
        stack.enter_context(patch.object(search,'alns_search',bounded_search))
        try:
            result=timed.classical_search(task,'alns',seconds=warm_deadline-start,
                                         iterations=min(100,iterations),seed=20261115)
        except WarmStop as exc:
            stop_reason=str(exc)
        # classical_search records ordinary engine failures in its return object.
        if result and result['failure']:
            if result['failure'].startswith('WarmStop:'):
                stop_reason=result['failure']
            else:
                raise RuntimeError('Warm ALNS failure: '+result['failure'])
    clock=holder.get('clock')
    if clock and clock.failure and not clock.failure.startswith('WarmStop:'):
        raise RuntimeError('Warm ALNS failure: '+clock.failure)
    previous=value
    for event in clock.events if clock else []:
        actual=event['score']['net_benefit_U']
        if (not event['score']['independently_audited']
                or start+event['elapsed_s']>warm_deadline):
            raise ValueError('Warm ALNS accepted a late or unaudited state')
        if actual>previous+1e-7:
            history.append(dict(event,gain_U=actual-previous,ejected_chains=[],source_route=[],
                                retained_after_cut=False,move='WARM_ALNS'))
            previous=actual
    return dict(history=history,counts=dict(route_requests=requests,iterations=result['iterations'] if result else None),
                cuts=[dict(reason=stop_reason)] if stop_reason else [],
                exit=stop_reason or 'COMPLETE',late=bool(clock and clock.rejected_late),
                seed=20261115,elapsed_s=now()-began,absolute_deadline_s=warm_deadline-start)


def polish(task,routes,value,*,start,deadline,warm):
    history=[]
    phases={}
    if warm:
        phases['warm']=warm_alns(task,routes,value,start=start,deadline=deadline)
        history.extend(phases['warm']['history'])
        if history:
            routes,value=history[-1]['routes'],history[-1]['score']['net_benefit_U']
    phases['reinsertion']=reinsertion.polish(task,tuple(map(tuple,routes)),value,0,
        start=start,deadline=deadline,expanded=True)
    history.extend(phases['reinsertion']['history'])
    if history:
        routes,value=history[-1]['routes'],history[-1]['score']['net_benefit_U']
    phases['swap']=swap_economic.polish(task,routes,value,start=start,
                                      deadline=min(deadline,perf_counter()+2))
    history.extend(phases['swap']['history'])
    counts=Counter()
    for phase in phases.values():
        counts['route_requests']+=phase['counts'].get('route_requests',0)
    return dict(history=history,counts=dict(counts),cuts=[c for p in phases.values() for c in p.get('cuts',[])],
                exit=phases['swap']['exit'],late=any(p['late'] for p in phases.values()),phases=phases)
