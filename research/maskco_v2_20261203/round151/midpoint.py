"""Add a single paid intervention inside an isolated copy of native MaskCO."""

from copy import copy
from functools import lru_cache
from pathlib import Path
from time import perf_counter
from types import SimpleNamespace
import ast

import v1_native
import v2_arms as base

WINDOW = .8
OFFER_RESERVE = .025
GRAPH_SOURCE = 'MIDPOINT_GRAPH'
ECONOMIC_SOURCE = 'MIDPOINT_ECONOMIC'


def trigger_s(seconds):
    return 45. if seconds == 60 else 4.


@lru_cache(maxsize=1)
def instrument(filename):
    source = Path(filename).read_text(encoding='utf-8')
    definition, = (node for node in ast.parse(source).body if isinstance(node,ast.FunctionDef) and node.name=='solve')
    source = ast.get_source_segment(source,definition)
    boundary = '    while seconds-clock.elapsed() > .004:\n        epoch_start = time.perf_counter()'
    if source.count(boundary) != 1:
        raise ValueError('Frozen V1 reconstruction loop has changed')
    amended = '''    intervention_pending = True
    while seconds-clock.elapsed() > .004:
        if intervention_pending and clock.elapsed() >= _trigger_s:
            intervention_pending = False
            replacement = _intervene(clock, provider, epochs, int(total[0]))
            if replacement is not None:
                state = pack(replacement)
                best = state.copy()
        epoch_start = time.perf_counter()'''
    return compile(source.replace(boundary, amended), filename, 'exec')


def admit(clock, result, iteration, deadline, source):
    if perf_counter() >= deadline:
        return False
    seconds, original = clock.seconds, clock.candidate_source
    try:
        clock.seconds = deadline-clock.start
        clock.candidate_source = source
        return clock.offer(result['routes'], iteration)
    finally:
        clock.seconds, clock.candidate_source = seconds, original


def run(task, initial, seed, seconds, method, prepared_split):
    if task.role!='development' or task.fold!=0:
        raise ValueError('This midpoint experiment accepts only the registered development tasks')
    native = v1_native.prepare(task, initial)
    receipt = {}

    def intervene(clock, provider, epoch, iteration):
        opened = perf_counter()
        deadline = min(clock.deadline,opened+WINDOW)
        search_stop = deadline-OFFER_RESERVE
        event = clock.events[-1]
        current_task = clock.task
        original = dict(routes=tuple(map(tuple,event['routes'])),U=event['score']['net_benefit_U'],
                        global_elapsed_s=event['elapsed_s'])
        exact = base.exact_for(prepared_split,current_task,base.core.JitOptions(current_task))
        candidate = None
        initial_tail = original
        branch_history = []
        with base.core.operation_scope(current_task):
            if method=='graph' and perf_counter()<search_stop:
                first = base.first_layer(current_task, original['routes'])
                order, lower, _, _ = base.second_layer('cached',first)
                if perf_counter()<search_stop:
                    checked = exact(current_task,order)
                    when = perf_counter()
                    candidate = dict(routes=checked['routes'],U=checked['strict_U'],
                                     global_elapsed_s=when-clock.start)
                    if candidate['U'] < lower-base.EPS:
                        raise ValueError('The strict split was below the economic graph certificate')
                    if when<=search_stop and candidate['U']>original['U']+base.EPS:
                        initial_tail=candidate
                        branch_history.append(dict(candidate,origin='graph'))
            final,accepted,calls,late = base.call_tail(current_task,initial_tail,exact,clock.start,
                                                       search_stop,base.proposals)
        branch_history.extend(accepted)
        committed = final['U']>original['U']+base.EPS and admit(
            clock,final,iteration,deadline,GRAPH_SOURCE if method=='graph' else ECONOMIC_SOURCE)
        returned = final if committed else original
        receipt.update(method=method,epoch=epoch,forwards_before=provider.forward_calls,
                       opened_s=opened-clock.start,deadline_s=deadline-clock.start,
                       pricing_deadline_s=search_stop-clock.start,resumed_s=clock.elapsed(),
                       parent=original,candidate=candidate,history=branch_history,returned=returned,
                       committed=committed,commit_s=clock.events[-1]['elapsed_s'] if committed else None,
                       economic_calls=calls,economic_late=late)
        return returned['routes'] if committed else None

    namespace = dict(vars(native.pool),_trigger_s=trigger_s(seconds),_intervene=intervene)
    exec(instrument(native.pool.__file__),namespace)
    variant = copy(native)
    variant.pool = SimpleNamespace(solve=namespace['solve'])
    # Checkpoint loading has already completed under the frozen training scope.
    variant.scope = native.access.Scope('round151-midpoint-development',
                                       frozenset({(task.fold,task.role,task.ins['name'])}),
                                       frozenset({'initialize','infer','search'}))
    result = v1_native.run(task,initial,seed,seconds,variant)
    if not receipt:
        raise ValueError('The native loop did not reach the registered midpoint')
    receipt['forwards_after'] = result['forwards']-receipt['forwards_before']
    return dict(result,midpoint=receipt)
