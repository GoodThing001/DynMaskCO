"""Launch and recover the fixed nine-case, nine-scenario P6 panel."""
import csv
import datetime as dt
import json
import shlex
import sys

from p8_remote import TARGET, ENV, HERE
from p7_remote import PYTHON as CLASSICAL_PYTHON
from p6_admission import SCENARIOS
from probe_remote import PROBE, connect, remote_exec, remote_python
from host_access import PYTHON

NAME = "p6_extended02"
FOLDER = TARGET+"/"+NAME
SESSION = "maskco_p6_extended02_20261128"
ARMS = ("ORDER_SPLIT", "ORDER_SPLIT_D", "ALNS_NATIVE")
SEEDS = (68501, 68502, 68503)


def start(client, sftp):
    decision = json.loads((HERE/"p7_native_dev03/decision.json").read_text())
    if decision["status"] != "LOCK_FOR_EXTERNAL_COMPARISON":
        raise ValueError("Scenario comparison requires the locked classical baseline")
    base = json.loads((HERE/"wall01/wall_panel.json").read_text())
    with (HERE/"p6_admission.csv").open(encoding="utf8", newline="") as stream:
        admitted = {(r["case"], r["scenario"]): int(r["singleton_infeasible"]) for r in csv.DictReader(stream)}
    if any(admitted[case["case"], scenario[0]] != 0 for case in base for scenario in SCENARIOS):
        raise ValueError("A selected case-scenario was not admitted")
    resources = json.loads(remote_python(client, PROBE))
    cores = resources["eligible_cores"][:18]
    if len(cores) != 18 or resources["ram_gib"] < 48 or resources["disk_gib"] < 1:
        raise RuntimeError("Eighteen available physical cores, 48 GiB RAM and 1 GiB disk required")
    workers = [dict(core=core, blocks=[]) for core in cores]
    blocks = []
    for case in base:
        for seed in SEEDS:
            index = len(blocks)
            worker = workers[index % len(workers)]
            rotate = index % len(ARMS)
            blocks.append(dict(case=case["case"], source=case["source"], seed=seed,
                               core=worker["core"], arms=ARMS[rotate:]+ARMS[:rotate]))
            worker["blocks"].append(index)
    local = HERE/NAME
    local.mkdir()
    sftp.mkdir(FOLDER)
    plan = dict(status="REGISTERED", batch=NAME, created_utc=dt.datetime.now(dt.timezone.utc).isoformat(),
                expected_endpoints=729, expected_repricing=648, seconds=60, scenarios=SCENARIOS,
                selected_classical=decision["selected"], workers=workers, resources=resources,
                remote=FOLDER, tmux=SESSION)
    for name, value in (("scenario_panel.json", blocks), ("locked_alns.json", decision), ("plan.json", plan)):
        (local/name).write_text(json.dumps(value, indent=2), encoding="utf8")
        sftp.put(str(local/name), FOLDER+"/"+name)
    for name in ("p6_extended.py", "p6_admission.py", "p7_native.py", "p8_wall.py", "PROTOCOL.md"):
        sftp.put(str(HERE/name), FOLDER+"/"+name)
    job = ["#!/bin/bash", f"cd {shlex.quote(FOLDER)} || exit 1",
           f"taskset -c {cores[0]} env {ENV} {PYTHON} -B p6_extended.py stage > stage.log 2>&1",
           "code=$?", "echo $code > stage.exit", "test $code -eq 0 || exit $code", "pids=()"]
    for worker_index, worker in enumerate(workers):
        commands = ["#!/bin/bash", f"cd {shlex.quote(FOLDER)} || exit 1"]
        for index in worker["blocks"]:
            for arm in blocks[index]["arms"]:
                executable = CLASSICAL_PYTHON if arm == "ALNS_NATIVE" else PYTHON
                commands += [f"timeout 1200s taskset -c {worker['core']} env {ENV} {executable} -B p6_extended.py {index} {arm} > {index}_{arm}.log 2>&1",
                             "code=$?", f"echo $code > {index}_{arm}.exit", "test $code -eq 0 || exit $code"]
            commands += [f"{PYTHON} -B p6_extended.py check {index} > {index}_pair.log 2>&1",
                         "code=$?", f"echo $code > {index}_pair.exit", "test $code -eq 0 || exit $code"]
        worker_name = f"worker_{worker_index}.sh"
        with sftp.open(FOLDER+"/"+worker_name, "w") as stream:
            stream.write("\n".join(commands)+"\n")
        job += [f"(bash {worker_name}; echo $? > worker_{worker_index}.exit) &", "pids+=($!)"]
    job += ['for pid in "${pids[@]}"; do wait "$pid"; done', "code=0",
            "for f in worker_*.exit; do test \"$(cat \"$f\")\" -eq 0 || code=1; done",
            "echo $code > batch.exit", "exit $code"]
    (local/"job.sh").write_bytes(("\n".join(job)+"\n").encode("utf8"))
    sftp.put(str(local/"job.sh"), FOLDER+"/job.sh")
    remote_exec(client, f"bash -n {shlex.quote(FOLDER+'/job.sh')}")
    remote_exec(client, f"tmux new-session -d -s {SESSION} {shlex.quote('bash '+FOLDER+'/job.sh')}")
    plan["status"] = "STARTED"
    (local/"plan.json").write_text(json.dumps(plan, indent=2), encoding="utf8")
    sftp.put(str(local/"plan.json"), FOLDER+"/plan.json")
    print(json.dumps(dict(batch=NAME, status="STARTED", endpoints=729, repricing=648, cores=cores, tmux=SESSION), indent=2))


def recover(sftp):
    local = HERE/NAME
    names = sftp.listdir(FOLDER)
    for name in names:
        if name.endswith((".json", ".exit", ".log")):
            sftp.get(FOLDER+"/"+name, str(local/name))
    codes = {p.name: int(p.read_text()) for p in local.glob("*.exit")}
    result = dict(batch=NAME, expected=729, endpoints=sum(n[0].isdigit() and n.endswith(".json") for n in names),
                  paired_blocks=sum(n.startswith("block_") and n.endswith(".json") for n in names),
                  repriced_files=sum(n.startswith("reprice_") and n.endswith(".json") for n in names),
                  exits=codes, checked_utc=dt.datetime.now(dt.timezone.utc).isoformat())
    (local/"status.json").write_text(json.dumps(result, indent=2), encoding="utf8")
    print(json.dumps(result, indent=2))


if __name__ == "__main__":
    with connect() as client, client.open_sftp() as sftp:
        start(client, sftp) if sys.argv[1] == "start" else recover(sftp)
