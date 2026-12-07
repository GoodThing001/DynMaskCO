"""Run the approved stages in order, with one submission per admitted stage."""
import datetime as dt
import importlib.util
import json
from pathlib import Path
import shlex
import subprocess
import sys
import time
import traceback

from contract import BASE, HERE, ROOT, TOKEN, read
from report import close
from stage_plan import REMOTE, REMOTE_STAGE, save, sha, stage_plan


def utc():
    return dt.datetime.now(dt.timezone.utc)


def remaining_global():
    auth = read(ROOT/"authorization.json")
    if (auth["status"], auth["token"], auth["wall_s"]) != ("AUTHORIZED", TOKEN, 1800):
        raise PermissionError("Approved execution record required")
    return min(auth["wall_s"] - (utc()-dt.datetime.fromisoformat(auth["started_utc"])).total_seconds(),
               (dt.datetime.fromisoformat(auth["deadline_utc"])-utc()).total_seconds())


def transport(folder, phase, remaining):
    path = BASE/"tail_labelled_xtw_multigeometry_20261111"/"dispatch.py"
    spec = importlib.util.spec_from_file_location("frozen_transport", path)
    module = importlib.util.module_from_spec(spec)
    spec.loader.exec_module(module)
    module.HERE = module.tr.LOCAL = folder
    module.REMOTE = REMOTE_STAGE
    module.SESSION = "maskco_economic_feedback_timing_diagnostic_20261116"
    module.remaining = remaining
    return module


def connect(tr):
    conn, _ = tr.tr.connect(tr.ROOT/".vscode/sftp.json")
    conn.get_transport().set_keepalive(30)
    return conn


def select(tr, conn, phase, deadline):
    program = f"""import json, os, shutil, subprocess, psutil
gpus = []
if {phase != 'probe'!r}:
    gpus = subprocess.check_output(['nvidia-smi','--query-gpu=index,name,memory.free',
             '--format=csv,noheader,nounits'], text=True, timeout=10).splitlines()
print(json.dumps(dict(gpu=gpus, cpu=sorted(os.sched_getaffinity(0)),
     cpu0_busy_percent=psutil.cpu_percent(interval=0.5,percpu=True)[0], loadavg=os.getloadavg(), ram=psutil.virtual_memory().available, disk=shutil.disk_usage({str(REMOTE)!r}).free)))
"""
    found = json.loads(tr.execute(conn, program, deadline=deadline))
    if found["ram"] < 6*2**30 or found["disk"] < 4*2**30 or not found["cpu"]:
        raise RuntimeError("Server RAM, disk or CPU admission failed")
    cpu = 0 if 0 in found["cpu"] else found["cpu"][0]
    gpu = None
    if phase != "probe":
        eligible = [int(row.split(",")[0]) for row in found["gpu"]
                    if "RTX 5090" in row and int(row.split(",")[-1])>=5120]
        if not eligible:
            raise RuntimeError("RTX 5090 shared GPU admission failed")
        gpu = 1 if 1 in eligible else min(eligible)
    save(tr.HERE/"server_selection.json", dict(**found, cpu_index=cpu, gpu_index=gpu))
    return dict(cpu=cpu, gpu=gpu, threads=1)


