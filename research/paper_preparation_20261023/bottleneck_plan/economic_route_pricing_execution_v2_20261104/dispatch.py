"""One local deployment, one remote entry invocation, and one artifact recovery."""
from __future__ import annotations

import csv
import datetime as dt
import hashlib
import json
import os
import shlex
import time
import zipfile
from pathlib import Path

import paramiko

from control import save_progress
from entry import EXT, HERE, ROOT


REMOTE_ROOT = Path("/home/hzeng/project/MASKCO-Main")
REMOTE_EXT = REMOTE_ROOT / "C-VRP_Cold-chainVehicleRoutingProblem"
REMOTE_PACKAGE = REMOTE_ROOT / "research/paper_preparation_20261023/bottleneck_plan/economic_route_pricing_execution_v2_20261104"
REMOTE_OUT = REMOTE_EXT / "research/economic_route_pricing_20261104/attempt02"
LOCAL_OUT = EXT / "results/static_delivery/economic_route_pricing_20261104/attempt02"
CATALOG = EXT / "results/static_delivery/fixed_adapt_repeat03_20261022/checkpoint_catalog.json"
PYTHON = "/home/hzeng/envs/MASKCO_env/bin/python"
FILES = ("control.py", "decision.py", "entry.py", "master.py", "pricing.py",
         "real_worker.py", "remote_recover.py", "qualify_remote.py",
         "matrix_380_DISABLED.csv", "recipe_DISABLED.json")
STAGES = {"engineering": 3600, "qualification": 900, "load_JIT": 1800,
          "online_nominal": 22800, "matrix_overhead": 1200,
          "audit_cost": 1800, "recovery_report": 1800}


def connect():
    cfg = json.loads((ROOT / ".vscode/sftp.json").read_text(encoding="utf-8-sig"))
    client = paramiko.SSHClient()
    client.load_system_host_keys()
    client.set_missing_host_key_policy(paramiko.AutoAddPolicy())
    client.connect(cfg["host"], port=cfg.get("port", 22), username=cfg["username"],
                   password=cfg.get("password"), timeout=15, banner_timeout=20,
                   auth_timeout=20, look_for_keys=False, allow_agent=False)
    client.get_transport().set_keepalive(60)
    return client


def remote_command(client, command, deadline):
    if time.perf_counter() >= deadline:
        raise TimeoutError("remote operation stage deadline")
    _, output, error = client.exec_command(command, timeout=20)
    output.channel.settimeout(30)
    while not output.channel.exit_status_ready():
        if time.perf_counter() >= deadline:
            output.channel.close()
            raise TimeoutError("remote operation stage deadline")
        time.sleep(2)
    code = output.channel.recv_exit_status()
    stdout = output.read().decode("utf-8", "replace")
    stderr = error.read().decode("utf-8", "replace")
    if code:
        raise RuntimeError(f"remote command exited {code}: {stderr[-1500:]}")
    return stdout


def absent(sftp, path):
    try:
        sftp.stat(str(path))
    except FileNotFoundError:
        return True
    return False


def recover_artifacts(client, sftp, local, deadline):
    archive = REMOTE_OUT / "recovery/evidence.zip"
    if absent(sftp, archive):
        progress = REMOTE_OUT / "recovery/progress.json"
        if absent(sftp, progress):
            command = (f"{shlex.quote(PYTHON)} -B -X utf8 "
                       f"{shlex.quote(str(REMOTE_PACKAGE/'remote_recover.py'))} --out "
                       f"{shlex.quote(str(REMOTE_OUT))}")
            remote_command(client, command, deadline)
        else:
            raise RuntimeError("remote recovery already failed; no automatic repeat")
    if absent(sftp, archive):
        raise FileNotFoundError("remote evidence archive missing")
    local.mkdir(parents=True, exist_ok=False)
    partial = local / "evidence.zip.part"
    with sftp.open(str(archive), "rb") as source, partial.open("wb") as target:
        while True:
            if time.perf_counter() >= deadline:
                raise TimeoutError("local artifact recovery deadline")
            block = source.read(1048576)
            if not block: break
            target.write(block)
    completed = local / "evidence.zip"
    partial.replace(completed)
    with zipfile.ZipFile(completed) as packed:
        manifest = json.loads(packed.read("manifest.json"))
        if set(manifest) != set(packed.namelist()) - {"manifest.json"}:
            raise ValueError("remote artifact manifest differs from archive members")
        for name, expected in manifest.items():
            if time.perf_counter() >= deadline:
                raise TimeoutError("artifact validation deadline")
            target = local / name
            target.parent.mkdir(parents=True, exist_ok=True)
            digest = hashlib.sha256()
            with packed.open(name) as source, target.open("wb") as output:
                for block in iter(lambda: source.read(1048576), b""):
                    output.write(block)
                    digest.update(block)
            if digest.hexdigest() != expected:
                raise ValueError(f"recovered artifact differs: {name}")
    for name in ("progress.json", "recovery/progress.json", "recovery/archive_receipt.json"):
        source = REMOTE_OUT / name
        if not absent(sftp, source):
            target = local / name
            target.parent.mkdir(parents=True, exist_ok=True)
            sftp.get(str(source), str(target))
    return {"status": "PASS", "members": len(manifest), "archive_bytes": completed.stat().st_size}


