"""Register, admit and run the finite P9/P10 native-size panel."""
import datetime as dt
import json
from pathlib import Path
import shlex
import sys

from p8_remote import TARGET, ENV, HERE
from p7_remote import PYTHON as CLASSICAL_PYTHON
from probe_remote import PROBE, connect, remote_exec, remote_python
from host_access import PYTHON

NAME = "sized_native01r1"
FOLDER = TARGET + "/" + NAME
SESSION = "maskco_sized_native01r1_20261128"
ARMS = ("ORDER_SPLIT", "ORDER_SPLIT_D", "ALNS_NATIVE")


def instances():
    rows = []
    for row in [json.loads(s) for s in (HERE/"p9_exact_10_compiled.jsonl").read_text().splitlines()]:
        inputs = HERE.parent/("final_paper_experiments/P2_retail_analysis/inputs" if row["source"] == "RWVRP" else "unified_external_20261120/new_panel/inputs")
        original = json.loads((inputs/f"{row['case']}.json").read_text())["nodes"]
        nodes = [[j, *original[i][1:]] for j, i in enumerate([0, *row["customers"]])]
        rows.append(dict(panel="P9", case=row["case"], source=row["source"], N=10, nodes=nodes,
                         customer_ids=row["customers"], optimal_U=row["optimal_U"], optimal_L=row["optimal_L"]))
    for row in json.loads((HERE/"p10_nested_xtw.json").read_text()):
        if row["unserviceable_customers"]:
            raise ValueError("Nested instance was not admitted")
        rows.append(dict(panel="P10", case=row["parent"], source="XTW", N=row["customer_count"],
                         nodes=row["nodes"], customer_ids=list(range(1,row["customer_count"]+1))))
    return rows


def put_json(sftp, name, data):
    local = HERE/NAME/name
    local.write_text(json.dumps(data,indent=2),encoding="utf8")
    sftp.put(str(local),FOLDER+"/"+name)


def job(sftp, plan, admission):
    phase = "admission" if admission else "numerical"
    panel = json.loads((HERE/NAME/"panel.json").read_text())
    lines = ["#!/bin/bash", f"cd {shlex.quote(FOLDER)} || exit 1"]
    if admission:
        lines += [f"taskset -c {plan['cores'][0]} env {ENV} {PYTHON} -B sized_solver.py stage > stage.log 2>&1",
                  "code=$?", "echo $code > stage.exit", "test $code -eq 0 || exit $code"]
    lines += ["pids=()"]
    for worker, core in enumerate(plan["cores"]):
        commands = ["#!/bin/bash", f"cd {shlex.quote(FOLDER)} || exit 1"]
        assigned = [i for i,b in enumerate(panel) if b["core"] == core and (not admission or b["replicate"] == 0)]
        for index in assigned:
            for arm in (("ALNS_NATIVE", "ORDER_SPLIT_D", "ORDER_SPLIT") if admission else panel[index]["arms"]):
                interpreter = CLASSICAL_PYTHON if arm == "ALNS_NATIVE" else PYTHON
                commands += [f"timeout 900s taskset -c {core} env {ENV} {interpreter} -B sized_solver.py {index} {arm}"+
                             (" --admission" if admission else "")+f" > {phase}_{index}_{arm}.log 2>&1",
                             "code=$?", f"echo $code > {phase}_{index}_{arm}.exit", "test $code -eq 0 || exit $code"]
        worker_name = f"{phase}_worker_{worker}.sh"
        with sftp.open(FOLDER+"/"+worker_name,"w") as stream:
            stream.write("\n".join(commands)+"\n")
        lines += [f"(bash {worker_name}; echo $? > {phase}_worker_{worker}.exit) &", "pids+=($!)"]
    lines += ['for pid in "${pids[@]}"; do wait "$pid"; done', "code=0",
              f'for f in {phase}_worker_*.exit; do test "$(cat "$f")" -eq 0 || code=1; done',
              f"echo $code > {phase}.exit", "exit $code"]
    local = HERE/NAME/f"{phase}.sh"
    local.write_bytes(("\n".join(lines)+"\n").encode())
    sftp.put(str(local),FOLDER+"/"+local.name)
    return local.name


