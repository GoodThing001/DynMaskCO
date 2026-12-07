"""Read the same submitted job and validate its first completed arm records."""
import datetime as dt
import importlib.util
import json
from pathlib import Path
import sys
import time

ROOT=Path(__file__).resolve().parent
sys.path.insert(0,str(ROOT/'online'))
import report
spec=importlib.util.spec_from_file_location('existing_controller',ROOT/'online/dispatch.py')
control=importlib.util.module_from_spec(spec);spec.loader.exec_module(control)

def main():
    phase=sys.argv[1] if len(sys.argv)>1 else 'screen'
    folder=ROOT/'online'/phase
    if not (folder/'launch_intent.json').exists():raise RuntimeError('No submitted job to observe')
    plan=json.loads((folder/'plan.json').read_text(encoding='utf-8'))
    tr=control.transport(folder,phase,lambda:60.)
    conn=control.connect(tr)
    try:
        state=tr.observe(conn)
        program=f'''import gzip,json
from pathlib import Path
r=Path({str(tr.REMOTE)!r})
p=json.loads((r/'plan.json').read_text())
result=[]
for cell in p['cells'][:3]:
    d=r/'outputs/cells'/cell['id']
    if not (d/'controller.json').exists():continue
    receipt=json.loads((d/'controller.json').read_text())
    if receipt['status']!='COMPLETE':continue
    with gzip.open(d/'terminal.json.gz','rt',encoding='utf-8') as f:t=json.load(f)
    result.append(dict(cell=cell,terminal=t))
print(json.dumps(result))
'''
        records=json.loads(tr.execute(conn,program,deadline=time.perf_counter()+45))
        checks=[]
        for record in records:
            cell,t=record['cell'],record['terminal']
            checks.append(dict(id=cell['id'],variant=cell['variant'],registered_behavior_valid=report.validate_terminal(cell,t,plan),
                calls=[dict(call=c['call'],status=c['status'],component_deadlines=[(r['component'],r['component_deadline_s']) for r in c.get('result',{}).get('records',[])],continuation=c.get('continuation')) for c in t.get('economic_calls',[])]))
        result=dict(utc=dt.datetime.now(dt.timezone.utc).isoformat(),phase=phase,state=state,first_arm_behavior_checks=checks,scientific_status='PENDING_FULL_STAGE_AUDIT')
        with (ROOT/'observation_reviews.jsonl').open('a',encoding='utf-8') as f:f.write(json.dumps(result,ensure_ascii=False)+'\n')
        print(json.dumps(result,ensure_ascii=False,indent=2))
    finally:conn.close()

if __name__=='__main__':main()
