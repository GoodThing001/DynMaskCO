"""Observe and advance the fixed stage sequence within its original absolute deadline."""
import datetime as dt
import json
import time

from control import HERE, RUN, STAGES, connect, read, recover, remote_python, start


def decide(state):
    for key in ("train0","A","train1","B","strong"):
        if key not in state:
            return "start",key
        row=state[key]
        if row["exit"] is None:
            return "wait",key
        if row["exit"]!="0":
            return "close","FAILED_"+key
        if key in ("A","B","strong"):
            if row["status"]!="COMPLETE":
                return "close","INCOMPLETE_"+key
            if not row["passed"]:
                return "close","STOP_"+key+"_GATE"
    return "close","COMPLETE_DEVELOPMENT_CONTROLS"


def snapshot(client):
    code="""from pathlib import Path
import json
r=Path(%r);o={}
for s in %r:
 if not ((r/(s+'.start')).exists() or (r/(s+'.reserved')).exists()):continue
 path=r/(s+'.exit')
 summary=r/s/'summary.json'
 a=json.loads(summary.read_text()) if summary.is_file() else {}
 p=r/s.replace('train','train_')/'progress.jsonl'
 tail=p.read_text().splitlines()[-1:] if p.exists() else []
 event=json.loads(tail[0]) if tail else {}
 o[s]=dict(exit=path.read_text().strip() if path.exists() else None,status=a.get('status'),passed=a.get('pass_gate'),phase=event.get('phase'),completed=event.get('completed',event.get('step',event.get('steps'))))
print(json.dumps(o))""" % (RUN,list(STAGES))
    return json.loads(remote_python(client,code))


def record(**values):
    values["utc"]=dt.datetime.now(dt.timezone.utc).isoformat()
    with (HERE/"execution_events.jsonl").open("a",encoding="utf8") as log:
        log.write(json.dumps(values)+"\n")
    print(json.dumps(values),flush=True)


def main():
    final=HERE/"campaign_close.json"
    if final.exists():
        print(final.read_text(encoding="utf8"))
        return
    deadline=dt.datetime.fromisoformat(read(HERE/"budget.json")["deadline_utc"].replace("Z","+00:00"))
    last=None
    while True:
        try:
            with connect() as client:
                state=snapshot(client)
                action,stage=decide(state)
                if (action,stage)!=last:
                    record(action=action,stage=stage,state=state)
                    last=(action,stage)
                if action=="wait":
                    pass
                elif action=="start" and (deadline-dt.datetime.now(dt.timezone.utc)).total_seconds()<STAGES[stage][1]+20:
                    action,stage="close","STOP_BUDGET_BEFORE_"+stage
                elif action=="start":
                    start(client,stage)
                if action=="close":
                    recover(client)
                    report=dict(status=stage,state=state,closed_utc=dt.datetime.now(dt.timezone.utc).isoformat())
                    with final.open("x",encoding="utf8") as f:
                        json.dump(report,f,indent=2)
                    record(action="recovered",stage=stage)
                    return
        except (OSError,TimeoutError,EOFError) as e:
            record(action="observation_interrupted",error=str(e))
        time.sleep(45)


if __name__=="__main__":
    main()