def launch(tr, conn, phase, depth, stage, deadline):
    folder, root = tr.HERE, tr.REMOTE
    runtime = select(tr, conn, phase, deadline)
    plan = stage_plan(phase, folder, depth, runtime)
    env = (f"taskset -c {runtime['cpu']} env OMP_NUM_THREADS=1 MKL_NUM_THREADS=1 "
           "OPENBLAS_NUM_THREADS=1 NUMEXPR_NUM_THREADS=1 ")
    if phase=="probe":
        env += "CUDA_VISIBLE_DEVICES= JAX_PLATFORMS=cpu "
    else:
        env += (f"CUDA_VISIBLE_DEVICES={runtime['gpu']} JAX_PLATFORMS=cuda "
                "XLA_PYTHON_CLIENT_PREALLOCATE=false XLA_PYTHON_CLIENT_MEM_FRACTION=0.125 ")
    env += f"ROUTE_WORKER_SECONDS={stage['worker_s']} ROUTE_POST_SECONDS={stage['allocation']['post']} "
    job = f"""#!/bin/bash
set -u
ulimit -c 0
date -u +%Y-%m-%dT%H:%M:%SZ > {root}/started_utc.txt
timeout --kill-after=5s {stage['shell_s']}s {env}{tr.PYTHON} -B -X utf8 {plan['worker_entry']} {root} {root}/outputs > {root}/run.log 2>&1 &
owned=$!
echo "$owned" > {root}/owned_timeout.pid
wait "$owned"
rc=$?
date -u +%Y-%m-%dT%H:%M:%SZ > {root}/finished_utc.txt
echo "$rc" > {root}/run.exit
exit "$rc"
"""
    (folder/"job.sh").write_bytes(job.encode())
    files = {p.relative_to(folder).as_posix(): sha(p) for p in folder.rglob("*")
             if p.is_file() and p.name not in ("server_selection.json", "transport_events.jsonl", "phase_start.json")}
    tr.execute(conn, f"from pathlib import Path;r=Path({str(root)!r});r.mkdir();"
               "(r/'outputs').mkdir();(r/'originals').mkdir()", deadline=deadline)
    sftp = tr.tr.open_sftp(conn)
    try:
        for name in files:
            seconds = min(45, deadline-time.perf_counter())
            if seconds <= 0:
                raise TimeoutError("Qualification upload deadline")
            tr.tr.bounded(lambda: sftp.put(str(folder/name), str(root/name)), seconds, conn.close)
    finally:
        sftp.close()
    program = f"""import hashlib,json,os,sys,subprocess
from pathlib import Path
r=Path({str(root)!r})
p=json.loads((r/'plan.json').read_text())
w=Path(p['frozen_root'])
def sha(path):return hashlib.sha256(path.read_bytes()).hexdigest()
assert all(sha(r/name)==digest for name,digest in {files!r}.items())
assert all(sha(w/name)==digest for name,digest in p['dependencies'].items())
assert os.sched_getaffinity(0)=={{p['runtime']['cpu']}}
sys.path[:0]=[str(r),str(w/'C-VRP_Cold-chainVehicleRoutingProblem/scripts/static_profit')]
subprocess.run(['bash','-n',str(r/'job.sh')],check=True,timeout=10)
"""
    if phase == "probe":
        program += """import probe_worker,xtw_adapter
from canonical_split_bindings import audit_cell
from canonical_split_report import reconstruct
from experiment_scope import Scope
xtw_adapter.install(p)
scope=Scope.from_dict(json.loads((r/'scope.json').read_text()))
assert not scope.artifacts and not p['checkpoints']
subprocess.run(['/usr/bin/g++','-std=c++17','-O3','-ffp-contract=off','-shared','-fPIC',
                str(r/'regroup.cpp'),'-o',str(r/'regroup.so')],check=True,timeout=45)
from native_tail import qualify
qualify(r)
"""
    else:
        program += """import ejection_worker,native_screen
ejection_worker.configure_runtime(p)
subprocess.run(['/usr/bin/g++','-std=c++17','-O3','-ffp-contract=off','-shared','-fPIC',
                str(r/'regroup.cpp'),'-o',str(r/'regroup.so')],check=True,timeout=45)
native_screen.qualify(r,p)
"""
    program += "print(json.dumps(dict(status='PASS',runtime=p['runtime'])))\n"
    save(folder/"qualification.json", json.loads(tr.execute(conn, program, environment=env, deadline=deadline)))
    if (time.perf_counter() >= deadline or tr.remaining() <
            stage["shell_s"] + stage["allocation"]["recovery"]):
        raise TimeoutError("Worker and recovery reserve cannot fit")
    save(folder/"launch_intent.json", dict(remote=str(root), session=tr.SESSION, inputs=files,
                                          wall_cap_s=stage["shell_s"], utc=utc().isoformat()))
    try:
        tr.tr.bounded(lambda: tr.tr.remote_exec(conn,
                      f"tmux new-session -d -s {tr.SESSION} {shlex.quote('bash '+str(root/'job.sh'))}"),
                      min(30, deadline-time.perf_counter()), conn.close)
    except Exception as exc:
        save(folder/"submission_transport_error.json", dict(status="UNKNOWN", error=type(exc).__name__))
        conn.close()
        return None
    save(folder/"launched.json", dict(status="LAUNCHED", utc=utc().isoformat()))
    return conn


