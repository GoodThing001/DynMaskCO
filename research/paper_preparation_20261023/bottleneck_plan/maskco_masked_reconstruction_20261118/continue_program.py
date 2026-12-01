"""Finish the registered research branches under their shared five-hour budget."""
import datetime as dt
import json
from pathlib import Path
import subprocess
import sys
import time

HERE=Path(__file__).resolve().parent
A=HERE/"run01";D=HERE/"run02"


def execute(script,*args):
    subprocess.run([sys.executable,"-B","-X","utf8",str(script),*args],check=True)


def record(event,**metadata):
    line=dict(event=event,utc=dt.datetime.now(dt.timezone.utc).isoformat(),**metadata)
    with (HERE/"program_events.jsonl").open("a",encoding="utf8") as stream:
        stream.write(json.dumps(line)+"\n")
    print(json.dumps(line),flush=True)


def run():
    if (HERE/"program_close.json").exists():
        return
    deadline=dt.datetime.fromisoformat(json.loads((A/"budget.json").read_text(encoding="utf8"))["deadline_utc"].replace("Z","+00:00"))
    while not (A/"campaign_close.json").exists():
        if dt.datetime.now(dt.timezone.utc)>=deadline:
            raise TimeoutError("Original deadline reached before recovery")
        time.sleep(30)
    execute(A/"report.py")
    state=json.loads((A/"campaign_close.json").read_text(encoding="utf8"))
    record("loss_screen_closed",decision=state["status"])
    if state["status"]=="STOP_A_GATE" and not (D/"campaign_close.json").exists():
        marker=D/"submit_attempt.json"
        if not marker.exists():
            with marker.open("x",encoding="utf8") as stream:
                json.dump(dict(utc=dt.datetime.now(dt.timezone.utc).isoformat(),trigger=state["status"]),stream)
            execute(D/"control_midpoint.py","start")
        execute(D/"control_midpoint.py","follow")
    execute(HERE/"summarize.py")
    record("program_closed")

if __name__=="__main__":run()

