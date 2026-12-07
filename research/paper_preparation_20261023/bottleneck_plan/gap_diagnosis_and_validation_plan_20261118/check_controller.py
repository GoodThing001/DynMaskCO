"""Exercise authorized transitions without connecting or starting jobs."""
import ast
import json
from pathlib import Path
import dispatch


def main():
    scenarios=[(('COMPLETE','RUN_B'),('COMPLETE','LOCK_S'),['D','B','C'],'S'),
               (('COMPLETE','RUN_B'),('COMPLETE','LOCK_P'),['D','B','C'],'P'),
               (('COMPLETE','LOCK_P'),None,['D','C'],'P'),
               (('NOT_COMPLETE','NOT_COMPLETE'),None,['D'],None),
               (('COMPLETE','RUN_B'),('NOT_COMPLETE','NOT_COMPLETE'),['D','B'],None)]
    for d,b,expected,selected in scenarios:
        calls=[]
        def run(phase,choice):
            calls.append(phase)
            if phase=='C':assert choice==selected;return dict(status='COMPLETE',decision='STOP_INDEPENDENT_PANEL')
            status,decision=d if phase=='D' else b
            return dict(status=status,decision=decision)
        results={};dispatch.drive(run,results);assert calls==expected
    p=Path(__file__).resolve().parent
    for name in ('dispatch.py','prepare_execution.py','transport_helpers.py'):ast.parse((p/name).read_text(encoding='utf-8'))
    result=dict(status='PASS',scenarios=len(scenarios),network_calls=0,numeric_starts=0)
    (p/'controller_acceptance.json').write_text(json.dumps(result,indent=2),encoding='utf-8')
    print(json.dumps(result))


if __name__=='__main__':main()
