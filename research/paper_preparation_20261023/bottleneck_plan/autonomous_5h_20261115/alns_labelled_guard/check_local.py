"""Static matrix, budget, identity and conditional execution acceptance."""
import ast
import json
from pathlib import Path
from unittest.mock import patch
import dispatch
import report
from stage_plan import stage_plan

HERE=Path(__file__).resolve().parent


def main():
    for file in HERE.glob('*.py'):ast.parse(file.read_text(encoding='utf-8-sig'))
    folder=HERE/'local_plan';folder.mkdir()
    plan=stage_plan('guard',folder,0,dict(cpu=0,gpu=None,threads=1))
    old=json.loads((HERE.parent/'dev/plan.json').read_text())
    identities={c['case']:c['task_identity'] for c in old['cells']}
    assert len(plan['cells'])==12 and len({c['case'] for c in plan['cells']})==4
    assert {c['arm'] for c in plan['cells']}=={'EJECTION','ALNS','E0'}
    assert {c['block_seed'] for c in plan['cells']}=={14400}
    assert {c['search_seed'] for c in plan['cells']}=={144000}
    assert all(c['task_identity']==identities[c['case']] and c['seconds']==60 for c in plan['cells'])
    assert len({c['task_identity']['geometry_sha256'] for c in plan['cells']})==2
    assert not plan['checkpoints'] and not plan['derived_instances']
    assert plan['limits']['forward_attempts']==0 and plan['limits']['total']==191985200
    stage=json.loads((HERE/'budget_request.json').read_text())['stages']['guard']
    assert stage['worker_s']==12*68+120+104
    assert stage['shell_s']==stage['worker_s']+60
    assert stage['shell_s']+120+180==stage['wall_s']==1400
    for name in json.loads((HERE/'locked_modules.json').read_text()):
        assert (HERE/name).read_bytes()==(folder/name).read_bytes()==(HERE.parent/'alns_labelled_online/dev'/name).read_bytes()
    with patch.object(dispatch,'read',return_value=dict(status='COMPLETE',decision='STOP_CONFIRMATION')):
        try:dispatch.activation_checks('guard')
        except RuntimeError as exc:assert 'Complete supported XTW confirmation' in str(exc)
        else:raise AssertionError('unsupported confirmation admitted')
    source=(HERE/'dispatch.py').read_text()
    assert "source/'confirm'/name" in source and "source/'dev'/name" in source
    assert 'stage["wall_s"]+200' in source
    result=dict(status='PASS',checks=['12 cells / seed14400 / exact four old identities and two geometries','1400-second budget with worker overhead104 and no loads','191985200 request pool and zero forward','all fixed modules match submitted development','requires supported complete confirmation and identical dev/confirm bytes; remaining1600'],real_evaluations=0,server_connections=0,confirmation_source_lock_status='CHECK_AT_ACTIVATION')
    (HERE/'local_acceptance.json').write_text(json.dumps(result,indent=2),encoding='utf8')
    print(json.dumps(result))

if __name__=='__main__':main()
