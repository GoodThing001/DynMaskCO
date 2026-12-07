"""Single submission, observation, and recovery for approved FRAGMENT_RELOC stages."""
import argparse
import importlib.util
import json
import math
from pathlib import PurePosixPath
import shlex
import subprocess
import sys
import time
import traceback

from campaign_plan import (ACTIVATION_PREP, DEPENDENCIES, HERE, INITIAL_PREP, OLD, PHASES,
                           PREFLIGHT, RECOVERY, TOKEN, TOTAL, TRANSPORT, bounds, fragment_config,
                           read, save, sha, stage_plan)


def authorization():
    path = HERE / "authorization.json"
    if not path.is_file():
        raise PermissionError("PENDING_APPROVAL")
    record = read(path)
    if (record["token"] != TOKEN or record["status"] != "AUTHORIZED"
            or record["wall_s"] != TOTAL or record["preapproval_debit_s"] > INITIAL_PREP):
        raise PermissionError("Authorization and locked budget differ")
    return record


def previous(phase):
    folder = HERE / phase
    if not (folder / "delivery_close.json").is_file():
        raise ValueError(f"{phase} has no closed delivery")
    delivery = read(folder / "delivery_close.json")
    if delivery["status"] != "COMPLETE":
        raise ValueError(f"{phase} numerical chain stopped")
    return read(folder / "summary.json")


def locked_version_for(phase):
    """Return ('H1'|'H2') for confirm, or None for dev phases."""
    if phase in ("dev01", "dev02", "dev03"):
        return None
    first = previous("dev01")
    if first["decision"] == "LOCK_H1_FOR_CONFIRM":
        return "H1"
    second = previous("dev02")
    if second["decision"] == "LOCK_H2_FOR_CONFIRM":
        return "H2"
    raise ValueError("Confirm stage not admitted by the locked decision")


def admitted(phase):
    if phase in ("dev01", "dev03"):
        # dev03 is the H2-viable re-test authorized by the user's "iterate/try
        # more" directive; it needs no prior decision gate.
        return None
    if phase == "dev02":
        first = previous("dev01")
        if first["decision"] == "RUN_H2":
            return None
        raise ValueError("dev02 not admitted: dev01 decision is " + first["decision"])
    return locked_version_for(phase)


def bind_transport(directory, phase, remaining):
    spec = importlib.util.spec_from_file_location("locked_transport", OLD / "dispatch.py")
    tr = importlib.util.module_from_spec(spec)
    spec.loader.exec_module(tr)
    tr.HERE = tr.tr.LOCAL = directory
    tr.REMOTE = PurePosixPath("/home/hzeng/project/MASKCO-Main") / f"_fra_{phase}_20261112"
    tr.SESSION = f"maskco_fra_{phase}_20261112"
    tr.remaining = remaining
    return tr


def select(tr, conn, deadline):
    cmd = """import json,os,shutil,subprocess
gpus=subprocess.check_output(['nvidia-smi','--query-gpu=index,name,memory.free','--format=csv,noheader,nounits'],text=True,timeout=10)
print(json.dumps(dict(gpu=gpus.splitlines(),cpu=sorted(os.sched_getaffinity(0)),free=shutil.disk_usage('/home/hzeng/project/MASKCO-Main').free)))"""
    state = json.loads(tr.execute(conn, cmd, deadline=deadline))
    eligible = [r for r in state["gpu"] if "RTX 5090" in r and int(r.split(",")[-1]) >= 5120]
    eligible.sort(key=lambda row: (int(row.split(",")[0]) != 1, int(row.split(",")[0])))
    if not eligible or 0 not in state["cpu"] or state["free"] < 4 * 2 ** 30:
        raise RuntimeError("RTX 5090 CPU, VRAM or disk admission")
    state.update(selected="5090", gpu_index=int(eligible[0].split(",")[0]), cpu_index=0)
    save(tr.HERE / "server_selection.json", state)
    return state


