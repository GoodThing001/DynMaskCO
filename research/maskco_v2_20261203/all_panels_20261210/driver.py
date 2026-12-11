"""Run the five external methods and same-host operating replays with durable receipts."""
import json
import os
from pathlib import Path
from random import Random
import subprocess
import sys
from concurrent.futures import ThreadPoolExecutor


HERE=Path(__file__).resolve().parent
NEW=("VROOM","jsprit","VRP pragmatic","PyVRP-ILS","Timefold")
RETAIN=("MASKCO_V2","ALNS_cached","OR_Tools_economic")
PY_NEW="/home/hzeng/envs/cc_compare/bin/python"


def plan(mode):
    inputs=json.loads((HERE/"panel.json").read_text(encoding="utf-8"))
    if mode=="road60":
        inputs=[r for r in inputs if r["case"].startswith("road_")]
    if mode=="vroom60_recovery":
        initial=HERE/"main60"
        inputs=[r for r in inputs if (initial/(r["case"]+"_VROOM.failure")).is_file() and
                (initial/(r["case"]+"_VROOM.failure")).read_text().strip()=="125" and
                not (initial/(r["case"]+"_VROOM.json.gz")).exists()]
    if mode.startswith("qual"):
        representatives={}
        for r in inputs:
            family=(r["group"], r["N"] if r["group"]!="雅典四车" else 0)
            if r["group"]=="Solomon" and r["case"]!="c105":
                continue
            if r["group"]=="雅典四车" and r["source_case"]!="athens_day_9":
                continue
            representatives.setdefault(family,r)
        inputs=list(representatives.values())
    Random(74701).shuffle(inputs)
    return inputs


def arm_list(row,mode):
    order=list(RETAIN if mode=="road60" else ("VROOM",) if mode=="vroom60_recovery" else NEW)
    Random(74701+sum((i+1)*ord(c) for i,c in enumerate(row["case"]))).shuffle(order)
    return order


def run_cell(row,method,budget,output):
    old=method in RETAIN
    env=dict(os.environ)
    env["PYTHONPATH"]=env["PYTHONPATH"] if old else str(HERE/"python_deps")
    entry=HERE/("existing_road.py" if old else "external.py")
    prefix=f"{row['case']}_{method.replace(' ','_')}"
    target=output/(prefix+".json.gz")
    with (output/(prefix+".log")).open("x",encoding="utf-8") as log:
        code=subprocess.run(["timeout","-k","4",str(170 if budget==60 else 100),sys.executable if old else PY_NEW,
                             "-B",str(entry),method,row["case"],str(budget),str(target)],env=env,
                            stdout=log,stderr=subprocess.STDOUT).returncode
    if code:
        (output/(prefix+".failure")).write_text(str(code))


def main():
    mode=sys.argv[1]
    cpus=[int(x) for x in sys.argv[2].split(",")]
    rows=plan(mode)
    output=HERE/mode
    budget=10 if mode.startswith("qual") else 60
    if len(sys.argv)==4:
        lane=int(sys.argv[3])
        os.sched_setaffinity(0,{cpus[lane]})
        for row in rows[lane::len(cpus)]:
            for m in arm_list(row,mode):
                run_cell(row,m,budget,output)
        return
    output.mkdir()
    def launch(lane):
        with (output/f"lane{lane}.log").open("x",encoding="utf-8") as log:
            return subprocess.run([sys.executable,"-B",__file__,*sys.argv[1:],str(lane)],stdout=log,stderr=subprocess.STDOUT).returncode
    with ThreadPoolExecutor(max_workers=len(cpus)) as workers:
        statuses=list(workers.map(launch,range(len(cpus))))
    expected=sum(len(arm_list(row,mode)) for row in rows)
    counts=dict(expected=expected,completed=len(list(output.glob("*.json.gz"))),
                failed=len(list(output.glob("*.failure"))),statuses=statuses)
    (output/"receipt.json").write_text(json.dumps(counts,indent=2),encoding="utf-8")
    print(counts,flush=True)
    raise SystemExit(1 if any(statuses) or counts["failed"] or counts["completed"]!=expected else 0)


if __name__=="__main__":
    main()
