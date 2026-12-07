"""Attempt04 transport around the single numerical entry.py worker."""
from __future__ import annotations

import argparse
import csv
import datetime as dt
import hashlib
import json
import os
import shlex
import time
import zipfile
from pathlib import Path, PurePosixPath

from control import save_progress
from entry import EXT, HERE, ROOT
from timing import bounded_call


REMOTE_ROOT = PurePosixPath("/home/hzeng/project/MASKCO-Main")
REMOTE_EXT = REMOTE_ROOT / "C-VRP_Cold-chainVehicleRoutingProblem"
REMOTE_PACKAGE = REMOTE_ROOT / "research/paper_preparation_20261023/bottleneck_plan/economic_route_pricing_attempt06_20261105"
REMOTE_OUT = REMOTE_EXT / "research/economic_route_pricing_20261104/attempt06"
LOCAL_OUT = EXT / "results/static_delivery/economic_route_pricing_20261104/attempt06"
CATALOG = EXT / "results/static_delivery/fixed_adapt_repeat03_20261022/checkpoint_catalog.json"
PYTHON = "/home/hzeng/envs/MASKCO_env/bin/python"
AUTHORIZATION = "AUTHORIZED_ECONOMIC_ROUTE_PRICING_ATTEMPT06_ONCE"
FILES = ("remote_recover.py", "supervise.py", "control.py", "decision.py", "entry.py", "master.py", "pricing.py",
         "real_worker.py", "qualify_remote.py", "timing.py", "matrix_380_DISABLED.csv", "recipe_DISABLED.json",
         "action_calibration_mechanism_v2.py", "action_calibration_quota_v2.py",
         "action_calibration_search.py", "action_calibration_vectorized.py",
         "economic_destroy_selection.py", "economic_destroy_worker.py",
         "economic_shortlist_phaseA.py", "economic_shortlist_phaseB.py",
         "experiment_scope.py", "checkpoint_source.py", "profit_core.py", "profit_neural.py",
         "profit_search.py", "timed_search.py")
BACKEND = {"JAX_PLATFORMS": "cuda", "CUDA_VISIBLE_DEVICES": "0",
           "XLA_PYTHON_CLIENT_PREALLOCATE": "false", "OMP_NUM_THREADS": "1",
           "OPENBLAS_NUM_THREADS": "1", "MKL_NUM_THREADS": "1"}


def posix(path):
    value = str(path)
    if not value.startswith("/") or "\\" in value:
        raise ValueError(f"remote path must be POSIX absolute: {value}")
    return value


def quote(path):
    return shlex.quote(posix(path))


def fixed_inputs(package=HERE):
    with (package / "matrix_380_DISABLED.csv").open(encoding="utf-8", newline="") as stream:
        matrix = list(csv.DictReader(stream))
    if len(matrix) != 380 or any(r["enabled"] != "False" for r in matrix):
        raise ValueError("disabled 380-row matrix differs")
    catalog = json.loads(CATALOG.read_text(encoding="utf-8"))
    checkpoint = next(r for r in catalog["checkpoints"] if r["id"] == "f0_r0")
    if checkpoint["train_seed"] != 2000 or checkpoint["steps"] != 1440:
        raise ValueError("f0_r0 final checkpoint identity differs")
    if {r["arm"] for r in matrix} != {"B60", "G", "P", "Z", "ALNS60"}:
        raise ValueError("frozen five arms differ")
    return matrix, checkpoint


def scope_for(matrix, checkpoint, metadata_bytes, *, active):
    if hashlib.sha256(metadata_bytes).hexdigest() != checkpoint["metadata_sha256"]:
        raise ValueError("f0_r0 checkpoint metadata differs")
    training = json.loads(metadata_bytes)["metadata"]["training_tasks"]
    cases = sorted({r["case"] for r in matrix})
    if len(cases) != 38:
        raise ValueError("frozen train cases differ")
    directory = PurePosixPath(checkpoint["remote_directory"])
    artifact = directory / "checkpoint.json"
    return {"schema": "static-profit-scope-v1",
            "status": "ACTIVE_ACCESS_POLICY" if active else "LOCAL_ACCEPTANCE_ONLY",
            "scope_id": "economic-route-pricing-attempt06",
            "allowed": [{"case": case, "fold": 0, "role": "train"} for case in cases],
            "operations": ["initialize", "search", "infer", "warmup"],
            "artifacts": [{"kind": "checkpoint", "path": posix(artifact),
                           "sha256": checkpoint["metadata_sha256"], "tasks": training}]}


