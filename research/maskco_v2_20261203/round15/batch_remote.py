"""Stage and follow only the isolated ninety-endpoint Linux comparison."""

import argparse
import json
from pathlib import Path, PurePosixPath
import shlex
import sys

HERE = Path(__file__).resolve().parent
sys.path.insert(0, str(HERE.parent / "round13"))
from remote_readiness import connect, remote_python
from host_access import transport, PYTHON
from deploy_smoke import RESOURCE, mkdir

transport.LOCAL = HERE
REMOTE = PurePosixPath("/home/hzeng/project/MASKCO-Main/_maskco_v2_20261204/v1_matched02")
VENDOR = "/home/hzeng/project/MASKCO-Main/_maskco_v2_20261204/v1_matched01/vendor"
SESSION = "maskco_v2_v1_matched90_01"


def write(path, value):
    path.write_text(json.dumps(value, indent=2, allow_nan=False) + "\n", encoding="utf-8")


def state(client):
    code = f'''import os,json,subprocess,psutil
from pathlib import Path
p=Path({str(REMOTE)!r})
print(json.dumps(dict(remote_exists=p.exists(),chain=json.loads((p/'chain_state.json').read_text()) if (p/'chain_state.json').is_file() else None,exit_code=int((p/'chain.exit').read_text()) if (p/'chain.exit').is_file() else None,tmux_alive=subprocess.run(['tmux','has-session','-t',{SESSION!r}],capture_output=True).returncode==0,workers=[dict(pid=q.info['pid'],cpu=q.cpu_affinity()) for q in psutil.process_iter(['pid','cmdline','name']) if q.info['pid']!=os.getpid() and 'python' in (q.info['name'] or '').lower() and any({str(REMOTE)!r} in part for part in (q.info['cmdline'] or []))],complete_blocks=len(list((p/'matched90').glob('*/complete.json'))) if (p/'matched90').is_dir() else 0)))'''
    return json.loads(remote_python(client, code))


def main():
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument("--mode", choices=("inspect", "launch", "poll", "pull"), required=True)
    parser.add_argument("--bundle", type=Path, default=HERE / "bundle02")
    parser.add_argument("--output", type=Path, required=True)
    args = parser.parse_args()
    args.output.mkdir(parents=True, exist_ok=False)
    with connect() as client:
        current = state(client)
        write(args.output / "state_before.json", current)
        if args.mode == "launch":
            if current["remote_exists"] or current["tmux_alive"] or current["workers"]:
                raise ValueError("Existing private study or worker; inspect and follow without restarting")
            sample = json.loads(remote_python(client, RESOURCE))
            write(args.output / "resources.json", sample)
            eligible = [row for row in sample["cores"] if row["max_sibling_load"] < 40]
            if len(eligible) < 2 or sample["available_ram_GiB"] < 4 or sample["free_disk_GiB"] < 2:
                write(args.output / "status.json", dict(state="WAITING_RESOURCE", eligible_physical_cores=len(eligible)))
                print("WAITING_RESOURCE", len(eligible))
                return
            cpus = [row["cpu"] for row in eligible[:2]]
            cases = sorted(json.loads((args.bundle / "development_inputs.json").read_text())["cases"])
            blocks = [dict(case=case, seed=seed, index=index, cpu=cpus[index % 2])
                      for index, (case, seed) in enumerate((case, seed) for case in cases for seed in (72318, 72319, 72320))]
            plan = dict(blocks=blocks, cpus=cpus, seconds=60, first_seconds=45, arms=["v1", "v2", "alns60"],
                        confirmation_days_used=0, order_seed=72336, bootstrap_seed=72337,
                        scope="same-host thirty known-development blocks; frozen ORDER_SPLIT versus v2 and ALNS")
            write(args.output / "plan.json", plan)
            with client.open_sftp() as sftp:
                mkdir(sftp, REMOTE)
                for path in sorted(args.bundle.rglob("*")):
                    if path.is_file():
                        target = REMOTE / "bundle" / path.relative_to(args.bundle).as_posix()
                        mkdir(sftp, target.parent)
                        sftp.put(str(path), str(target))
                with sftp.file(str(REMOTE / "plan.json"), "w") as stream:
                    stream.write(json.dumps(plan, indent=2) + "\n")
                command = ["env", f"PYTHONPATH={VENDOR}", "JAX_PLATFORMS=cpu", "CUDA_VISIBLE_DEVICES=",
                           "OMP_NUM_THREADS=1", "OPENBLAS_NUM_THREADS=1", "MKL_NUM_THREADS=1", "taskset", "-c", str(cpus[0]),
                           PYTHON, "-B", str(REMOTE / "bundle/chain_linux.py"), "--bundle", str(REMOTE / "bundle"),
                           "--plan", str(REMOTE / "plan.json"), "--root", str(REMOTE)]
                runner = "\n".join(("#!/bin/bash", "set +e", shlex.join(command) + " > " + shlex.quote(str(REMOTE / "chain.log")) + " 2>&1",
                                      "result_code=$?", "printf '%s\\n' \"$result_code\" > " + shlex.quote(str(REMOTE / "chain.exit")),
                                      "exit \"$result_code\"", ""))
                with sftp.file(str(REMOTE / "run_chain.sh"), "w") as stream:
                    stream.write(runner)
            transport.remote_exec(client, shlex.join(["tmux", "new-session", "-d", "-s", SESSION, "bash", str(REMOTE / "run_chain.sh")]))
            write(args.output / "launch.json", dict(remote=str(REMOTE), tmux=SESSION, cpus=cpus, command=command))
        current = state(client)
        write(args.output / "state.json", current)
        with client.open_sftp() as sftp:
            for relative in ("chain_state.json", "chain.log", "chain.exit", "smoke03.log", "smoke03/plan.json",
                             "smoke03/complete.json", "batch_resource_admission.json", "batch.log", "audit.log", "independent_audit.json",
                             "matched90/complete.json"):
                try:
                    target = args.output / relative.replace("/", "__")
                    sftp.get(str(REMOTE / relative), str(target))
                except FileNotFoundError:
                    pass
            if args.mode == "pull":
                if current["chain"] is None or current["chain"]["state"] != "COMPLETE" or current["exit_code"] != 0:
                    raise ValueError("Complete successful audited batch required for final pull")
                plan = json.loads(sftp.file(str(REMOTE / "plan.json"), "r").read().decode())
                write(args.output / "plan.json", plan)
                for block in plan["blocks"]:
                    key = f"{block['case']}_{block['seed']}"
                    folder = args.output / "matched90" / key
                    folder.mkdir(parents=True)
                    for name in ("plan.json", "complete.json", "jit_qualification.json", "native_split_qualification.json",
                                 "v1.json", "v2.json", "alns60.json"):
                        sftp.get(str(REMOTE / "matched90" / key / name), str(folder / name))
        print(json.dumps(current, indent=2))
        if current["exit_code"] not in (None, 0):
            for name in ("chain.log", "smoke03.log", "batch.log", "audit.log"):
                path = args.output / name
                if path.is_file():
                    print(path.read_text(encoding="utf-8")[-4000:])


if __name__ == "__main__":
    main()
