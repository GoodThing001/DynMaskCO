"""Verify executable stage identities, registered matrices and budget arithmetic."""
import ast
from collections import Counter
import csv
import datetime as dt
import json
from pathlib import Path

ROOT=Path(__file__).resolve().parent
KEYS=('prep_strict','core_strict','post_closing_strict','independent','forward_attempts')


def read(path):
    return json.loads(path.read_text(encoding='utf-8-sig'))


def main():
    checks=[]
    for relative in ('mechanism/execution_started.json','mechanism/campaign_close.json',
                     'online/dev','online/confirm','mechanism/probe','campaign_start.json'):
        assert not (ROOT/relative).exists(),f'Existing execution state: {relative}'
    checks.append('fresh_execution_paths')
    auth=read(ROOT/'authorization.json')
    allocation=dict(preparation=700,mechanism=5380,dev=6700,confirm=5600,closing=500)
    assert sum(allocation.values()) == auth['wall_s'] == 18880
    assert (dt.datetime.fromisoformat(auth['deadline_utc'])-dt.datetime.fromisoformat(auth['started_utc'])).total_seconds()==18880
    checks.append('global_budget_and_absolute_deadline')
    for path in ('engine/local_acceptance.json','online/local_acceptance.json',
                 'mechanism/local_acceptance.json','mechanism/diagnostic_acceptance.json','review_decisions_result.json',
                 'review_economic_calls_fixture.json','recovery_scope_check.json'):
        assert read(ROOT/path)['status']=='PASS',path
    checks.append('semantic_and_branch_acceptance')
    for name in ('feedback.py','timing_engine.py','ejection_worker.py'):
        assert (ROOT/'engine'/name).read_bytes()==(ROOT/'online'/name).read_bytes(),name
    assert (ROOT/'engine/feedback.py').read_bytes()==(ROOT/'mechanism/feedback.py').read_bytes()
    old=ROOT.parent/'economic_timing_20261116/online'
    for name in ('timing_pipeline.py','candidate.py','long_tail_exchange.py','native_screen.py',
                 'native_tail.py','regroup.cpp','reinsertion.py'):
        expected=(old/name).read_bytes()
        assert (ROOT/'online'/name).read_bytes()==expected,name
        assert (ROOT/'mechanism'/name).read_bytes()==expected,name
    checks.append('shared_feedback_and_frozen_FULL_components')
    mechanism=read(ROOT/'mechanism/budget_request.json')
    stage=mechanism['stages']['probe']
    a=stage['allocation']
    assert stage['wall_s']==5380==a['qualification']+stage['shell_s']+a['recovery']+a['local_close']
    assert stage['worker_s']==5180==22*225+a['post']+60+70
    assert mechanism['final_reserve_s']==500
    aggregate=Counter(mechanism['request_pools'])
    online=read(ROOT/'online/budget_request.json')
    for phase,count,first in [('dev',99,17100),('confirm',81,17200)]:
        with (ROOT/'online'/f'matrix_{phase}.csv').open() as stream:
            rows=list(csv.DictReader(stream))
        assert len(rows)==count and len({r['id'] for r in rows})==count
        assert set(int(r['block_seed']) for r in rows)==set(range(first,first+3))
        assert set(r['arm'] for r in rows)=={'ALNS','RESET_BOTH','SELECTED'}
        assert all(int(r['seconds'])==60 and int(r['search_seed'])==int(r['block_seed'])*10 for r in rows)
        stage=online['stages'][phase]
        a=stage['allocation']
        assert stage['wall_s']==allocation[phase]==a['qualification']+stage['shell_s']+a['recovery']+a['local_close']
        assert stage['worker_s']==count*64+a['post']+a['worker_overhead']
        assert stage['shell_s']==stage['worker_s']+a['shell_margin']
        for key in KEYS:
            computed=stage['load_limits'].get(key,0)+sum(stage[k][r['arm']].get(key,0)
                for r in rows for k in ('cell_limits','post_limits'))
            assert stage['pools'][key]==computed,(phase,key)
        assert stage['pools']['forward_attempts']==0
        aggregate.update({k:stage['pools'][k] for k in KEYS})
    total_budget=read(ROOT/'budget_request.json')
    assert dict(aggregate)==total_budget['request_pools']
    assert sum(aggregate[k] for k in KEYS[:-1])==total_budget['total_route_request_pools']
    checks.append('online_matrix_request_pools_and_reserves')
    for path in ROOT.rglob('*.py'):
        if not any(part in ('probe','dev','confirm','recovered') for part in path.relative_to(ROOT).parts):
            ast.parse(path.read_text(encoding='utf-8-sig'),filename=str(path))
    checks.append('prepared_python_syntax')
    result=dict(status='PASS',checks=checks,allocation_s=allocation,
                real_route_evaluations=0,server_connections=0)
    (ROOT/'preflight.json').write_text(json.dumps(result,indent=2)+'\n',encoding='utf-8')
    print(json.dumps(result))


if __name__=='__main__':
    main()
