"""Artificial clock, wrapper, gate and package acceptance for iterative SWAP online search."""
import ast
from collections import Counter
import datetime as dt
import importlib
import json
from pathlib import Path
import sys
from types import SimpleNamespace
from unittest.mock import patch

import pilot_worker
import report
from stage_plan import stage_plan

HERE=Path(__file__).resolve().parent


def blocks(geometries,*,candidate=30,control=10,confirm=False):
    result={}
    for index in range(geometries):
        for seed in range(2):
            arms=dict(EJECTION=dict(U=candidate,ejection=False,withdrawal=False),
                      ALNS=dict(U=0,ejection=False,withdrawal=False))
            if confirm:
                arms['E0']=dict(U=control,ejection=False,withdrawal=False)
            result[(f'XTW-{index}',f'case{index}',seed)]=arms
    return result


def wrapper_checks():
    calls=[]
    def native(task,routes,value,mode,quota,cached,*,start,deadline):
        calls.append(('native',mode,start,deadline))
        return dict(history=[dict(routes=routes,score=dict(net_benefit_U=100,independently_audited=True),
                                  elapsed_s=.2)],gain_U=10,late=False)
    def pipeline(task,routes,value,*,start,deadline,iterative):
        calls.append(('pipeline',iterative,start,deadline,value))
        return dict(history=[dict(routes=routes,score=dict(net_benefit_U=101,independently_audited=True),
                                  elapsed_s=1.5,gain_U=1,ejected_chains=[])],late=False)
    tail=SimpleNamespace()
    fake_modules=dict(native_screen=SimpleNamespace(native_polish=native),
                      iter_candidate=SimpleNamespace(polish=pipeline),
                      xtw_adapter=SimpleNamespace(install=lambda plan:None),tail_kernel=tail)
    with patch.dict(sys.modules,fake_modules),patch.object(pilot_worker,'configure_runtime',lambda plan:None):
        integration=importlib.import_module('ejection_worker')
        integration.configure_runtime(dict(cell_limits=dict(E0={},EJECTION={},ALNS={})))
        for arm,warm in [('E0',False),('EJECTION',True)]:
            quota=SimpleNamespace(operations=dict(strict_requests=1000))
            result=tail.polish(None,((1,2),),90,arm,quota,None,start=155,deadline=160)
            assert calls[-1]==('pipeline',warm,155,160,100)
            assert quota.strict_cap==801000
            assert len(result['history'])==2 and result['gain_U']==11
            clock=SimpleNamespace(start=100.0,seconds=55,deadline=155,task=None,rejected_late=0,
                utc=dt.datetime(2026,11,15,tzinfo=dt.timezone.utc),
                events=[dict(routes=((1,2),),elapsed_s=55,iteration=1,
                             score=dict(net_benefit_U=90,independently_audited=True))])
            pilot_worker.append_tail(clock,None,quota,arm,polish=tail.polish,now=lambda:155.01)
            assert clock.deadline==160 and clock.events[-1]['elapsed_s']==56.5
        del sys.modules['ejection_worker']


def main():
    import csv
    for path in HERE.glob('*.py'):
        ast.parse(path.read_text())
    wrapper_checks()
    budget=json.loads((HERE/'budget_request.json').read_text())
    expected={'dev':(44,{13800,13801},4000),'confirm':(60,{13900,13901},5000)}
    for phase,(count,seeds,wall) in expected.items():
        with (HERE/f'matrix_{phase}.csv').open() as stream:
            cells=list(csv.DictReader(stream))
        assert len(cells)==count
        assert {int(c['block_seed']) for c in cells}==seeds
        assert all(int(c['seconds'])==60 for c in cells)
        original=json.loads((HERE.parent/'warm_online'/f'local_{phase}_plan/plan.json').read_text())
        assert {(c['case'],c['geometry'],c['arm']) for c in cells}=={(c['case'],c['geometry'],c['arm']) for c in original['cells']}
        stage=budget['stages'][phase]
        assert stage['wall_s']==wall
        assert stage['worker_s']==count*68+240+180
        assert stage['shell_s']==stage['worker_s']+60
    folder=HERE/'local_dev_plan_final'
    folder.mkdir()
    plan=stage_plan('dev',folder,0,dict(cpu=0,gpu=1,threads=1))
    assert plan['limits']['total']==693664400
    for name in ('iter_candidate.py','swap_economic.py','reinsertion.py'):
        assert (folder/name).read_bytes()==(HERE/name).read_bytes()
        assert (HERE/name).read_bytes()==(HERE.parent/'iter_swap_screen'/name).read_bytes()
    assert plan['state_limits']['EJECTION']==260
    assert plan['cell_limits']['EJECTION']['independent']==15000
    assert json.loads((HERE.parent/'iter_swap_screen/local_acceptance.json').read_text())['status']=='PASS'
    output=dict(status='PASS',tests=['ITER and best55 interface identities and common55/60 clock',
        '800k combined tail allowance and no duplicated history','44/60 matrices and new seeds',
        '4000/5000 phase budgets','exact screened module packaging and 260-state audit coverage'],
        real_candidate_evaluations=0,server_connections=0)
    (HERE/'local_acceptance.json').write_text(json.dumps(output,indent=2),encoding='utf8')
    print(json.dumps(output))


if __name__=='__main__':
    main()

