"""Launch and recover the registered same-mechanism ranking diagnostic."""
import datetime as dt
import json
import shlex
import sys

from p8_remote import TARGET, ENV, HERE
from probe_remote import PROBE, connect, remote_exec, remote_python
from host_access import PYTHON

NAME = "rankbudget01"
FOLDER = TARGET+"/"+NAME
SESSION = "maskco_p8_rankbudget01_20261128"
SEEDS = (68201, 68202, 68203)


def start(client, sftp):
    resources = json.loads(remote_python(client, PROBE))
    cores = resources["eligible_cores"][:9]
    if len(cores) != 9 or resources["ram_gib"] < 24 or resources["disk_gib"] < 1:
        raise RuntimeError("Nine available physical cores, 24 GiB RAM and 1 GiB disk required")
    if not all(resources["checkpoints"].values()):
        raise RuntimeError("Registered checkpoint unavailable")
    base = json.loads((HERE/"wall01/wall_panel.json").read_text())
    blocks = []
    workers = []
    for case_index, (case, core) in enumerate(zip(base, cores)):
        indices = []
        for seed in SEEDS:
            indices.append(len(blocks))
            blocks.append(dict(source=case["source"], case=case["case"], seed=seed,
                               core=core, case_index=case_index))
        workers.append(dict(core=core, blocks=indices))
    local = HERE/NAME
    local.mkdir()
    sftp.mkdir(FOLDER)
    plan = dict(batch=NAME, created_utc=dt.datetime.now(dt.timezone.utc).isoformat(),
                status="REGISTERED", expected_endpoints=432, wall_seconds=60,
                work_epochs=20, work_iterations=87040, work_protection_s=300,
                workers=workers, resources=resources, remote=FOLDER, tmux=SESSION)
    for name, value in (("rank_panel.json", blocks), ("plan.json", plan)):
        (local/name).write_text(json.dumps(value, indent=2), encoding="utf8")
        sftp.put(str(local/name), FOLDER+"/"+name)
    for name in ("p8_wall.py", "p8_rank.py", "p8_rank_solver.py", "PROTOCOL.md"):
        sftp.put(str(HERE/name), FOLDER+"/"+name)
    job = ["#!/bin/bash", f"cd {shlex.quote(FOLDER)} || exit 1",
           f"{PYTHON} -B p8_rank.py stage > stage.log 2>&1",
           "code=$?", "echo $code > stage.exit", "test $code -eq 0 || exit $code", "pids=()"]
    for worker_index, worker in enumerate(workers):
        commands = ["#!/bin/bash", f"cd {shlex.quote(FOLDER)} || exit 1"]
        for index in worker["blocks"]:
            commands += [f"timeout 3600s taskset -c {worker['core']} env {ENV} {PYTHON} -B p8_rank.py {index} > {index}.log 2>&1",
                         "code=$?", f"echo $code > {index}.exit", "test $code -eq 0 || exit $code"]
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
    print(json.dumps({k: plan[k] for k in ("batch", "status", "expected_endpoints", "workers", "remote", "tmux")}, indent=2))


def status(sftp, recover):
    local = HERE/NAME
    names = sorted(sftp.listdir(FOLDER))
    endpoints = [name for name in names if name.endswith(".json") and name[0].isdigit()]
    codes = {}
    tails = {}
    for name in names:
        if name.endswith(".exit"):
            with sftp.open(FOLDER+"/"+name) as stream:
                codes[name] = int(stream.read())
        if recover and (name in endpoints or name.endswith((".exit", ".log"))):
            sftp.get(FOLDER+"/"+name, str(local/name))
        if name.endswith(".log") and name.replace(".log", ".exit") not in names:
            with sftp.open(FOLDER+"/"+name) as stream:
                stream.seek(max(0, stream.stat().st_size-500))
                tails[name] = stream.read().decode("utf8", errors="replace")
    result = dict(batch=NAME, endpoints=len(endpoints), expected=432, exits=codes,
                  active_log_tails=tails, checked_utc=dt.datetime.now(dt.timezone.utc).isoformat())
    (local/"status.json").write_text(json.dumps(result, indent=2), encoding="utf8")
    print(json.dumps(result, indent=2))


if __name__ == "__main__":
    with connect() as client, client.open_sftp() as sftp:
        if sys.argv[1] == "start":
            start(client, sftp)
        elif sys.argv[1] in ("status", "recover"):
            status(sftp, sys.argv[1] == "recover")
        else:
            raise ValueError(sys.argv[1])
