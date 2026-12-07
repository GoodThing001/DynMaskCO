"""Artificial API checks and read-only archive bindings."""
import ast
import json
from pathlib import Path
from unittest.mock import patch

import iter_candidate
from stage_plan import stage_plan
from contract import HERE, read


def main():
    for path in HERE.glob('*.py'):
        ast.parse(path.read_text(encoding='utf8'))
    seen = []
    empty = dict(history=[], counts={}, cuts=[], exit='EMPTY', late=False)
    def rr(task, routes, value, depth, **kwargs):
        seen.append(('rr', depth, kwargs))
        return empty
    def swap(task, routes, value, **kwargs):
        seen.append(('swap', kwargs))
        return empty
    with patch.object(iter_candidate.reinsertion, 'polish', rr), \
         patch.object(iter_candidate.swap_economic, 'polish', swap), \
         patch.object(iter_candidate, 'perf_counter', return_value=12):
        iter_candidate.polish(None, ((1,),), 1, start=10, deadline=15, iterative=False)
    assert seen[0][2]['deadline']==15 and seen[0][2]['expanded']
    assert seen[1][1]['deadline']==14 and seen[1][1]['max_sweeps']==2
    folder=HERE/'local_plan'
    folder.mkdir()
    plan=stage_plan('probe',folder,None,dict(cpu=0,gpu=None,threads=1))
    assert len(plan['cells'])==33
    assert all(c['arm']=='ALNS_TAIL' and c['seconds']==5 and c['source_elapsed_s']<=55
               for c in plan['cells'])
    assert len({c['source_cell'] for c in plan['cells']})==33
    for cell in plan['cells']:
        source=read(folder/cell['source'])
        assert source['source_cell']==cell['source_cell']
        assert source['archived60_score']==cell['archived60_score']
        assert source['final']['net_benefit_U']<=source['archived60_score']['net_benefit_U']+1e-7
    budget=read(HERE/'budget_request.json')
    assert plan['limits']['total']==budget['total_route_request_pools']
    assert not plan['checkpoints'] and not read(folder/'scope.json')['artifacts']
    result=dict(status='PASS',real_route_evaluations=0,checks=[
        '33 independently audited archived ALNS starts at or before 55 seconds',
        'explicit source-cell binding to archived ALNS60 endpoint',
        'five-second shared deadline and original two-second two-accept SWAP',
        'CPU-only accounting pools and static module syntax'])
    (HERE/'local_acceptance.json').write_text(json.dumps(result,indent=2),encoding='utf8')
    print(json.dumps(result))


if __name__=='__main__':
    main()
