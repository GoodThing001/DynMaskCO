"""Launch, follow and retrieve only the registered native eligibility-rule pilot."""

import argparse
import json
from pathlib import Path, PurePosixPath
import shlex
import sys

HERE = Path(__file__).resolve().parent
sys.path[:0] = [str(HERE.parent / "round13"), str(HERE.parent / "round15")]
from remote_readiness import connect, remote_python
from host_access import transport, PYTHON
from deploy_smoke import RESOURCE, mkdir
from audit_regions import CASES

transport.LOCAL = HERE
REMOTE = PurePosixPath("/home/hzeng/project/MASKCO-Main/_maskco_v2_20261204/native_regions_rules01")
SESSION = "maskco_native_regions_rules01"
VENDOR = "/home/hzeng/project/MASKCO-Main/_maskco_v2_20261204/v1_matched01/vendor"


def write(path, value):
    path.write_text(json.dumps(value, indent=2) + "\n", encoding="utf-8")


def state(client):
    code = f'''import os,json,psutil,subprocess
from pathlib import Path
p=Path({str(REMOTE)!r})
print(json.dumps(dict(exists=p.exists(),state=json.loads((p/'state.json').read_text()) if (p/'state.json').is_file() else None,exit_code=int((p/'chain.exit').read_text()) if (p/'chain.exit').is_file() else None,tmux_alive=subprocess.run(['tmux','has-session','-t',{SESSION!r}],capture_output=True).returncode==0,workers=[dict(pid=q.info['pid'],cpu=q.cpu_affinity()) for q in psutil.process_iter(['pid','name','cmdline']) if q.info['pid']!=os.getpid() and 'python' in (q.info['name'] or '').lower() and any({str(REMOTE)!r} in s for s in (q.info['cmdline'] or []))],complete_blocks=len(list((p/'pilot16').glob('*/complete.json'))) if (p/'pilot16').is_dir() else 0)))'''
    return json.loads(remote_python(client, code))


def main():
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument("--mode", choices=("launch", "poll", "pull"), required=True)
    parser.add_argument("--output", type=Path, required=True)
    args = parser.parse_args()
    args.output.mkdir(parents=True, exist_ok=False)
    with connect() as client:
        current = state(client)
        write(args.output / "state_before.json", current)
        if args.mode == "launch":
            if current["exists"] or current["workers"] or current["tmux_alive"]:
                raise ValueError("Existing pilot directory or process; follow without relaunching")
            sample = json.loads(remote_python(client, RESOURCE))
            write(args.output / "resources.json", sample)
            eligible = [r for r in sample["cores"] if r["max_sibling_load"] < 40]
            if len(eligible) < 2 or sample["available_ram_GiB"] < 4 or sample["free_disk_GiB"] < 2:
                write(args.output / "status.json", dict(state="WAITING_RESOURCE"))
                print("WAITING_RESOURCE")
                return
            cpus = [r["cpu"] for r in eligible[:2]]
            plan = dict(blocks=[dict(case=case, cpu=cpus[i % 2], seed=72319) for i, case in enumerate(CASES)],
                        cpus=cpus, seconds=60, native_prefix_s=None, endpoints=16,
                        scope="four preselected existing development days", confirmation_days_used=0)
            write(args.output / "plan.json", plan)
            with client.open_sftp() as sftp:
                mkdir(sftp, REMOTE)
                for path in sorted((HERE / "bundle04").rglob("*")):
                    if path.is_file():
                        target = REMOTE / "bundle04" / path.relative_to(HERE / "bundle04").as_posix()
                        mkdir(sftp, target.parent)
                        sftp.put(str(path), str(target))
                with sftp.file(str(REMOTE / "plan.json"), "w") as stream:
                    stream.write(json.dumps(plan, indent=2) + "\n")
                command = ["env", f"PYTHONPATH={VENDOR}", "JAX_PLATFORMS=cpu", "CUDA_VISIBLE_DEVICES=",
                           "OMP_NUM_THREADS=1", "OPENBLAS_NUM_THREADS=1", "MKL_NUM_THREADS=1", "taskset", "-c", str(cpus[0]),
                           PYTHON, "-B", str(REMOTE / "bundle04/region_chain.py"), "--bundle", str(REMOTE / "bundle04"), "--root", str(REMOTE)]
                shell = "\n".join(("#!/bin/bash", "set +e", shlex.join(command) + " > " + shlex.quote(str(REMOTE / "chain.log")) + " 2>&1",
                                     "result_code=$?", "printf '%s\\n' \"$result_code\" > " + shlex.quote(str(REMOTE / "chain.exit")),
                                     "exit \"$result_code\"", ""))
                with sftp.file(str(REMOTE / "run_chain.sh"), "w") as stream:
                    stream.write(shell)
            transport.remote_exec(client, shlex.join(["tmux", "new-session", "-d", "-s", SESSION, "bash", str(REMOTE / "run_chain.sh")]))
            write(args.output / "launch.json", dict(remote=str(REMOTE), tmux=SESSION, cpus=cpus, command=command))
        current = state(client)
        write(args.output / "state.json", current)
        with client.open_sftp() as sftp:
            for relative in ("chain.log", "chain.exit", "state.json", "smoke01.log", "smoke_audit.log", "smoke_audit.json",
                             "resource_admission.json", "pilot16/complete.json", "audit.log", "independent_audit.json"):
                try:
                    sftp.get(str(REMOTE / relative), str(args.output / relative.replace("/", "__")))
                except FileNotFoundError:
                    pass
            if args.mode == "pull":
                if current["exit_code"] != 0 or current["state"]["state"] != "COMPLETE":
                    raise ValueError("Successful independent terminal audit required")
                raw = sftp.file(str(REMOTE / "plan.json"), "r").read()
                plan = json.loads(raw.decode())
                write(args.output / "plan.json", plan)
                for block in plan["blocks"]:
                    folder = args.output / "pilot16" / block["case"]
                    folder.mkdir(parents=True)
                    for name in ("plan.json", "complete.json", "native.json", "spatial_random.json",
                                 "compactness.json", "quality_exposure.json"):
                        sftp.get(str(REMOTE / "pilot16" / block["case"] / name), str(folder / name))
        print(json.dumps(current, indent=2))
        if current["exit_code"] not in (None, 0):
            for name in ("chain.log", "smoke01.log", "smoke_audit.log", "audit.log"):
                path = args.output / name
                if path.is_file():
                    print(path.read_text(encoding="utf-8")[-5000:])


if __name__ == "__main__":
    main()
