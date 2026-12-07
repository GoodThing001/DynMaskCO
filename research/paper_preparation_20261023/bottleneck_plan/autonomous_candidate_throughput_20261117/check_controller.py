"""No-data acceptance of stage admission and conditional dispatch."""
import json
from pathlib import Path
from tempfile import TemporaryDirectory
from unittest.mock import patch
import dispatch as d


def main():
    root=Path(__file__).resolve().parent
    plans={p:d.h.read(root/p/'plan.json') for p in ('D','B','C')}
    budget=d.h.read(root/'budget.json')
    assert sum(budget['allocations'].values())==budget['wall_s']==18000
    for key,cap in budget['request_caps'].items():
        assert sum(p['limits'].get(key,0) for p in plans.values())<=cap
    assert [len(plans[p]['cells']) for p in ('D','B','C')]==[22,66,81]
    outcomes=[]
    cases=[('STOP_THROUGHPUT','RUN_REPLICATION','COMPLETE',['D']),
           ('RUN_SCREEN','STOP_B','COMPLETE',['D','B']),
           ('RUN_SCREEN','RUN_REPLICATION','COMPLETE',['D','B','C']),
           ('RUN_SCREEN','RUN_REPLICATION','NOT_COMPLETE',['D'])]
    for gate_d,gate_b,status,expected in cases:
        with TemporaryDirectory(dir=root) as td:
            folder=Path(td);calls=[];finished=[]
            auth=d.h.read(root/'authorization.json')
            (folder/'authorization.json').write_text(json.dumps(auth))
            (folder/'preflight.json').write_text(json.dumps(dict(status='PASS')))
            def stage(p):
                calls.append(p)
                return dict(status=status,decision={'D':gate_d,'B':gate_b,'C':'REPLICATION_SUPPORTED'}[p])
            with patch.object(d,'ROOT',folder),patch.object(d,'run_stage',stage),patch.object(d,'finish',lambda r,e:finished.append((r,e))):
                d.main()
            assert calls==expected and len(finished)==1
            outcomes.append(dict(status=status,gate_d=gate_d,gate_b=gate_b,called=calls))
    admission=[]
    with TemporaryDirectory(dir=root) as td:
        folder=Path(td)
        (folder/'preflight.json').write_text(json.dumps(dict(status='PASS',stages={p:dict(status='PASS',attempt='fixture') for p in plans})))
        for p,plan in plans.items():
            (folder/p).mkdir();(folder/p/'plan.json').write_text(json.dumps(plan))
        for p,reserve in [('D',14400),('B',13400),('C',7900)]:
            if p!='D':
                prior={'B':'D','C':'B'}[p]
                (folder/prior/'summary.json').write_text(json.dumps(dict(status='COMPLETE',decision={'D':'RUN_SCREEN','B':'RUN_REPLICATION'}[prior])))
            with patch.object(d,'ROOT',folder),patch.object(d.h,'remaining',return_value=reserve-1),patch.object(d.h,'connect',side_effect=AssertionError('Must not connect')):
                try:d.run_stage(p)
                except TimeoutError:admission.append(p)
                else:raise AssertionError('Insufficient reserve admitted')
        (folder/'D/launch_intent.json').write_text('{}')
        with patch.object(d,'ROOT',folder),patch.object(d.h,'remaining',return_value=18000),patch.object(d.h,'connect',side_effect=AssertionError('Must not connect')):
            try:d.run_stage('D')
            except RuntimeError as exc:assert 'Observe existing' in str(exc)
            else:raise AssertionError('Duplicate numerical launch admitted')
    result=dict(status='PASS',real_data_loaded=False,numerical_submissions=0,branches=outcomes,
                insufficient_reserve_rejected=admission,duplicate_launch_rejected=True,budget_totals='PASS')
    with (root/'controller_acceptance.json').open('x',encoding='utf-8') as f:json.dump(result,f,indent=2)
    print(json.dumps(result))


if __name__=='__main__':main()
