"""Run and collect the registered full-framework P8 search-seed replication."""
import datetime as dt
import json
import shlex
import sys

from p8_remote import TARGET, ENV, HERE
from probe_remote import PROBE, connect, remote_exec, remote_python
from host_access import PYTHON

NAME = "fullwall02r1"
FOLDER = TARGET + "/" + NAME
SESSION = "maskco_p8_fullwall02r1_20261128"
SEEDS = (68101, 68102, 68103)
ARMS = ("distance", "economy", "f0_r0", "f0_r1", "f0_r2")


def start(client, sftp):
    resources = json.loads(remote_python(client, PROBE))
    active = json.loads(remote_python(client, """
import json, psutil
rows=[]
for p in psutil.process_iter(['pid','cmdline']):
    args=p.info['cmdline'] or []
    if any(x.endswith('p8_wall.py') for x in args):
        rows.append({'pid':p.pid,'cmdline':args})
print(json.dumps(rows))
"""))
    if active:
        raise RuntimeError(f"P8 worker already active: {active}")
    cores = resources["eligible_cores"][:9]
    if len(cores) != 9 or resources["ram_gib"] < 24 or resources["disk_gib"] < 1:
        raise RuntimeError("Nine available physical cores, 24 GiB RAM and 1 GiB disk required")
    if not all(resources["checkpoints"].values()):
        raise RuntimeError("A registered checkpoint is unavailable")
    base = json.loads((HERE / "wall01/wall_panel.json").read_text())
    blocks = []
    workers = []
    for case_index, (case, core) in enumerate(zip(base, cores)):
        indices = []
        for seed in SEEDS:
            indices.append(len(blocks))
            blocks.append(dict(source=case["source"], case=case["case"], seed=seed,
                               core=core, case_index=case_index))
        workers.append(dict(core=core, blocks=indices))
    local = HERE / NAME
    local.mkdir()
    sftp.mkdir(FOLDER)
    plan = dict(batch=NAME, created_utc=dt.datetime.now(dt.timezone.utc).isoformat(),
                status="REGISTERED", expected_endpoints=len(blocks)*len(ARMS),
                seconds=60, arms=ARMS, workers=workers, resources=resources,
                remote=FOLDER, tmux=SESSION)
    for name, value in (("wall_panel.json", blocks), ("plan.json", plan)):
        (local/name).write_text(json.dumps(value, indent=2), encoding="utf8")
        sftp.put(str(local/name), FOLDER+"/"+name)
    sftp.put(str(HERE/"p8_wall.py"), FOLDER+"/p8_wall.py")
    sftp.put(str(HERE/"PROTOCOL.md"), FOLDER+"/PROTOCOL.md")
    job = ["#!/bin/bash", f"cd {shlex.quote(FOLDER)} || exit 1",
           f"{PYTHON} -B p8_wall.py stage > stage.log 2>&1",
           "stage_exit=$?", "echo $stage_exit > stage.exit",
           "test $stage_exit -eq 0 || exit $stage_exit", "pids=()"]
    for worker_index, worker in enumerate(workers):
        commands = ["#!/bin/bash", f"cd {shlex.quote(FOLDER)} || exit 1"]
        for index in worker["blocks"]:
            commands.extend([
                f"timeout 1500s taskset -c {worker['core']} env {ENV} {PYTHON} -B p8_wall.py {index} > {index}.log 2>&1",
                "code=$?", f"echo $code > {index}.exit", "test $code -eq 0 || exit $code"])
        worker_name = f"worker_{worker_index}.sh"
        with sftp.open(FOLDER+"/"+worker_name, "w") as stream:
            stream.write("\n".join(commands)+"\n")
        job.extend([f"(bash {worker_name}; echo $? > worker_{worker_index}.exit) &", "pids+=($!)"])
    job.extend(['for pid in "${pids[@]}"; do wait "$pid"; done', "code=0",
                "for f in worker_*.exit; do test \"$(cat \"$f\")\" -eq 0 || code=1; done",
                "echo $code > batch.exit", "exit $code"])
    (local/"job.sh").write_bytes(("\n".join(job)+"\n").encode("utf8"))
    sftp.put(str(local/"job.sh"), FOLDER+"/job.sh")
    remote_exec(client, f"bash -n {shlex.quote(FOLDER+'/job.sh')}")
    remote_exec(client, f"tmux new-session -d -s {SESSION} {shlex.quote('bash '+FOLDER+'/job.sh')}")
    plan["status"] = "STARTED"
    (local/"plan.json").write_text(json.dumps(plan, indent=2), encoding="utf8")
    sftp.put(str(local/"plan.json"), FOLDER+"/plan.json")
    print(json.dumps(plan, indent=2))


def status(sftp, recover=False):
    local = HERE/NAME
    names = sorted(sftp.listdir(FOLDER))
    endpoints = [name for name in names if name.endswith(".json") and name[0].isdigit()]
    codes = {}
    for name in names:
        if name.endswith(".exit"):
            with sftp.open(FOLDER+"/"+name) as stream:
                codes[name] = int(stream.read())
        if recover and (name in endpoints or name.endswith((".log", ".exit"))):
            sftp.get(FOLDER+"/"+name, str(local/name))
    tails = {}
    for name in names:
        if name.endswith(".log") and name.replace(".log", ".exit") not in names:
            with sftp.open(FOLDER+"/"+name) as stream:
                stream.seek(max(0, stream.stat().st_size-500))
                tails[name] = stream.read().decode("utf8", errors="replace")
    summary = dict(batch=NAME, endpoints=len(endpoints), expected=135,
                   exits=codes, active_log_tails=tails,
                   checked_utc=dt.datetime.now(dt.timezone.utc).isoformat())
    (local/"status.json").write_text(json.dumps(summary, indent=2), encoding="utf8")
    print(json.dumps(summary, indent=2))


if __name__ == "__main__":
    with connect() as client, client.open_sftp() as sftp:
        if sys.argv[1] == "start":
            start(client, sftp)
        elif sys.argv[1] in ("status", "recover"):
            status(sftp, sys.argv[1] == "recover")
        else:
            raise ValueError(sys.argv[1])
