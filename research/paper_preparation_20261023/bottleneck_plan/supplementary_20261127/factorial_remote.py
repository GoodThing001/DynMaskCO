"""Register, launch and recover the finite four-arm confirmation."""
import datetime as dt
import json
import shlex
import sys

from p8_remote import TARGET, ENV, HERE
from probe_remote import PROBE, connect, remote_exec, remote_python
from host_access import PYTHON

NAME = "factorial_confirm01"
FOLDER = TARGET + "/" + NAME
SESSION = "maskco_factorial_confirm01_20261129"
ARMS = ("HYBRID_D", "HYBRID", "ORDER_SPLIT_D", "ORDER_SPLIT")
SEEDS = (68701, 68702, 68703)


def start(client, sftp):
    resources = json.loads(remote_python(client, PROBE.replace("interval=2", "interval=5")))
    cores = resources["eligible_cores"][:13]
    if len(cores) != 13 or resources["ram_gib"] < 32 or resources["disk_gib"] < 1:
        raise RuntimeError(f"Thirteen available physical cores, 32 GiB RAM and 1 GiB disk required: {resources}")
    if not resources["checkpoints"]["f0_r0"]:
        raise RuntimeError("Frozen f0_r0 is unavailable")
    groups = json.loads((HERE / "p8_fixed_state.json").read_text())["groups"]
    cases = [(s, c) for s in ("VRPPDL", "XTW", "RWVRP") for c in sorted(groups[s])]
    if len(cases) != 26:
        raise ValueError("Expected the registered 26-case panel")
    workers = [dict(core=c, blocks=[]) for c in cores]
    blocks = []
    for case_index, (source, case) in enumerate(cases):
        worker = workers[case_index % len(workers)]
        for seed in SEEDS:
            index = len(blocks)
            rotate = index % len(ARMS)
            blocks.append(dict(source=source, case=case, seed=seed, core=worker["core"],
                               arms=ARMS[rotate:] + ARMS[:rotate]))
            worker["blocks"].append(index)
    local = HERE / NAME
    local.mkdir()
    sftp.mkdir(FOLDER)
    plan = dict(status="REGISTERED", batch=NAME, created_utc=dt.datetime.now(dt.timezone.utc).isoformat(),
                expected_endpoints=312, expected_blocks=78, seconds=60, seeds=SEEDS, arms=ARMS,
                checkpoint="f0_r0", workers=workers, resources=resources, remote=FOLDER, tmux=SESSION,
                primary=["ORDER_SPLIT-HYBRID", "ORDER_SPLIT_D-HYBRID_D"],
                secondary=["HYBRID-HYBRID_D", "ORDER_SPLIT-ORDER_SPLIT_D", "interaction"],
                bootstrap_draws=10000, bootstrap_seed=68799, resampling_unit="case_within_source",
                aggregation="seed mean, case mean within source, equal source mean")
    for name, value in (("panel.json", blocks), ("plan.json", plan)):
        (local / name).write_text(json.dumps(value, indent=2), encoding="utf8")
        sftp.put(str(local / name), FOLDER + "/" + name)
    for name in ("factorial_confirm.py", "PROTOCOL.md"):
        sftp.put(str(HERE / name), FOLDER + "/" + name)
    job = ["#!/bin/bash", f"cd {shlex.quote(FOLDER)} || exit 1",
           f"taskset -c {cores[0]} env {ENV} {PYTHON} -B factorial_confirm.py stage > stage.log 2>&1",
           "code=$?", "echo $code > stage.exit", "test $code -eq 0 || exit $code", "pids=()"]
    for wi, worker in enumerate(workers):
        commands = ["#!/bin/bash", f"cd {shlex.quote(FOLDER)} || exit 1"]
        for index in worker["blocks"]:
            commands += [f"timeout 1200s taskset -c {worker['core']} env {ENV} {PYTHON} -B factorial_confirm.py {index} > {index}.log 2>&1",
                         "code=$?", f"echo $code > {index}.exit", "test $code -eq 0 || exit $code"]
        worker_name = f"worker_{wi}.sh"
        (local / worker_name).write_bytes(("\n".join(commands) + "\n").encode("utf8"))
        sftp.put(str(local / worker_name), FOLDER + "/" + worker_name)
        job += [f"(bash {worker_name}; echo $? > worker_{wi}.exit) &", "pids+=($!)"]
    job += ['for pid in "${pids[@]}"; do wait "$pid"; done', "code=0",
            'for f in worker_*.exit; do test "$(cat "$f")" -eq 0 || code=1; done',
            "echo $code > batch.exit", "exit $code"]
    (local / "job.sh").write_bytes(("\n".join(job) + "\n").encode("utf8"))
    sftp.put(str(local / "job.sh"), FOLDER + "/job.sh")
    remote_exec(client, f"bash -n {shlex.quote(FOLDER + '/job.sh')}")
    remote_exec(client, f"tmux new-session -d -s {SESSION} {shlex.quote('bash ' + FOLDER + '/job.sh')}")
    plan["status"] = "STARTED"
    (local / "plan.json").write_text(json.dumps(plan, indent=2), encoding="utf8")
    sftp.put(str(local / "plan.json"), FOLDER + "/plan.json")
    print(json.dumps({k: plan[k] for k in ("status", "batch", "expected_endpoints", "workers", "remote", "tmux")}))


def recover(sftp):
    local = HERE / NAME
    names = sftp.listdir(FOLDER)
    for name in names:
        if name.endswith((".json", ".exit", ".log", ".py", ".cpp")):
            sftp.get(FOLDER + "/" + name, str(local / name))
    codes = {p.name: int(p.read_text()) for p in local.glob("*.exit")}
    result = dict(batch=NAME, expected=312, endpoints=sum(n[0].isdigit() and n.endswith(".json") for n in names),
                  paired_blocks=sum(n.startswith("block_") and n.endswith(".json") for n in names),
                  batch_exit=codes.get("batch.exit"), completed_workers=sum(n.startswith("worker_") for n in codes),
                  failures={n: v for n, v in codes.items() if v != 0},
                  checked_utc=dt.datetime.now(dt.timezone.utc).isoformat())
    (local / "status.json").write_text(json.dumps(result, indent=2), encoding="utf8")
    print(json.dumps(result))


if __name__ == "__main__":
    with connect() as client, client.open_sftp() as sftp:
        start(client, sftp) if sys.argv[1] == "start" else recover(sftp)
