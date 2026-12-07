"""Artificial clock, wrapper, gate and package acceptance for warm online search."""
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
    def pipeline(task,routes,value,*,start,deadline,warm):
        calls.append(('pipeline',warm,start,deadline,value))
        return dict(history=[dict(routes=routes,score=dict(net_benefit_U=101,independently_audited=True),
                                  elapsed_s=1.5,gain_U=1,ejected_chains=[])],late=False)
    tail=SimpleNamespace()
    fake_modules=dict(native_screen=SimpleNamespace(native_polish=native),
                      warm_candidate=SimpleNamespace(polish=pipeline),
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
    for path in HERE.glob('*.py'):
        ast.parse(path.read_text())
    wrapper_checks()
    assert report.decision('dev',blocks(11))['decision']=='RUN_CONFIRMATION'
    assert report.decision('dev',blocks(11,candidate=24))['decision']=='STOP_DEVELOPMENT'
    assert report.decision('confirm',blocks(10,confirm=True))['decision']=='CONFIRMATION_SUPPORTED'
    assert report.decision('confirm',blocks(10,control=16,confirm=True))['decision']=='STOP_CONFIRMATION'
    budget=json.loads((HERE/'budget_request.json').read_text())
    for phase,n,seeds,arms,total in [('dev',44,{13600,13601},{'EJECTION':22,'ALNS':22},693664400),
                                   ('confirm',60,{13700,13701},{'E0':20,'EJECTION':20,'ALNS':20},959848000)]:
        folder=HERE/f'local_{phase}_plan'
        folder.mkdir()
        plan=stage_plan(phase,folder,0,dict(cpu=0,gpu=1,threads=1))
        assert len(plan['cells'])==n
        assert Counter(c['arm'] for c in plan['cells'])==arms
        assert {c['block_seed'] for c in plan['cells']}==seeds
        assert set(plan['cell_limits'])==set(arms)
        assert (folder/'pilot_worker.py').read_bytes()==(HERE/'pilot_worker.py').read_bytes()
        assert all(c['role']=='validation' and c['seconds']==60 for c in plan['cells'])
        assert plan['limits']['total']==total
        assert plan['cell_limits']['EJECTION']['independent']==15000
        assert plan['state_limits']['EJECTION']==260
        stage=budget['stages'][phase]
        assert stage['worker_s']==n*68+240+180
        assert stage['shell_s']==stage['worker_s']+60
        a=stage['allocation']
        assert stage['wall_s']==stage['shell_s']+a['qualification']+a['recovery']+a['observation_and_report']
        if phase=='confirm':
            assert len(plan['derived_instances'])==10
            for c in plan['cells']:
                entry=plan['derived_instances'][c['case']]
                assert c['task_identity']['role']=='validation'
                assert c['task_identity']['source_sha256']==entry['sha256']
    for name in ('warm_candidate.py','swap_economic.py','reinsertion.py'):
        assert (HERE/name).read_bytes()==(HERE.parent/'warm_screen'/name).read_bytes()
    assert json.loads((HERE.parent/'warm_screen/local_acceptance.json').read_text())['status']=='PASS'
    output=dict(status='PASS',tests=['warm and best55 wrapper branch identities','common 55/60 clock',
        '800k cumulative tail allowance','single history and gain merge','two-arm development gate',
        'three-arm confirmation gate','44 and 60 matrices','warm32 events within 260 state and 15k independent caps',
        '4000/5000 stage bounds','sealed confirmation identity','exact reuse of accepted warm-screen source'],
        real_candidate_evaluations=0,server_connections=0)
    (HERE/'local_acceptance.json').write_text(json.dumps(output,indent=2),encoding='utf8')
    print(json.dumps(output))


if __name__=='__main__':
    main()