def plan_for(matrix, checkpoint, scope_path, cpu, elapsed_before_worker,
             qualification_remaining, engineering_actual_s):
    remaining = 39600 - 8540.1606532 - elapsed_before_worker
    unspent_engineering = 35.188
    if not 0 <= engineering_actual_s <= 600 or elapsed_before_worker < engineering_actual_s:
        raise ValueError("attempt06 preparation cost outside approved envelope")
    numeric_remaining = remaining - unspent_engineering
    if unspent_engineering < 0 or numeric_remaining <= 1800 or qualification_remaining <= 0:
        raise TimeoutError("no protected time remains before worker launch")
    return {"enabled": True, "authorization": AUTHORIZATION,
            "root": posix(REMOTE_ROOT), "extension": posix(REMOTE_EXT),
            "output_root": posix(REMOTE_OUT), "scope_file": posix(scope_path),
            "checkpoint_directory": checkpoint["remote_directory"],
            "checkpoint_metadata_sha256": checkpoint["metadata_sha256"],
            "checkpoint_reference": checkpoint,
            "backend_env": BACKEND, "cpu_affinity_core": cpu,
            "resource_qualification_command": [PYTHON, "-B", "-X", "utf8",
                posix(REMOTE_PACKAGE / "qualify_remote.py"), "--plan",
                posix(REMOTE_PACKAGE / "qualification_plan.json")],
            "qualification_receipt": posix(REMOTE_OUT / "qualification.json"),
            "historical_debit_s": 8540.1606532,
            "new_activity_elapsed_before_worker_s": elapsed_before_worker,
            "remaining_total_s_at_worker_start": remaining,
            "unspent_engineering_s": unspent_engineering,
            "numeric_remaining_s_at_worker_start": numeric_remaining,
            "qualification_remaining_s": qualification_remaining,
            "overall_seconds": 39600, "matrix_rows": matrix,
            "limits_s": {"qualification": 681.5952048, "load_JIT": 1800, "online_nominal": 22800,
                         "matrix_overhead": 1200, "post_audit_and_cost": 1800,
                         "pack_download_report": 1800}}


def job_script(plan, seconds):
    out = REMOTE_OUT
    env = " ".join(f"{key}={shlex.quote(value)}" for key, value in BACKEND.items())
    worker = (f"env {env} {shlex.quote(PYTHON)} -B -X utf8 "
              f"{quote(REMOTE_PACKAGE/'supervise.py')} "
              f"--entry {quote(REMOTE_PACKAGE/'entry.py')} "
              f"--plan {quote(REMOTE_PACKAGE/'approved_plan.json')} --out {quote(out)} "
              f"--cpu {plan['cpu_affinity_core']} --seconds {int(seconds)}")
    lines = ["#!/bin/bash", "set -u", f"cd {quote(REMOTE_ROOT)}",
             worker, "rc=$?",
             "exit \"$rc\"", ""]
    data = "\n".join(lines).encode("utf-8")
    if b"\r" in data:
        raise ValueError("job script must use LF")
    return data


def verify_archive(archive_path: Path, destination: Path):
    with zipfile.ZipFile(archive_path) as packed:
        manifest = json.loads(packed.read("manifest.json"))
        if set(manifest) != set(packed.namelist()) - {"manifest.json"}:
            raise ValueError("archive member inventory differs")
        for name, expected in manifest.items():
            target = destination / name
            target.parent.mkdir(parents=True, exist_ok=True)
            digest = hashlib.sha256()
            with packed.open(name) as source, target.open("xb") as output:
                for block in iter(lambda: source.read(1048576), b""):
                    digest.update(block)
                    output.write(block)
            if digest.hexdigest() != expected:
                raise ValueError(f"archive member differs: {name}")
    return {"status": "PASS", "members": len(manifest),
            "archive_bytes": archive_path.stat().st_size}