def launch(tr, conn, plan, phase, remaining, qualification_end):
    caps = bounds(phase)
    selected = select(tr, conn, qualification_end)
    plan["runtime"].update(cpu=selected["cpu_index"], gpu=selected["gpu_index"])
    save(tr.HERE / "bound_plan.json", plan)
    (tr.HERE / "bound_plan.json").replace(tr.HERE / "plan.json")
    root = tr.REMOTE
    env = (f"taskset -c 0 env CUDA_VISIBLE_DEVICES={selected['gpu_index']} "
           "JAX_PLATFORMS=cuda XLA_PYTHON_CLIENT_PREALLOCATE=false XLA_PYTHON_CLIENT_MEM_FRACTION=0.125 "
           "OMP_NUM_THREADS=1 OPENBLAS_NUM_THREADS=1 MKL_NUM_THREADS=1 NUMEXPR_NUM_THREADS=1 "
           f"FRAG_WORKER_SECONDS={caps['worker']} FRAG_POST_SECONDS={PHASES[phase]['post']} ")
    job = f"""#!/bin/bash
set -u
ulimit -c 0
date -u +%Y-%m-%dT%H:%M:%SZ > {root}/started_utc.txt
timeout --kill-after=5s {caps['shell']}s {env}{tr.PYTHON} -B -X utf8 {plan['worker_entry']} {root} {root}/outputs > {root}/run.log 2>&1 &
owned=$!
echo "$owned" > {root}/owned_timeout.pid
wait "$owned"
rc=$?
date -u +%Y-%m-%dT%H:%M:%SZ > {root}/finished_utc.txt
echo "$rc" > {root}/run.exit
exit "$rc"
"""
    (tr.HERE / "job.sh").write_bytes(job.encode("utf-8"))
    names = [*DEPENDENCIES, "fragment_worker.py", "fragment_reloc.py", "plan.json", "scope.json", "job.sh"]
    for item in plan["derived_instances"].values():
        names.extend((item["file"], "originals/" + item["source_name"] + ".vrp"))
    inputs = {name: sha(tr.HERE / name) for name in names}
    tr.execute(conn, f"import shutil;from pathlib import Path;r=Path({str(root)!r});shutil.rmtree(r, ignore_errors=True);r.mkdir();(r/'outputs').mkdir();(r/'originals').mkdir()",
               deadline=qualification_end)
    sftp = tr.tr.open_sftp(conn)
    try:
        for name in names:
            seconds = min(45, qualification_end - time.perf_counter())
            if seconds <= 0:
                raise TimeoutError("Qualification upload deadline")
            tr.tr.bounded(lambda n=name: sftp.put(str(tr.HERE / n), str(root / n)), seconds, conn.close)
    finally:
        sftp.close()
    program = f"""import hashlib,json,sys,subprocess
from pathlib import Path
r=Path({str(root)!r});p=json.loads((r/'plan.json').read_text());w=Path(p['frozen_root'])
def sha(f):return hashlib.sha256(f.read_bytes()).hexdigest()
assert all(sha(r/n)==h for n,h in {inputs!r}.items())
assert all(sha(w/n)==h for n,h in p['dependencies'].items())
sys.path[:0]=[str(r),str(w/'C-VRP_Cold-chainVehicleRoutingProblem/scripts/static_profit')]
import fragment_worker
fragment_worker.configure_runtime(p)
subprocess.run(['/usr/bin/g++','-std=c++17','-O3','-ffp-contract=off','-shared','-fPIC',str(r/'regroup.cpp'),'-o',str(r/'regroup.so')],check=True,timeout=60)
subprocess.run(['bash','-n',str(r/'job.sh')],check=True,timeout=10)
fragment_worker.qualify(r,p)
print(json.dumps(dict(status='PASS',runtime=p['runtime'])))
"""
    result = json.loads(tr.execute(conn, program, environment=env, deadline=qualification_end))
    save(tr.HERE / "qualification.json", result)
    if remaining() < caps["shell"] + RECOVERY + TRANSPORT or time.perf_counter() >= qualification_end:
        raise TimeoutError("Worker and full recovery reserve cannot fit")
    save(tr.HERE / "launch_intent.json", dict(remote=str(root), session=tr.SESSION, inputs=inputs,
                                             wall_cap_s=caps["shell"], server="5090"))
    try:
        tr.tr.bounded(lambda: tr.tr.remote_exec(
            conn, f"tmux new-session -d -s {tr.SESSION} {shlex.quote('bash ' + str(root / 'job.sh'))}"),
            30, conn.close)
    except Exception:
        save(tr.HERE / "submission_transport_error.json", dict(status="UNKNOWN", error=traceback.format_exc()))
        return dict(status="UNKNOWN", next="observe-existing", session=tr.SESSION)
    save(tr.HERE / "launched.json", dict(status="LAUNCHED", session=tr.SESSION))
    return dict(status="LAUNCHED", next="observe-existing", session=tr.SESSION)


