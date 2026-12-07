"""Frozen economic components with shared budgets across scheduled calls."""
from contextlib import contextmanager
from time import perf_counter

import candidate
import long_tail_exchange
import native_screen
import native_tail
import reinsertion


def create_state():
    return dict(native_prefixes=0,native_strict=0,long_requests=0,rr_requests=0,
                swap_requests=0,calls=0)


@contextmanager
def bind_attribute(owner,name,value):
    original=getattr(owner,name)
    setattr(owner,name,value)
    try:
        yield
    finally:
        setattr(owner,name,original)


@contextmanager
def shared_search(owner,name,used):
    original=getattr(owner,name)
    class Budgeted(original):
        def __init__(self,*args,**kwargs):
            super().__init__(*args,**kwargs)
            self.counts['route_requests']=used
    with bind_attribute(owner,name,Budgeted):
        yield


def run(task,routes,value,recipe,quota,cached,*,start,window_start,deadline,state=None,now=perf_counter):
    if recipe not in ('FULL','CORE','RR_RESERVE'):
        raise ValueError('Unknown economic recipe')
    if state is None:
        state=create_state()
    state['calls']+=1
    routes=tuple(map(tuple,routes))
    history,records=[],[]
    components=('native','long','rr','swap') if recipe in ('FULL','RR_RESERVE') else ('native','rr')
    late=False
    for component in components:
        entered=now()
        component_deadline=deadline-0.30 if recipe=='RR_RESERVE' and component=='long' else deadline
        if entered>=deadline:
            records.append(dict(component=component,status='SKIPPED_DEADLINE',started_s=entered-start,
                                deadline_s=deadline-start,component_deadline_s=component_deadline-start,gain_U=0,acceptances=0))
            continue
        before_value=value
        if component=='native':
            prefixes=500_000-state['native_prefixes']
            strict=400_000-state['native_strict']
            if prefixes<=0 or strict<=0:
                records.append(dict(component=component,status='SKIPPED_SHARED_BUDGET',component_deadline_s=component_deadline-start,gain_U=0,acceptances=0))
                continue
            before=quota.operations['strict_requests']
            previous_cap=quota.strict_cap
            try:
                with bind_attribute(native_tail,'PREFIX_CAP',prefixes), \
                     bind_attribute(native_tail,'STRICT_LIMIT',before+strict):
                    result=native_screen.native_polish(task,routes,value,'LABELLED',quota,cached,
                        start=start,deadline=deadline)
            finally:
                quota.strict_cap=previous_cap
                state['native_strict']+=quota.operations['strict_requests']-before
            state['native_prefixes']+=result['native'].get('native_prefixes',0)
        else:
            key=component+'_requests'
            used=state[key]
            if used>=180_000:
                records.append(dict(component=component,status='SKIPPED_SHARED_BUDGET',component_deadline_s=component_deadline-start,gain_U=0,acceptances=0))
                continue
            if component=='long':
                with shared_search(long_tail_exchange,'Search',used):
                    result=long_tail_exchange.polish(task,routes,value,start=start,deadline=component_deadline,now=now)
            elif component=='rr':
                with shared_search(reinsertion,'CompleteSearch',used):
                    result=reinsertion.polish(task,routes,value,0,start=start,deadline=deadline,expanded=True,now=now)
            else:
                with shared_search(candidate,'MoveSearch',used):
                    result=candidate.polish(task,routes,value,start=start,deadline=deadline,now=now)
            state[key]=result['counts'].get('route_requests',used)
            result['counts']['route_requests']=state[key]-used
        for original in result['history']:
            event=dict(original)
            if not event['score']['independently_audited'] or event['elapsed_s']>deadline-start:
                raise ValueError('Economic component emitted a late or unaudited state')
            event.update(component=component,gain_U=event['score']['net_benefit_U']-value)
            event.setdefault('ejected_chains',[])
            event.setdefault('source_route',())
            history.append(event)
            routes=tuple(map(tuple,event['routes']))
            value=event['score']['net_benefit_U']
        late=late or result.get('late',False)
        records.append(dict(component=component,status='COMPLETE',started_s=entered-start,
            finished_s=now()-start,deadline_s=deadline-start,component_deadline_s=component_deadline-start,gain_U=value-before_value,
            acceptances=len(result['history']),counts=result.get('counts',{}),
            native=result.get('native',{}),cuts=result.get('cuts',[]),
            exit=result.get('exit'),late=result.get('late',False)))
    return dict(history=history,records=records,state=dict(state),late=late,recipe=recipe,
                window_start_s=window_start-start,deadline_s=deadline-start,
                finished_s=now()-start,search_state_reset=True,
                per_call_round_limits=dict(native=8,long=2,rr=2,swap=2))
