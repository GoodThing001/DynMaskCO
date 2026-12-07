"""Generate and retrieve frozen heatmaps only after both non-learning label gates."""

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

REMOTE = PurePosixPath("/home/hzeng/project/MASKCO-Main/_maskco_v2_20261205/frozen_context_heats01")
SESSION = "maskco_frozen_context_heats01"


def write(path, value):
    path.write_text(json.dumps(value, indent=2, allow_nan=False) + "\n", encoding="utf-8")


def read(path):
    return json.loads(path.read_text(encoding="utf-8"))


def current(client):
    code = f'''import os,json,psutil,subprocess
from pathlib import Path
p=Path({str(REMOTE)!r})
print(json.dumps(dict(exists=p.exists(),exit_code=int((p/'heat.exit').read_text()) if (p/'heat.exit').is_file() else None,complete=json.loads((p/'heat_bank01/complete.json').read_text()) if (p/'heat_bank01/complete.json').is_file() else None,tmux_alive=subprocess.run(['tmux','has-session','-t',{SESSION!r}],capture_output=True).returncode==0,workers=[dict(pid=q.info['pid'],cpu=q.cpu_affinity()) for q in psutil.process_iter(['pid','name','cmdline']) if q.info['pid']!=os.getpid() and 'python' in(q.info['name'] or '').lower() and any({str(REMOTE)!r} in s for s in(q.info['cmdline'] or []))])))'''
    return json.loads(remote_python(client, code))


def gates():
    contexts = read(HERE / "collect_data01/summary.json")
    labels = read(HERE / "labels01/summary.json")
    manifest = read(HERE / "collect_data01/manifest.json")
    if (contexts.get("status") != "COMPLETE" or contexts.get("pools") != 40
        or contexts.get("parent_audits") != 20 or labels.get("status") != "COMPLETE" or len(manifest["pools"]) != 40):
        raise ValueError("Locked non-learning contexts and root strict labels must both be complete before model inference")
    return contexts, labels, manifest


def main():
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument("--mode", choices=("launch", "poll", "pull"), required=True)
    parser.add_argument("--output", type=Path, required=True)
    args = parser.parse_args()
    args.output.mkdir(parents=True, exist_ok=False)
    transport.LOCAL = args.output
    if args.mode == "launch":
        contexts, labels, manifest = gates()
        write(args.output / "label_gates_before_model.json", dict(contexts=contexts, strict_labels=labels))
    with connect() as client:
        state = current(client)
        if args.mode == "launch":
            if state["exists"] or state["workers"] or state["tmux_alive"]:
                raise ValueError("Existing heat bank directory or worker; inspect without relaunching")
            resource = json.loads(remote_python(client, RESOURCE))
            write(args.output / "resources.json", resource)
            available = [r for r in resource["cores"] if r["max_sibling_load"] < 40]
            if not available or resource["available_ram_GiB"] < 4 or resource["free_disk_GiB"] < 1:
                write(args.output / "status.json", dict(status="WAITING_RESOURCE"))
                print("WAITING_RESOURCE")
                return
            cpu = available[0]["cpu"]
            inputs = {"manifest.json": HERE / "collect_data01/manifest.json",
                      "development_inputs.json": HERE.parent / "round15/bundle02/development_inputs.json",
                      "exported_task.py": HERE.parent / "round15/bundle02/exported_task.py"}
            with client.open_sftp() as sftp:
                mkdir(sftp, REMOTE / "heat_inputs01")
                for name, source in inputs.items():
                    sftp.put(str(source), str(REMOTE / "heat_inputs01" / name))
                sftp.put(str(HERE / "heat_worker.py"), str(REMOTE / "heat_worker.py"))
                command = ["env", "JAX_PLATFORMS=cpu", "CUDA_VISIBLE_DEVICES=", "OMP_NUM_THREADS=1",
                           "OPENBLAS_NUM_THREADS=1", "MKL_NUM_THREADS=1", "taskset", "-c", str(cpu), PYTHON, "-B",
                           str(REMOTE / "heat_worker.py"), "--cpu", str(cpu), "--input", str(REMOTE / "heat_inputs01"),
                           "--output", str(REMOTE / "heat_bank01")]
                shell = "\n".join(("#!/bin/bash", "set +e", shlex.join(command) + " > " + shlex.quote(str(REMOTE / "heat.log")) + " 2>&1",
                                     "result_code=$?", "printf '%s\\n' \"$result_code\" > " + shlex.quote(str(REMOTE / "heat.exit")),
                                     "exit \"$result_code\"", ""))
                with sftp.file(str(REMOTE / "heat_run.sh"), "w") as stream:
                    stream.write(shell)
            transport.remote_exec(client, shlex.join(["tmux", "new-session", "-d", "-s", SESSION, "bash", str(REMOTE / "heat_run.sh")]))
            write(args.output / "launch.json", dict(remote=str(REMOTE), tmux=SESSION, cpu=cpu, command=command))
        state = current(client)
        write(args.output / "state.json", state)
        with client.open_sftp() as sftp:
            try:
                sftp.get(str(REMOTE / "heat.log"), str(args.output / "heat.log"))
            except FileNotFoundError:
                pass
            if args.mode == "pull":
                if state["exit_code"] != 0 or state["complete"] is None or state["complete"]["heatmaps"] != 40:
                    raise ValueError("Forty completed frozen heatmaps with exit0 are required")
                bank = HERE / "heat_bank01"
                bank.mkdir(exist_ok=False)
                for name in ("heatmaps.npz", "metadata.json", "complete.json"):
                    sftp.get(str(REMOTE / "heat_bank01" / name), str(bank / name))
        print(json.dumps(state, indent=2))
        if state["exit_code"] not in (None, 0) and (args.output / "heat.log").is_file():
            print((args.output / "heat.log").read_text(encoding="utf-8")[-6000:])


if __name__ == "__main__":
    main()
