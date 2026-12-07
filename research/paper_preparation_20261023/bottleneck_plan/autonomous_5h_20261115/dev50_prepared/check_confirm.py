"""Artificial acceptance for the two-seed conditional confirmation package."""
import ast
from collections import Counter
import json
from pathlib import Path
from unittest.mock import patch

from check_clock import clock_trial
import dispatch
from stage_plan import stage_plan


HERE=Path(__file__).resolve().parent


def main():
    for name in ('dispatch.py','stage_plan.py','pilot_worker.py','report.py'):
        ast.parse((HERE/name).read_text())
    for mode,base in [('E0',55),('EJECTION',50)]:
        clock,result,calls=clock_trial(mode,base,60-base)
        assert calls==[(100+base,160.0,mode)]
        assert clock.events[-1]['elapsed_s']==60
    reads=[]
    def complete(path):
        reads.append(path)
        if path.name=='summary.json':
            return dict(status='COMPLETE',decision='RUN_CONFIRMATION')
        return dict(status='PASS')
    with patch.object(dispatch,'read',side_effect=complete),patch.object(Path,'read_bytes',return_value=b'locked'):
        dispatch.activation_checks('confirm')
    assert reads==[HERE/'dev/summary.json',HERE/'confirm_acceptance.json']
    def stopped(path):
        return dict(status='COMPLETE',decision='STOP_DEVELOPMENT')
    with patch.object(dispatch,'read',side_effect=stopped):
        try:
            dispatch.activation_checks('confirm')
        except RuntimeError:
            pass
        else:
            raise AssertionError('Stopped development admitted to confirmation')
    folder=HERE/'local_confirm_plan'
    folder.mkdir()
    plan=stage_plan('confirm',folder,0,dict(cpu=0,gpu=1,threads=1))
    assert len(plan['cells'])==60
    assert Counter(c['arm'] for c in plan['cells'])=={'E0':20,'EJECTION':20,'ALNS':20}
    assert {c['block_seed'] for c in plan['cells']}=={13500,13501}
    expected={f'XTW-n{n}' for n in (153,157,162,167,172,176,181,186,190,195)}
    assert {c['geometry'] for c in plan['cells']}==expected
    assert len(plan['derived_instances'])==10
    for c in plan['cells']:
        entry=plan['derived_instances'][c['case']]
        assert c['seconds']==60 and c['fold']==0 and c['role']=='validation'
        assert c['task_identity']['role']=='validation'
        assert c['task_identity']['source_sha256']==entry['sha256']
        assert c['task_identity']['geometry_sha256']==entry['geometry_sha256']
    assert (folder/'pilot_worker.py').read_bytes()==(HERE/'pilot_worker.py').read_bytes()
    budget=json.loads((HERE/'budget_request.json').read_text())['stages']['confirm']
    assert budget['worker_s']==60*68+600+300==4980
    assert budget['shell_s']==budget['worker_s']+60==5040
    assert budget['wall_s']==budget['shell_s']+180+300==5520
    assert budget['wall_s']+200==5720
    assert plan['limits']['total']==943364000
    result=dict(status='PASS',tests=['same-clock E0 55 and candidate50','absolute60 accepted boundary',
        'confirmation requires passed same-directory development','confirmation omits schedule-screen reread',
        '60 cells with 10 heldout geometries and 2 seeds','sealed identity and validation roles',
        'custom worker copied to confirmation','5520 seconds and request pools'],
        real_candidate_evaluations=0,server_connections=0)
    (HERE/'confirm_acceptance.json').write_text(json.dumps(result,indent=2),encoding='utf8')
    print(json.dumps(result))


if __name__=='__main__':
    main()