def run_attempt(ops, *, package=HERE, activity_path, local_out=LOCAL_OUT, clock=time.perf_counter,
                sleep=time.sleep, active_scope=True):
    """Execute one authorized batch; injected transport is used by local acceptance."""
    activity = json.loads(Path(activity_path).read_text(encoding="utf-8"))
    started = clock()
    global_deadline = started + 39600 - 8540.1606532 - 35.188 - activity["engineering_actual_s"]
    qualification_deadline = started + 681.5952048
    state = {"status": "RUNNING", "phase": "preflight", "first_failure": None,
             "recovery_failure": None, "worker_exit_code": None, "recovery": "NOT_APPLICABLE"}
    deployed = False
    launched = False
    stopped = True
    recovery_deadline = None
    worker_started = None
    save_progress(activity_path, {**activity, **state})
    try:
        if local_out.exists():
            raise FileExistsError("attempt06 local result directory already exists")
        matrix, checkpoint = fixed_inputs(package)
        state["phase"] = "deployment"
        save_progress(activity_path, {**activity, **state})
        ops.connect(min(65, qualification_deadline-clock()))
        if (ops.exists(REMOTE_OUT, qualification_deadline-clock()) or
                ops.exists(REMOTE_PACKAGE, qualification_deadline-clock())):
            raise FileExistsError("attempt06 remote output or package already exists")
        ops.mkdir(REMOTE_OUT, qualification_deadline-clock())
        deployed = True
        ops.mkdir(REMOTE_PACKAGE, qualification_deadline-clock())
        for name in FILES:
            ops.put_file(package/name, REMOTE_PACKAGE/name, qualification_deadline-clock())
        checkpoint_directory = PurePosixPath(checkpoint["remote_directory"])
        metadata = ops.read_bytes(checkpoint_directory/"checkpoint.json", qualification_deadline-clock())
        scope = scope_for(matrix, checkpoint, metadata, active=active_scope)
        scope_path = REMOTE_OUT/"scope.json"
        ops.put_bytes(json.dumps(scope, ensure_ascii=False).encode("utf-8"),
                      scope_path, qualification_deadline-clock())
        cpu = ops.cpu(qualification_deadline-clock())
        ops.roundtrip(REMOTE_OUT, qualification_deadline-clock())
        elapsed = activity["engineering_actual_s"] + (clock()-started)
        plan = plan_for(matrix, checkpoint, scope_path, cpu, elapsed,
                        qualification_deadline-clock(), activity["engineering_actual_s"])
        ops.put_bytes(json.dumps(plan, ensure_ascii=False).encode("utf-8"),
                      REMOTE_PACKAGE/"qualification_plan.json", qualification_deadline-clock())
        state["phase"] = "qualification"
        save_progress(activity_path, {**activity, **state})
        ops.qualify(plan, qualification_deadline-clock())
        state["qualification"] = "PASS"
        state["qualification_elapsed_s"] = clock()-started
        elapsed = activity["engineering_actual_s"] + (clock()-started)
        plan = plan_for(matrix, checkpoint, scope_path, cpu, elapsed,
                        qualification_deadline-clock(), activity["engineering_actual_s"])
        ops.put_bytes(json.dumps(plan, ensure_ascii=False).encode("utf-8"),
                      REMOTE_PACKAGE/"approved_plan.json", qualification_deadline-clock())
        worker_seconds = min(global_deadline-clock()-1800, plan["numeric_remaining_s_at_worker_start"]-1800)
        if worker_seconds < 1800 + 22800 + 1200 + 1800:
            raise TimeoutError("fixed matrix and mandatory worker closure do not fit before recovery reserve")
        ops.put_bytes(job_script(plan, worker_seconds), REMOTE_OUT/"job.sh",
                      qualification_deadline-clock())
        state["phase"] = "worker"
        save_progress(activity_path, {**activity, **state})
        launched, stopped = True, False
        ops.launch(REMOTE_OUT/"job.sh", qualification_deadline-clock())
        worker_started = clock()
        code = ops.wait_worker(global_deadline-1800, clock=clock, sleep=sleep)
        state["worker_elapsed_s"] = clock()-worker_started
        stopped = ops.ensure_stopped(REMOTE_OUT, min(60, global_deadline-clock()))
        if not stopped:
            raise RuntimeError("attempt06 worker exit not confirmed")
        state["worker_exit_code"] = code
        if code != 0:
            raise RuntimeError(f"worker exited {code}")
    except Exception as exc:
        state["first_failure"] = {"type": type(exc).__name__, "message": str(exc),
                                  "phase": state["phase"]}
        state["status"] = "NOT_COMPLETE"
    finally:
        if deployed:
            recovery_started = clock()
            recovery_deadline = min(global_deadline, recovery_started+1800)
            try:
                ops.restore(recovery_deadline-clock())
                if launched and not stopped:
                    stopped = ops.ensure_stopped(REMOTE_OUT, min(60, recovery_deadline-clock()))
                if not stopped:
                    raise RuntimeError("worker exit not confirmed; recovery deferred")
                if not launched:
                    ops.put_bytes(b"NOT_STARTED\n", REMOTE_OUT/"worker.exit",
                                  recovery_deadline-clock())
                state["phase"] = "recovery"
                ops.pack(REMOTE_OUT, recovery_deadline-clock())
                local_out.mkdir(parents=True, exist_ok=False)
                archive = local_out/"evidence.zip"
                ops.download(REMOTE_OUT/"recovery/evidence.zip", archive,
                             recovery_deadline-clock())
                receipt = verify_archive(archive, local_out)
                progress_path = local_out/"progress.json"
                if launched:
                    if not progress_path.is_file():
                        state["worker_progress"] = "UNKNOWN"
                        state["first_failure"] = state["first_failure"] or {
                            "type": "MissingFinalProgress", "message": "worker progress absent from evidence"}
                        state["status"] = "NOT_COMPLETE"
                    else:
                        progress = json.loads(progress_path.read_text(encoding="utf-8"))
                        if progress.get("phase") != "closed":
                            raise ValueError("worker final progress absent from archive")
                        state["business_decision"] = progress.get("decision")
                        state["completed_units"] = len(progress.get("completed", []))
                        if progress.get("status") != "WORKER_COMPLETE":
                            state["worker_failure"] = progress.get("stop_reason")
                            if state["worker_failure"]:
                                state["first_failure"] = state["worker_failure"]
                            state["status"] = "NOT_COMPLETE"
                        elif (state["first_failure"] is None and state["completed_units"] == 380
                              and progress.get("cost_reconstruction", {}).get("status") == "PASS"
                              and progress.get("decision", {}).get("status") in
                              ("PASS_DEVELOPMENT_RULE", "STOP_FIXED_RECIPE")):
                            state["status"] = "COMPLETE"
                        else:
                            state["status"] = "NOT_COMPLETE"
                state["recovery"] = receipt
                save_progress(local_out/"transport_receipt.json",
                              {"status": "PASS", "receipt": receipt,
                               "worker_exit_code": state["worker_exit_code"]})
            except Exception as exc:
                state["recovery_failure"] = {"type": type(exc).__name__, "message": str(exc)}
                state["status"] = "NOT_COMPLETE"
            finally:
                state["recovery_elapsed_s"] = clock()-recovery_started
                ops.close()
        else:
            ops.close()
        state["phase"] = "closed"
        if worker_started is not None and "worker_elapsed_s" not in state:
            state["worker_elapsed_s"] = clock()-worker_started
        if recovery_deadline is not None and clock() >= recovery_deadline:
            state["recovery_failure"] = state["recovery_failure"] or {
                "type": "BudgetLimitExceeded", "message": "shared pack/download/report deadline"}
            state["status"] = "NOT_COMPLETE"
        state["execution_elapsed_s"] = clock()-started
        state["new_activity_elapsed_s"] = activity["engineering_actual_s"] + state["execution_elapsed_s"]
        state["cumulative_upper_charged_s"] = 8540.1606532 + state["new_activity_elapsed_s"]
        state["remaining_total_s"] = 39600 - state["cumulative_upper_charged_s"]
        save_progress(activity_path, {**activity, **state})
    return state