def run_stage(phase, stage, depth):
    if remaining_global() < stage["wall_s"]+300:
        raise TimeoutError("Stage and final accounting reserve cannot fit")
    began = time.perf_counter()
    folder = HERE/phase
    folder.mkdir()
    save(folder/"phase_start.json", dict(utc=utc().isoformat(), phase=phase))

    def remaining():
        return min(remaining_global()-300, began+stage["wall_s"]-time.perf_counter())

    tr = transport(folder, phase, remaining)
    conn = None
    try:
        conn = connect(tr)
        conn = launch(tr, conn, phase, depth, stage, began+stage["allocation"]["qualification"])
        previous = None
        observation_end = began+stage["wall_s"]-stage["allocation"]["recovery"]-30
        while remaining() > stage["allocation"]["recovery"]+30 and time.perf_counter() < observation_end:
            try:
                if conn is None:
                    conn = connect(tr)
                state = tr.observe(conn)
            except Exception as exc:
                tr.event("observation_interrupted", error=type(exc).__name__)
                if conn is not None:
                    conn.close()
                conn = None
                time.sleep(min(15, max(0, observation_end-time.perf_counter())))
                continue
            marker = state["phase"], (state["ledger"] or {}).get("complete"), state["exit"]
            if marker != previous:
                print(json.dumps(dict(phase=phase, observation=state)), flush=True)
                tr.event("observed_existing_job", state=state)
                previous = marker
            if state["exit"] is not None and not state["tmux_alive"]:
                break
            time.sleep(min(15 if phase=="probe" else 45, max(0, observation_end-time.perf_counter()-1)))
        else:
            raise TimeoutError("Existing job exit could not be confirmed inside the phase budget")
        recovery_deadline = min(time.perf_counter()+stage["allocation"]["recovery"],
                                began+stage["wall_s"]-30, time.perf_counter()+remaining_global()-330)
        tr.enter_recovery = lambda: recovery_deadline
        tr.recover(conn, state)
        if time.perf_counter() >= began+stage["wall_s"]-30:
            raise TimeoutError("Local report reserve unavailable")
        result = close(folder, phase)
        if time.perf_counter() > began+stage["wall_s"]:
            raise TimeoutError("Phase accounting deadline exceeded")
        save(folder/"delivery_close.json", dict(status=result["status"], decision=result["decision"],
             stage_wall_s=time.perf_counter()-began, remaining_s=remaining_global()))
        return result
    finally:
        if conn is not None:
            conn.close()


def run():
    budget = read(HERE/"budget_request.json")
    stages = budget["stages"]
    debit = 1800-remaining_global()
    if read(HERE/"local_acceptance.json")["status"] != "PASS":
        raise ValueError("Artificial acceptance required")
    save(HERE/"execution_started.json", dict(utc=utc().isoformat(), preparation_debit_s=debit))
    phase = "probe"
    try:
        result = run_stage(phase, stages[phase], None)
        save(HERE/"campaign_close.json", dict(phase=phase, status=result["status"],
             decision=result["decision"], wall_used_s=1800-remaining_global(),
             remaining_s=remaining_global(), utc=utc().isoformat()))
        return int(result["status"]!="COMPLETE")
    except Exception:
        save(HERE/"campaign_close.json", dict(phase=phase, status="NOT_COMPLETE",
             decision="STOP_EXECUTION", error=traceback.format_exc(),
             wall_used_s=1800-remaining_global(), remaining_s=remaining_global(), utc=utc().isoformat()))
        raise


if __name__ == "__main__":
    raise SystemExit(run())