def start(client,sftp):
    resource = json.loads(remote_python(client,PROBE))
    cores = resource["eligible_cores"][:9]
    if len(cores) != 9 or resource["ram_gib"] < 48 or resource["disk_gib"] < 2:
        raise RuntimeError("Nine available physical cores, 48 GiB RAM and 2 GiB disk required")
    data = instances()
    blocks = []
    for i, row in enumerate(data):
        for replicate, seed in enumerate((68601,68602,68603)):
            rotate = (i+replicate)%3
            blocks.append(dict(instance=i, replicate=replicate, seed=seed, core=cores[i%9], arms=ARMS[rotate:]+ARMS[:rotate]))
    (HERE/NAME).mkdir()
    sftp.mkdir(FOLDER)
    plan = dict(status="REGISTERED_ADMISSION", created_utc=dt.datetime.now(dt.timezone.utc).isoformat(),
                cores=cores, resources=resource, expected_admission=54, expected_endpoints=162,
                admission_seconds=15, seconds=60, remote=FOLDER, tmux=SESSION)
    for name,value in (("instances.json",data),("panel.json",blocks),("plan.json",plan)):
        put_json(sftp,name,value)
    for name in ("sized_solver.py","p7_native.py","PROTOCOL.md"):
        sftp.put(str(HERE/name),FOLDER+"/"+name)
    script = job(sftp,plan,True)
    remote_exec(client,f"bash -n {shlex.quote(FOLDER+'/'+script)}")
    remote_exec(client,f"tmux new-session -d -s {SESSION}_admission {shlex.quote('bash '+FOLDER+'/'+script)}")
    plan["status"] = "ADMISSION_STARTED"
    put_json(sftp,"plan.json",plan)
    print(json.dumps(plan,indent=2))


def recover(sftp):
    local = HERE/NAME
    for name in sftp.listdir(FOLDER):
        if name.endswith((".json", ".log", ".exit")):
            sftp.get(FOLDER+"/"+name,str(local/name))
    counts = {}
    for directory in ("admission","outputs"):
        (local/directory).mkdir(exist_ok=True)
        try:
            names = sftp.listdir(FOLDER+"/"+directory)
        except FileNotFoundError:
            names = []
        for name in names:
            if name.endswith(".json"):
                sftp.get(FOLDER+"/"+directory+"/"+name,str(local/directory/name))
        counts[directory] = len(names)
    codes = {p.name:int(p.read_text()) for p in local.glob("*.exit")}
    result = dict(counts=counts, exits=codes, checked_utc=dt.datetime.now(dt.timezone.utc).isoformat())
    (local/"status.json").write_text(json.dumps(result,indent=2),encoding="utf8")
    print(json.dumps(result,indent=2))


def numerical(client,sftp):
    local = HERE/NAME
    if int((local/"admission.exit").read_text()) != 0:
        raise ValueError("Admission incomplete or failed")
    panel = json.loads((local/"panel.json").read_text())
    count = 0
    for i,block in enumerate(panel):
        if block["replicate"]:
            continue
        rows = [json.loads((local/"admission"/f"{i}_{arm}.json").read_text()) for arm in block["arms"]]
        if any(r["status"] != "AUDITED" or not r["endpoint"]["independently_audited"] or r["iterations"] < 1 for r in rows):
            raise ValueError("Dynamic full search failed admission")
        if any(r["initial_routes"] != rows[0]["initial_routes"] or r["initial_U"] != rows[0]["initial_U"] for r in rows):
            raise ValueError("Sized admission common initializer mismatch")
        count += len(rows)
    if count != 54:
        raise ValueError("All 54 admission cells required")
    plan = json.loads((local/"plan.json").read_text())
    if plan["status"] != "ADMISSION_STARTED":
        raise ValueError("Numerical batch already started")
    resource = json.loads(remote_python(client,PROBE))
    if not set(plan["cores"]) <= set(resource["eligible_cores"]) or resource["ram_gib"] < 48:
        raise RuntimeError("Registered cores or RAM currently unavailable")
    script = job(sftp,plan,False)
    remote_exec(client,f"bash -n {shlex.quote(FOLDER+'/'+script)}")
    remote_exec(client,f"tmux new-session -d -s {SESSION} {shlex.quote('bash '+FOLDER+'/'+script)}")
    plan.update(status="NUMERICAL_STARTED", admission_passed=54, numerical_started_utc=dt.datetime.now(dt.timezone.utc).isoformat(),numerical_resources=resource)
    put_json(sftp,"plan.json",plan)
    print(json.dumps(dict(status=plan["status"],expected=162,tmux=SESSION)))


if __name__ == "__main__":
    with connect() as client, client.open_sftp() as sftp:
        if sys.argv[1] == "start":
            start(client,sftp)
        elif sys.argv[1] == "numerical":
            numerical(client,sftp)
        else:
            recover(sftp)