class ParamikoOps:
    def __init__(self):
        self.client = None
        self.sftp = None

    def connect(self, seconds):
        import paramiko
        config = json.loads((ROOT/".vscode/sftp.json").read_text(encoding="utf-8-sig"))
        client = paramiko.SSHClient()
        client.load_system_host_keys()
        client.set_missing_host_key_policy(paramiko.AutoAddPolicy())
        def enter():
            client.connect(config["host"], port=config.get("port", 22),
                           username=config["username"], password=config.get("password"),
                           timeout=15, banner_timeout=20, auth_timeout=20,
                           look_for_keys=False, allow_agent=False)
            return client.open_sftp()
        self.sftp = bounded_call(enter, seconds, client.close, "SSH/SFTP connect")
        self.client = client
        client.get_transport().set_keepalive(60)
        self.sftp.get_channel().settimeout(30)

    def close(self):
        if self.sftp: self.sftp.close()
        if self.client: self.client.close()

    def restore(self, seconds):
        if (self.client and self.sftp and self.client.get_transport()
                and self.client.get_transport().is_active()
                and not self.sftp.get_channel().closed):
            return
        self.close()
        self.client = self.sftp = None
        self.connect(seconds)

    def run(self, command, seconds):
        def invoke():
            _, out, err = self.client.exec_command(command, timeout=min(20, seconds))
            stdout = out.read().decode("utf-8", "replace")
            stderr = err.read().decode("utf-8", "replace")
            return out.channel.recv_exit_status(), stdout, stderr
        code, stdout, stderr = bounded_call(invoke, seconds, self.close, "SSH command")
        if code:
            raise RuntimeError(f"remote command exited {code}: {stderr[-1500:]}")
        return stdout

    def exists(self, path, seconds):
        def check():
            try: self.sftp.stat(posix(path))
            except FileNotFoundError: return False
            return True
        return bounded_call(check, seconds, self.close, "SFTP existence")

    def mkdir(self, path, seconds):
        self.run(f"mkdir -p {quote(path.parent)} && mkdir {quote(path)}", seconds)

    def put_file(self, local, remote, seconds):
        bounded_call(lambda: self.sftp.put(str(local), posix(remote)), seconds,
                     self.close, "SFTP upload")

    def put_bytes(self, data, remote, seconds):
        def write():
            with self.sftp.open(posix(remote), "wb") as target: target.write(data)
        bounded_call(write, seconds, self.close, "SFTP write")

    def read_bytes(self, remote, seconds):
        def read():
            with self.sftp.open(posix(remote), "rb") as source: return source.read()
        return bounded_call(read, seconds, self.close, "SFTP read")

    def cpu(self, seconds):
        return int(self.run("python3 -c 'import os;print(min(os.sched_getaffinity(0)))'", seconds).strip())

    def roundtrip(self, out, seconds):
        marker = out/"transport_roundtrip.txt"
        self.put_bytes(b"attempt06-local-roundtrip\n", marker, seconds)
        if self.read_bytes(marker, seconds) != b"attempt06-local-roundtrip\n":
            raise ValueError("remote transport roundtrip differs")

    def qualify(self, plan, seconds):
        env = " ".join(f"{k}={shlex.quote(v)}" for k,v in BACKEND.items())
        command = (f"taskset -c {plan['cpu_affinity_core']} env {env} "
                   + " ".join(shlex.quote(x) for x in plan["resource_qualification_command"]))
        self.run(command, seconds)
        receipt = json.loads(self.read_bytes(REMOTE_OUT/"qualification.json", seconds))
        if receipt.get("status") != "PASS":
            raise RuntimeError("remote qualification receipt is not PASS")

    def launch(self, job, seconds):
        deadline = time.perf_counter() + seconds
        self.run("tmux new-session -d -s maskco_economic_route_pricing_attempt06 "
                 + shlex.quote("bash "+posix(job)), seconds)
        while time.perf_counter() < deadline:
            remaining = deadline-time.perf_counter()
            if (self.exists(REMOTE_OUT/"worker.pid", remaining) or
                    self.exists(REMOTE_OUT/"worker.exit", remaining)):
                return
            time.sleep(min(.2, remaining))
        self.run("tmux kill-session -t maskco_economic_route_pricing_attempt06 2>/dev/null || true", 10)
        raise TimeoutError("worker launch identity marker missing")

    def wait_worker(self, deadline, *, clock, sleep):
        while clock() < deadline:
            if self.exists(REMOTE_OUT/"worker.exit", min(20, deadline-clock())):
                return int(self.read_bytes(REMOTE_OUT/"worker.exit", min(20, deadline-clock())).strip())
            sleep(min(30, max(0, deadline-clock())))
        raise TimeoutError("worker outer deadline")

    def ensure_stopped(self, out, seconds):
        if self.exists(out/"worker.exit", seconds):
            return True
        if self.exists(out/"worker.pid", seconds):
            pid = int(self.read_bytes(out/"worker.pid", seconds).strip())
            self.run(f"kill -TERM -- -{pid} 2>/dev/null || true; "
                     f"tmux kill-session -t maskco_economic_route_pricing_attempt06 2>/dev/null || true; "
                     f"sleep 2; kill -KILL -- -{pid} 2>/dev/null || true; "
                     f"! kill -0 -- -{pid} 2>/dev/null", seconds)
            self.put_bytes(b"124\n", out/"worker.exit", seconds)
            return True
        self.run("tmux kill-session -t maskco_economic_route_pricing_attempt06 2>/dev/null || true", seconds)
        stopped = not self.exists(out/"worker.pid", seconds)
        if stopped:
            self.put_bytes(b"NOT_STARTED\n", out/"worker.exit", seconds)
        return stopped

    def pack(self, out, seconds):
        command = " ".join(shlex.quote(x) for x in
            (PYTHON, "-B", "-X", "utf8", posix(REMOTE_PACKAGE/"remote_recover.py"),
             "--out", posix(out)))
        self.run(command, seconds)

    def download(self, remote, local, seconds):
        bounded_call(lambda: self.sftp.get(posix(remote), str(local)), seconds,
                     self.close, "SFTP evidence download")


