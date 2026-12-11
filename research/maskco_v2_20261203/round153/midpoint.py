"""Run equal-budget economic and graph branches without replacing native MASKCO."""

import ast
from copy import copy
from functools import lru_cache
from pathlib import Path
from time import perf_counter
from types import SimpleNamespace

import v1_native
import v2_arms as base

WINDOW = .8
ACCEPTANCE = .025
GRAPH_RESERVE = .15
LABELS = {'economic':'MIDPOINT_ECONOMIC','graph':'MIDPOINT_GRAPH','economic_first':'MIDPOINT_ECONOMIC_FIRST'}


@lru_cache(maxsize=1)
def instrument(filename):
    text = Path(filename).read_text(encoding='utf-8')
    definition, = (node for node in ast.parse(text).body if isinstance(node,ast.FunctionDef) and node.name=='solve')
    source = ast.get_source_segment(text,definition)
    anchor = '    while seconds-clock.elapsed() > .004:\n        epoch_start = time.perf_counter()'
    update = '''    intervention_pending = True
    while seconds-clock.elapsed() > .004:
        if intervention_pending and clock.elapsed() >= _trigger:
            intervention_pending = False
            replacement = _intervene(clock, provider, epochs, int(total[0]))
            if replacement is not None:
                state = pack(replacement)
                best = state.copy()
        epoch_start = time.perf_counter()'''
    substitutions = {anchor:update,'    epochs = 0':'    epochs = _epoch',
                     'clock.elapsed()/seconds':'(_charged+clock.elapsed())/_full_budget'}
    for old,new in substitutions.items():
        if source.count(old)!=1:
            raise ValueError('Unexpected change in the frozen native loop')
        source=source.replace(old,new)
    return compile('\n'*(definition.lineno-1)+source,filename,'exec')


def graph_candidate(task,parent,exact,start,deadline):
    if perf_counter()>=deadline:
        return None
    first=base.first_layer(task,parent['routes'])
    order,certificate,_,_=base.second_layer('cached',first)
    if perf_counter()>=deadline:
        return None
    scored=exact(task,order)
    recorded=perf_counter()-start
    if scored['strict_U']<certificate-base.EPS:
        raise ValueError('The priced graph is below the economic certificate')
    return dict(routes=scored['routes'],U=scored['strict_U'],global_elapsed_s=recorded,origin='graph')


def branch(task,parent,exact,method,start,deadline):
    with base.core.operation_scope(task):
        if method=='graph':
            graph_parent=parent
            candidate=graph_candidate(task,parent,exact,start,deadline)
            accepted=(candidate is not None and candidate['global_elapsed_s']<=deadline-start
                      and candidate['U']>parent['U']+base.EPS)
            first=candidate if accepted else parent
            final,history,calls,late=base.call_tail(task,first,exact,start,deadline,base.proposals)
            return final,([candidate] if accepted else [])+history,candidate,graph_parent,calls,late

        pair_deadline=deadline-GRAPH_RESERVE if method=='economic_first' else deadline
        final,history,calls,late=base.call_tail(task,parent,exact,start,pair_deadline,base.proposals)
        if method=='economic':
            return final,history,None,None,calls,late
        graph_parent=final
        candidate=graph_candidate(task,final,exact,start,deadline)
        if (candidate is not None and candidate['global_elapsed_s']<=deadline-start
                and candidate['U']>final['U']+base.EPS):
            history.append(candidate)
            final=candidate
        return final,history,candidate,graph_parent,calls,late


def offer(clock,event,iteration,deadline,source):
    if perf_counter()>=deadline:
        return False
    seconds,name=clock.seconds,clock.candidate_source
    try:
        clock.seconds=deadline-clock.start
        clock.candidate_source=source
        return clock.offer(event['routes'],max(1,iteration))
    finally:
        clock.seconds,clock.candidate_source=seconds,name


def run(task,initial,seed,seconds,method,split,*,charged=0.,epoch=0):
    if task.role!='development' or task.fold!=0:
        raise ValueError('Expected an admitted development task')
    native=v1_native.prepare(task,initial)
    receipt={}

    def intervene(clock,provider,index,iteration):
        opened=perf_counter()
        accepted_by=min(clock.deadline,opened+WINDOW)
        price_by=accepted_by-ACCEPTANCE
        event=clock.events[-1]
        parent=dict(routes=tuple(map(tuple,event['routes'])),U=event['score']['net_benefit_U'],
                    global_elapsed_s=event['elapsed_s'])
        active=clock.task
        exact=base.exact_for(split,active,base.core.JitOptions(active))
        final,history,candidate,graph_parent,calls,late=branch(active,parent,exact,method,clock.start,price_by)
        selected=final['U']>parent['U']+base.EPS and offer(clock,final,iteration,accepted_by,LABELS[method])
        returned=final if selected else parent
        receipt.update(method=method,epoch=index,opened_s=opened-clock.start,deadline_s=accepted_by-clock.start,
                       pricing_deadline_s=price_by-clock.start,resumed_s=clock.elapsed(),forwards_before=provider.forward_calls,
                       parent=parent,history=history,candidate=candidate,graph_parent=graph_parent,returned=returned,
                       committed=selected,commit_s=clock.events[-1]['elapsed_s'] if selected else None,
                       economic_calls=calls,economic_late=late)
        return returned['routes'] if selected else None

    trigger=0. if charged else 45. if seconds==60 else 4.
    namespace=dict(vars(native.pool),_trigger=trigger,_intervene=intervene,_epoch=epoch,
                   _charged=charged,_full_budget=seconds+charged)
    exec(instrument(native.pool.__file__),namespace)
    variant=copy(native)
    variant.pool=SimpleNamespace(solve=namespace['solve'])
    variant.scope=native.access.Scope('round152-midpoint-development',frozenset({(0,task.role,task.ins['name'])}),
                                       frozenset({'initialize','infer','search'}))
    result=v1_native.run(task,initial,seed,seconds,variant)
    if not receipt:
        raise ValueError('Native reconstruction missed the intervention')
    receipt['forwards_after']=result['forwards']-receipt['forwards_before']
    return dict(result,midpoint=receipt)
