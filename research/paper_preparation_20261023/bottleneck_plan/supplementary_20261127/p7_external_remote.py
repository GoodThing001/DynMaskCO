"""Launch the locked 26-case, three-seed external classical comparison."""
import datetime as dt
import json
import shlex
import sys

from p8_remote import TARGET, ENV, HERE
from p7_remote import PYTHON as CLASSICAL_PYTHON
from probe_remote import PROBE, connect, remote_exec, remote_python
from host_access import PYTHON

NAME = "p7_external04"
FOLDER = TARGET+"/"+NAME
SESSION = "maskco_p7_external04_20261128"
ARMS = ("ALNS", "ALNS_NATIVE", "ORDER_SPLIT", "ORDER_SPLIT_D")
SEEDS = (68401, 68402, 68403)


def start(client, sftp):
    decision = json.loads((HERE/"p7_native_dev03/decision.json").read_text())
    if decision["status"] != "LOCK_FOR_EXTERNAL_COMPARISON":
        raise ValueError("External execution requires the registered training gate")
    resources = json.loads(remote_python(client, PROBE))
    cores = [c for c in resources["eligible_cores"] if c >= 10][:13]
    if len(cores) != 13 or resources["ram_gib"] < 32 or resources["disk_gib"] < 1:
        raise RuntimeError("Thirteen available cores, 32 GiB RAM and 1 GiB disk required")
    groups = json.loads((HERE/"p8_fixed_state.json").read_text())["groups"]
    cases = [(source, case) for source in ("VRPPDL", "XTW", "RWVRP") for case in sorted(groups[source])]
    if len(cases) != 26:
        raise ValueError("Expected the registered 26-case external panel")
    workers = [dict(core=core, blocks=[]) for core in cores]
    blocks = []
    for case_index, (source, case) in enumerate(cases):
        worker = workers[case_index % len(workers)]
        for seed in SEEDS:
            index = len(blocks)
            rotate = index % len(ARMS)
            blocks.append(dict(case=case, source=source, seed=seed, core=worker["core"],
                               arms=ARMS[rotate:]+ARMS[:rotate]))
            worker["blocks"].append(index)
    local = HERE/NAME
    local.mkdir()
    sftp.mkdir(FOLDER)
    plan = dict(status="REGISTERED", batch=NAME, created_utc=dt.datetime.now(dt.timezone.utc).isoformat(),
                expected_endpoints=312, seconds=60, selected=decision["selected"], remove_count=10,
                workers=workers, resources=resources, remote=FOLDER, tmux=SESSION)
    for name, value in (("external_panel.json", blocks), ("locked_alns.json", decision), ("plan.json", plan)):
        (local/name).write_text(json.dumps(value, indent=2), encoding="utf8")
        sftp.put(str(local/name), FOLDER+"/"+name)
    for name in ("p7_external.py", "p7_native.py", "p8_wall.py", "PROTOCOL.md"):
        sftp.put(str(HERE/name), FOLDER+"/"+name)
    job = ["#!/bin/bash", f"cd {shlex.quote(FOLDER)} || exit 1",
           f"taskset -c {cores[0]} env {ENV} {PYTHON} -B p7_external.py stage > stage.log 2>&1",
           "code=$?", "echo $code > stage.exit", "test $code -eq 0 || exit $code", "pids=()"]
    for worker_index, worker in enumerate(workers):
        commands = ["#!/bin/bash", f"cd {shlex.quote(FOLDER)} || exit 1"]
        for index in worker["blocks"]:
            for arm in blocks[index]["arms"]:
                executable = CLASSICAL_PYTHON if arm.startswith("ALNS") else PYTHON
                commands += [f"timeout 300s taskset -c {worker['core']} env {ENV} {executable} -B p7_external.py {index} {arm} > {index}_{arm}.log 2>&1",
                             "code=$?", f"echo $code > {index}_{arm}.exit", "test $code -eq 0 || exit $code"]
            commands += [f"{PYTHON} -B p7_external.py check {index} > {index}_pair.log 2>&1",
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
    print(json.dumps({k: plan[k] for k in ("status", "batch", "expected_endpoints", "selected", "remote", "tmux")}, indent=2))


def recover(sftp):
    local = HERE/NAME
    names = sftp.listdir(FOLDER)
    for name in names:
        if name.endswith((".json", ".exit", ".log")):
            sftp.get(FOLDER+"/"+name, str(local/name))
    result = dict(batch=NAME, expected=312, endpoints=sum(n[0].isdigit() and n.endswith(".json") for n in names),
                  paired_blocks=sum(n.startswith("block_") and n.endswith(".json") for n in names),
                  exits={p.name: int(p.read_text()) for p in local.glob("*.exit")},
                  checked_utc=dt.datetime.now(dt.timezone.utc).isoformat())
    (local/"status.json").write_text(json.dumps(result, indent=2), encoding="utf8")
    print(json.dumps(result, indent=2))


if __name__ == "__main__":
    with connect() as client, client.open_sftp() as sftp:
        start(client, sftp) if sys.argv[1] == "start" else recover(sftp)