def main():
    activity_file = HERE / "activity.json"
    activity = json.loads(activity_file.read_text(encoding="utf-8"))
    elapsed = (time.monotonic_ns() - activity["started_monotonic_ns"]) / 1e9
    if activity["status"] != "ENGINEERING" or elapsed >= 3600:
        raise RuntimeError("one-shot engineering stage unavailable")
    if LOCAL_OUT.exists():
        raise FileExistsError("attempt02 local recovery root already exists")
    with (HERE / "matrix_380_DISABLED.csv").open(encoding="utf-8", newline="") as stream:
        matrix = list(csv.DictReader(stream))
    if len(matrix) != 380 or any(r["enabled"] != "False" for r in matrix):
        raise ValueError("frozen 380-row matrix differs")
    catalog = json.loads(CATALOG.read_text(encoding="utf-8"))
    cp = next(row for row in catalog["checkpoints"] if row["id"] == "f0_r0")
    if cp["train_seed"] != 2000 or cp["steps"] != 1440:
        raise ValueError("f0_r0 checkpoint identity differs")
    global_deadline = time.perf_counter() + 36357.453 - elapsed
    qualification_deadline = time.perf_counter() + 900
    activity["status"] = "REMOTE_QUALIFICATION_AND_DEPLOYMENT"
    activity["engineering_elapsed_s"] = elapsed
    save_progress(activity_file, activity)
    client = None
    stage_start = time.perf_counter()
    try:
        client = connect()
        sftp = client.open_sftp()
        sftp.get_channel().settimeout(30)
        if not absent(sftp, REMOTE_OUT) or not absent(sftp, REMOTE_PACKAGE):
            raise FileExistsError("attempt02 output or v2 deployment path already exists")
        remote_command(client, f"mkdir -p {shlex.quote(str(REMOTE_PACKAGE.parent))} "
                       f"{shlex.quote(str(REMOTE_OUT.parent))}", qualification_deadline)
        sftp.mkdir(str(REMOTE_PACKAGE))
        sftp.mkdir(str(REMOTE_OUT))
        for name in FILES:
            sftp.put(str(HERE / name), str(REMOTE_PACKAGE / name))
        remote_cp = Path(cp["remote_directory"])
        with sftp.open(str(remote_cp / "checkpoint.json"), "rb") as stream:
            metadata_bytes = stream.read()
        if hashlib.sha256(metadata_bytes).hexdigest() != cp["metadata_sha256"]:
            raise ValueError("f0_r0 metadata identity differs")
        metadata = json.loads(metadata_bytes)["metadata"]
        cases = sorted({r["case"] for r in matrix})
        training_tasks = metadata["training_tasks"]
        scope = {"schema": "static-profit-scope-v1", "status": "ACTIVE_ACCESS_POLICY",
                 "scope_id": "economic-route-pricing-attempt02",
                 "allowed": [{"case": case, "fold": 0, "role": "train"} for case in cases],
                 "operations": ["initialize", "search", "infer", "warmup"],
                 "artifacts": [{"kind": "checkpoint", "path": str(remote_cp),
                                "sha256": cp["metadata_sha256"], "tasks": training_tasks}]}
        scope_file = REMOTE_OUT / "scope.json"
        local_scope = HERE / "scope_attempt02.json"
        save_progress(local_scope, scope)
        sftp.put(str(local_scope), str(scope_file))
        cpu_output = remote_command(client, "python3 -c 'import os; print(min(os.sched_getaffinity(0)))'",
                                    qualification_deadline)
        cpu = int(cpu_output.strip())
        backend = {"JAX_PLATFORMS": "cuda", "CUDA_VISIBLE_DEVICES": "0",
                   "XLA_PYTHON_CLIENT_PREALLOCATE": "false", "OMP_NUM_THREADS": "1",
                   "OPENBLAS_NUM_THREADS": "1", "MKL_NUM_THREADS": "1"}
        before_launch = (time.monotonic_ns() - activity["started_monotonic_ns"]) / 1e9
        remaining_qualification = 900 - (time.perf_counter()-stage_start)
        if remaining_qualification <= 0 or global_deadline-time.perf_counter() <= 1800:
            raise TimeoutError("qualification/deployment or global deadline before launch")
        plan_file = REMOTE_PACKAGE / "approved_plan.json"
        qualifier = [PYTHON, "-B", "-X", "utf8", str(REMOTE_PACKAGE / "qualify_remote.py"),
                     "--plan", str(plan_file)]
        recovery = [PYTHON, "-B", "-X", "utf8", str(REMOTE_PACKAGE / "remote_recover.py"),
                    "--out", str(REMOTE_OUT)]
        plan = {"enabled": True, "authorization": "AUTHORIZED_ECONOMIC_ROUTE_PRICING_V2_ONCE",
                "root": str(REMOTE_ROOT), "extension": str(REMOTE_EXT),
                "output_root": str(REMOTE_OUT), "checkpoint_directory": str(remote_cp),
                "scope_file": str(scope_file), "resource_qualification_command": qualifier,
                "recovery_command": recovery, "backend_env": backend,
                "cpu_affinity_core": cpu, "overall_seconds": 39600,
                "preparation_debit_s": 3242.547,
                "historical_preparation_upper_s": 2386,
                "historical_failed_integration_s": 856.547,
                "activity_consumed_s_before_remote": before_launch,
                "qualification_remaining_s": remaining_qualification,
                "stage_limits_s": STAGES, "matrix_rows": matrix}
        local_plan = HERE / "approved_plan_attempt02.json"
        save_progress(local_plan, plan)
        sftp.put(str(local_plan), str(plan_file))
        launch_seconds = min(global_deadline-time.perf_counter()-1800, 33900)
        if launch_seconds <= 0: raise TimeoutError("global deadline before numeric launch")
        env_words = " ".join(f"{key}={shlex.quote(value)}" for key, value in backend.items())
        command = (f"cd {shlex.quote(str(REMOTE_ROOT))} && timeout -s TERM -k 10 "
                   f"{int(launch_seconds)} taskset -c {cpu} env {env_words} "
                   f"{shlex.quote(PYTHON)} -B -X utf8 {shlex.quote(str(REMOTE_PACKAGE/'entry.py'))} "
                   f"--plan {shlex.quote(str(plan_file))} --out {shlex.quote(str(REMOTE_OUT))} "
                   f"> {shlex.quote(str(REMOTE_OUT/'worker.log'))} 2>&1")
        activity["status"] = "NUMERIC_RUNNING"
        activity["numeric_started"] = True
        activity["remote_output"] = str(REMOTE_OUT)
        activity["numeric_started_utc"] = dt.datetime.now(dt.timezone.utc).isoformat()
        save_progress(activity_file, activity)
        _, stdout, stderr = client.exec_command(command, timeout=20)
        while not stdout.channel.exit_status_ready():
            if time.perf_counter() >= global_deadline-1800:
                stdout.channel.close()
                raise TimeoutError("numeric outer deadline; remote timeout remains active")
            time.sleep(30)
        code = stdout.channel.recv_exit_status()
        activity["worker_exit_code"] = code
        activity["worker_finished_utc"] = dt.datetime.now(dt.timezone.utc).isoformat()
        save_progress(activity_file, activity)
        recovery_deadline = min(global_deadline, time.perf_counter()+1800)
        receipt = recover_artifacts(client, sftp, LOCAL_OUT, recovery_deadline)
        activity["recovery"] = receipt
        progress = json.loads((LOCAL_OUT / "progress.json").read_text(encoding="utf-8"))
        activity["status"] = progress["status"] if code == 0 else "NOT_COMPLETE"
        activity["decision"] = progress.get("decision")
        activity["completed_units"] = len(progress.get("completed", []))
        activity["new_elapsed_s"] = (time.monotonic_ns()-activity["started_monotonic_ns"])/1e9
        activity["cumulative_upper_charged_s"] = 3242.547+activity["new_elapsed_s"]
        activity["remaining_total_s"] = 39600-activity["cumulative_upper_charged_s"]
        save_progress(activity_file, activity)
        return 0 if activity["status"] == "COMPLETE" else 1
    except Exception as exc:
        activity["status"] = "NOT_COMPLETE"
        activity.setdefault("first_failure", {"type": type(exc).__name__, "message": str(exc)})
        activity["new_elapsed_s"] = (time.monotonic_ns()-activity["started_monotonic_ns"])/1e9
        activity["cumulative_upper_charged_s"] = 3242.547+activity["new_elapsed_s"]
        activity["remaining_total_s"] = 39600-activity["cumulative_upper_charged_s"]
        save_progress(activity_file, activity)
        return 1
    finally:
        if client is not None:
            client.close()


if __name__ == "__main__":
    raise SystemExit(main())
