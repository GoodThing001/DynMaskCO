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

from contract import BASE, HERE, TOKEN, read
from report import close
from stage_plan import REMOTE, save, sha, stage_plan


def utc():
    return dt.datetime.now(dt.timezone.utc)


def remaining_global():
    auth = read(HERE.parent/"authorization.json")
    if (auth["status"], auth["token"], auth["wall_s"]) != ("AUTHORIZED", TOKEN, 18000):
        raise PermissionError("Approved execution record required")
    return min(auth["wall_s"] - (utc()-dt.datetime.fromisoformat(auth["started_utc"])).total_seconds(),
               (dt.datetime.fromisoformat(auth["deadline_utc"])-utc()).total_seconds())


def transport(folder, phase, remaining):
    path = BASE/"tail_labelled_xtw_multigeometry_20261111"/"dispatch.py"
    spec = importlib.util.spec_from_file_location("frozen_transport", path)
    module = importlib.util.module_from_spec(spec)
    spec.loader.exec_module(module)
    module.HERE = module.tr.LOCAL = folder
    module.REMOTE = REMOTE/f"_autonomous5h_longtail_{phase}_20261115"
    module.SESSION = f"maskco_autonomous5h_longtail_{phase}_20261115"
    module.remaining = remaining
    return module


def connect(tr):
    conn, _ = tr.tr.connect(tr.ROOT/".vscode/sftp.json")
    conn.get_transport().set_keepalive(30)
    return conn


def select(tr, conn, phase, deadline):
    program = f"""import json, os, shutil, subprocess, psutil
gpus = []
print(json.dumps(dict(gpu=gpus, cpu=sorted(os.sched_getaffinity(0)),
     ram=psutil.virtual_memory().available, disk=shutil.disk_usage({str(REMOTE)!r}).free)))
"""
    found = json.loads(tr.execute(conn, program, deadline=deadline))
    if found["ram"] < 6*2**30 or found["disk"] < 4*2**30 or not found["cpu"]:
        raise RuntimeError("Server RAM, disk or CPU admission failed")
    cpu = 0 if 0 in found["cpu"] else found["cpu"][0]
    gpu = None
    save(tr.HERE/"server_selection.json", dict(**found, cpu_index=cpu, gpu_index=gpu))
    return dict(cpu=cpu, gpu=gpu, threads=1)


def launch(tr, conn, phase, depth, stage, deadline):
    folder, root = tr.HERE, tr.REMOTE
    runtime = select(tr, conn, phase, deadline)
    plan = stage_plan(phase, folder, depth, runtime)
    env = (f"taskset -c {runtime['cpu']} env OMP_NUM_THREADS=1 MKL_NUM_THREADS=1 "
           "OPENBLAS_NUM_THREADS=1 NUMEXPR_NUM_THREADS=1 ")
    env += "CUDA_VISIBLE_DEVICES= JAX_PLATFORMS=cpu "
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
"""
    else:
        program += """import ejection_worker,native_screen
ejection_worker.configure_runtime(p)
subprocess.run(['/usr/bin/g++','-std=c++17','-O3','-ffp-contract=off','-shared','-fPIC',
                str(r/'regroup.cpp'),'-o',str(r/'regroup.so')],check=True,timeout=60)
from native_tail import qualify as qualify_native
qualify_native(r)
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


def activation_checks(phase):
    if phase == "confirm":
        previous = read(HERE/"dev/summary.json")
        if (previous["status"], previous["decision"]) != ("COMPLETE", "RUN_CONFIRMATION"):
            raise RuntimeError("Long-route tail development must pass before confirmation")
        for name in read(HERE/"locked_modules.json"):
            if (HERE/name).read_bytes() != (HERE/"dev"/name).read_bytes():
                raise RuntimeError("The development candidate must remain locked: " + name)
    elif phase == "dev":
        previous=read(HERE.parent/"alns58_online/dev/summary.json")
        if (previous["status"],previous["decision"])!=("COMPLETE","STOP_DEVELOPMENT"):
            raise RuntimeError("The locked ALNS58 development must have completed and failed its gate")
        screen = read(HERE.parent/"long_tail_screen/probe/summary.json")
        if (screen["status"], screen["decision"], screen["selected"]) != ("COMPLETE", "LONG_TAIL_SCREEN_COMPLETE", "LONG_TAIL"):
            raise RuntimeError("The complete paired screen must select LONG_TAIL")
        if not all(screen["checks"].values()):
            raise RuntimeError("The long-route tail screen thresholds must pass")
        for name in ("native_pipeline.py", "candidate.py", "reinsertion.py", "long_tail_exchange.py", "native_screen.py", "native_tail.py", "regroup.cpp", "xtw_adapter.py", "tail_kernel.py", "kernel.py", "round02_kernel.py", "fixed_count_regroup.py", "ejection.py"):
            if (HERE/name).read_bytes() != (HERE.parent/"long_tail_screen/probe"/("ejection_worker.py" if name=="native_pipeline.py" else name)).read_bytes():
                raise RuntimeError("The screened long-route tail candidate must remain locked: " + name)
    else:
        raise ValueError("Only dev and confirm are registered")
    if read(HERE/"local_acceptance.json")["status"] != "PASS":
        raise RuntimeError("Artificial clock and accounting acceptance required")


def run_stage(phase, stage, depth):
    activation_checks(phase)
    if remaining_global() < stage["wall_s"]+200:
        raise TimeoutError("Stage and final accounting reserve cannot fit")
    began = time.perf_counter()
    folder = HERE/phase
    folder.mkdir()
    save(folder/"phase_start.json", dict(utc=utc().isoformat(), phase=phase))

    def remaining():
        return min(remaining_global()-200, began+stage["wall_s"]-time.perf_counter())

    tr = transport(folder, phase, remaining)
    conn = None
    try:
        conn = connect(tr)
        conn = launch(tr, conn, phase, depth, stage, began+stage["allocation"]["qualification"])
        previous = None
        while remaining() > 0:
            try:
                if conn is None:
                    conn = connect(tr)
                state = tr.observe(conn)
            except Exception as exc:
                tr.event("observation_interrupted", error=type(exc).__name__)
                if conn is not None:
                    conn.close()
                conn = None
                time.sleep(15)
                continue
            marker = state["phase"], (state["ledger"] or {}).get("complete"), state["exit"]
            if marker != previous:
                print(json.dumps(dict(phase=phase, observation=state)), flush=True)
                tr.event("observed_existing_job", state=state)
                previous = marker
            if state["exit"] is not None and not state["tmux_alive"]:
                break
            time.sleep(15 if phase=="probe" else 45)
        else:
            raise TimeoutError("Existing job exit could not be confirmed inside the phase budget")
        recovery_deadline = time.perf_counter()+stage["allocation"]["recovery"]
        tr.enter_recovery = lambda: recovery_deadline
        tr.recover(conn, state)
        result = close(folder, phase)
        save(folder/"delivery_close.json", dict(status=result["status"], decision=result["decision"],
             stage_wall_s=time.perf_counter()-began, remaining_s=remaining_global()))
        return result
    finally:
        if conn is not None:
            conn.close()


if __name__ == "__main__":
    phase=sys.argv[1]
    result=run_stage(phase,read(HERE/"budget_request.json")["stages"][phase],0)
    print(json.dumps(dict(phase=phase,status=result["status"],decision=result["decision"],remaining_s=remaining_global())),flush=True)
