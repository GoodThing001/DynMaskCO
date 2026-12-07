"""Artificial acceptance for the arm-specific 50/55 to 60-second clocks."""
import ast
from collections import Counter
import datetime as dt
import json
from pathlib import Path
from types import SimpleNamespace

import pilot_worker
from stage_plan import stage_plan


HERE = Path(__file__).resolve().parent


def clock_trial(mode, source_elapsed, event_elapsed, *, current=None):
    base = pilot_worker.backbone_seconds(mode)
    clock = SimpleNamespace(start=100.0, seconds=base, deadline=100+base,
        task=object(), utc=dt.datetime(2026,11,15,tzinfo=dt.timezone.utc), rejected_late=0,
        events=[dict(elapsed_s=source_elapsed, routes=((1,2),), iteration=1,
                     score=dict(net_benefit_U=10.0,independently_audited=True))])
    calls = []
    def polish(task, routes, value, arm, quota, cached, *, start, deadline):
        calls.append((start,deadline,arm))
        return dict(history=[dict(elapsed_s=event_elapsed,routes=routes,
            score=dict(net_benefit_U=11.0,independently_audited=True))],late=False)
    result=pilot_worker.append_tail(clock,None,None,mode,polish=polish,
                                   now=lambda:100+base+.01 if current is None else current)
    return clock,result,calls


def main():
    for path in HERE.glob('*.py'):
        ast.parse(path.read_text(encoding='utf8'))
    assert pilot_worker.backbone_seconds('EJECTION')==50
    assert pilot_worker.backbone_seconds('E0')==55
    for mode,base in [('EJECTION',50),('E0',55)]:
        clock,result,calls=clock_trial(mode,base,60-base)
        assert calls==[(100+base,160.0,mode)]
        assert clock.deadline==160 and clock.seconds==60
        assert clock.events[-1]['elapsed_s']==60
        assert result['backbone_seconds']==base
        for source,event,current in [(base+.001,1,None),(base,60-base+.001,None),(base,1,100+base-.001)]:
            try:
                clock_trial(mode,source,event,current=current)
            except (ValueError,RuntimeError):
                pass
            else:
                raise AssertionError('Clock admitted a late source, late result, or premature tail')
    tree=ast.parse((HERE/'pilot_worker.py').read_text())
    solve=next(n for n in tree.body if isinstance(n,ast.FunctionDef) and n.name=='solve_tail')
    run=next(n for n in ast.walk(solve) if isinstance(n,ast.Call) and isinstance(n.func,ast.Name) and n.func.id=='run_online_cell')
    seconds=next(k.value for k in run.keywords if k.arg=='seconds')
    assert ast.unparse(seconds)=="backbone_seconds(cell['arm'])"
    folder=HERE/'local_plan'
    folder.mkdir()
    plan=stage_plan('dev',folder,0,dict(cpu=0,gpu=1,threads=1))
    assert (folder/'pilot_worker.py').read_bytes()==(HERE/'pilot_worker.py').read_bytes()
    assert len(plan['cells'])==66
    assert Counter(c['arm'] for c in plan['cells'])=={'E0':22,'EJECTION':22,'ALNS':22}
    assert {c['block_seed'] for c in plan['cells']}=={13400,13401}
    assert all(c['seconds']==60 and c['geometry'].startswith('XTW') for c in plan['cells'])
    assert len({c['geometry'] for c in plan['cells']})==11
    budget=json.loads((HERE/'budget_request.json').read_text())['stages']['dev']
    assert budget['worker_s']==66*68+600+300
    assert budget['shell_s']==budget['worker_s']+60
    assert budget['wall_s']==budget['shell_s']+180+300+72
    assert plan['limits']['total']==1037698200
    result=dict(status='PASS',tests=['E0 backbone55','EJECTION backbone50','absolute deadline60',
        'arm-specific history offsets','late source exclusion','late accepted history exclusion',
        'premature tail exclusion','solve_tail uses arm-specific budget','custom worker survives packaging',
        '66 cells and exact request pools'],real_candidate_evaluations=0,server_connections=0)
    (HERE/'local_acceptance.json').write_text(json.dumps(result,indent=2),encoding='utf8')
    print(json.dumps(result))


if __name__=='__main__':
    main()