def main(argv=None):
    parser = argparse.ArgumentParser()
    parser.add_argument("--authorize", required=True)
    parser.add_argument("--approval-file", type=Path, required=True)
    parser.add_argument("--engineering-ledger", type=Path, required=True)
    args = parser.parse_args(argv)
    if (args.authorize != AUTHORIZATION or not args.engineering_ledger.is_absolute()
            or not args.approval_file.is_absolute() or not args.approval_file.is_file()):
        raise ValueError("explicit attempt06 numerical authorization and absolute ledger required")
    approval = json.loads(args.approval_file.read_text(encoding="utf-8"))
    if approval.get("authorization") != AUTHORIZATION or approval.get("status") != "AUTHORIZED":
        raise ValueError("attempt06 numerical approval record missing")
    ledger = json.loads(args.engineering_ledger.read_text(encoding="utf-8"))
    if (ledger.get("status") != "LOCAL_ACCEPTANCE" or
            not isinstance(ledger.get("engineering_actual_s"), (int,float)) or
            not 0 <= ledger["engineering_actual_s"] <= 600 or
            ledger.get("historical_debit_s") != 8540.1606532):
        raise ValueError("attempt06 local acceptance ledger missing")
    execution = HERE/"execution_activity_attempt06.json"
    if execution.exists():
        raise FileExistsError("attempt06 numeric execution activity already exists")
    save_progress(execution, {"status": "STARTING", "engineering_actual_s": ledger["engineering_actual_s"],
                              "started_utc": dt.datetime.now(dt.timezone.utc).isoformat()})
    result = run_attempt(ParamikoOps(), activity_path=execution)
    return 0 if result["status"] == "COMPLETE" else 1


if __name__ == "__main__":
    raise SystemExit(main())
