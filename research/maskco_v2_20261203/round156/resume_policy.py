"""Separate the protected incumbent from the native reconstruction's work fleet."""

import ast
from copy import copy
from functools import lru_cache
from pathlib import Path
from types import SimpleNamespace

import handoff
import v1_native


@lru_cache(maxsize=None)
def compiled_loop(filename):
    text = Path(filename).read_text(encoding='utf-8')
    definition, = (n for n in ast.parse(text).body if isinstance(n, ast.FunctionDef) and n.name=='solve')
    body = ast.get_source_segment(text, definition)
    edits = {
        '    state = pack(first)\n    best = state.copy()':
            '    state = pack(first if _work is None else _work)\n    best = pack(first)',
        '    epochs = 0': '    epochs = _epoch',
        'clock.elapsed()/seconds': '(_charged + clock.elapsed())/(_charged + seconds)',
        '    while seconds-clock.elapsed() > .004:\n        epoch_start = time.perf_counter()':
            '''    intervention_pending = True
    while seconds-clock.elapsed() > .004:
        if intervention_pending and clock.elapsed() >= _trigger:
            intervention_pending = False
            replacement = _intervene(clock, provider, epochs, int(total[0]))
            if replacement is not None:
                incumbent, working = replacement
                best = pack(incumbent)
                state = pack(working)
        epoch_start = time.perf_counter()''',
    }
    for old,new in edits.items():
        if body.count(old)!=1:
            raise ValueError('Frozen native work state or clock expression differs')
        body = body.replace(old,new)
    return compile('\n'*(definition.lineno-1)+body,filename,'exec')


def execute(task, initial, seed, seconds, native, *, work=None, charged=0., epoch=0,
            trigger=float('inf'), intervene=None):
    code = compiled_loop(native.pool.__file__)
    scope = dict(vars(native.pool), _work=work, _charged=charged, _epoch=epoch,
                 _trigger=trigger, _intervene=intervene)
    exec(code,scope)
    variant = copy(native)
    variant.pool = SimpleNamespace(solve=scope['solve'])
    return v1_native.run(task,initial,seed,seconds,variant)


def live(task,initial,seed,seconds,method,split,native,graph=None,*,recipe):
    record = {}

    def effect(clock,provider,epoch,iteration):
        record.update(handoff.intervene(clock,iteration,method,split,graph),
                      epoch=epoch,forwards_before=provider.forward_calls)
        if not record['committed']:
            return None
        best = record['returned']['routes']
        keep = recipe=='keep_economic_work' and record['graph_accepted']
        working = record['graph_parent']['routes'] if keep else best
        record['working_routes'] = working
        record['retained_economic_work'] = keep
        return best, working

    result = execute(task,initial,seed,seconds,native,
                     trigger=54. if recipe=='late54' else 45.,intervene=effect)
    if not record:
        raise ValueError('The native clock missed the configured intervention')
    record['forwards_after'] = result['forwards']-record['forwards_before']
    return dict(result,midpoint=record)