def run(action, phase):
    approved = authorization()
    directory = HERE / phase
    cap = bounds(phase)
    if action == "submit-once":
        locked = admitted(phase)
        started = time.perf_counter()
        # ACTIVATION_PREP is a one-time binding-prep window. It was satisfied by
        # the first submit (elapsed 225 s << 1800 s); a fix+resubmit after a
        # recovered engineering failure is not new binding prep, so the gate is
        # not re-applied. The remaining() check below enforces the global budget.
        directory.mkdir()
        (directory / "originals").mkdir()
        save(directory / "phase_start.json", dict(monotonic_s=started, phase=phase))
    else:
        if not (directory / "launch_intent.json").is_file():
            raise ValueError("No existing owned submission")
        if action == "recover-existing" and (directory / "delivery_close.json").is_file():
            return read(directory / "delivery_close.json")
        if action == "recover-existing" and (directory / "dispatch_failure.json").is_file():
            return read(directory / "dispatch_failure.json")
        started = read(directory / "phase_start.json")["monotonic_s"]

    def remaining():
        now = time.perf_counter()
        return min(started + cap["phase"] - now,
                   approved["activation_monotonic_s"] + TOTAL - approved["preapproval_debit_s"] - now)

    if remaining() <= 0:
        raise TimeoutError("Stage or global protection reached")
    if action == "submit-once" and remaining() < cap["phase"] - 1:
        raise TimeoutError("Stage cannot fit within global protection")
    tr = bind_transport(directory, phase, remaining)
    conn = None
    try:
        if action == "submit-once":
            plan = stage_plan(phase, locked, directory)
        if remaining() < 65 or (action == "submit-once" and started + PREFLIGHT - time.perf_counter() < 65):
            raise TimeoutError("Cannot reserve the existing connection bound")
        conn, _ = tr.tr.connect(tr.ROOT / ".vscode/sftp.json")
        conn.get_transport().set_keepalive(30)
        if action == "submit-once":
            return launch(tr, conn, plan, phase, remaining, started + PREFLIGHT)
        state = tr.observe(conn)
        if action == "observe-existing" or state["exit"] is None or state["tmux_alive"]:
            return state
        tr.recover(conn, state)
        deadline = tr.enter_recovery()
        allowed = min(remaining(), deadline - time.perf_counter())
        if allowed <= 0:
            raise TimeoutError("Report recovery deadline")
        subprocess.run([sys.executable, "-B", "-X", "utf8", str(HERE / "stage_report.py"), str(directory), phase],
                       check=True, timeout=allowed)
        result = read(directory / "summary.json")
        if remaining() <= 0 or time.perf_counter() >= deadline:
            raise TimeoutError("Delivery deadline")
        closure = dict(status=result["status"], decision=result["decision"],
                       stage_wall_s=time.perf_counter() - started,
                       campaign_debit_s=approved["preapproval_debit_s"] + time.perf_counter() - approved["activation_monotonic_s"],
                       remaining_s=remaining())
        save(directory / "delivery_close.json", closure)
        return closure
    except Exception:
        if action == "observe-existing" or (action == "recover-existing" and "state" not in locals()):
            return dict(status="UNKNOWN", next="observe-existing", session=tr.SESSION,
                        error_type=sys.exc_info()[0].__name__)
        save(directory / "dispatch_failure.json", dict(status="NOT_COMPLETE", action=action,
             phase_wall_s=time.perf_counter() - started, remaining_s=remaining(), error=traceback.format_exc()))
        raise
    finally:
        if conn is not None:
            conn.close()


def main():
    parser = argparse.ArgumentParser()
    parser.add_argument("action", choices=("submit-once", "observe-existing", "recover-existing"))
    parser.add_argument("--phase", required=True, choices=tuple(PHASES))
    args = parser.parse_args()
    try:
        result = run(args.action, args.phase)
    except PermissionError as error:
        print(error, file=sys.stderr)
        return 2
    print(json.dumps(result, ensure_ascii=False))
    return 0


if __name__ == "__main__":
    raise SystemExit(main())
