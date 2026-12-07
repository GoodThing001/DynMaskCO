"""Launch once, monitor and retrieve the pinned Linux label collection."""

import argparse
import json
from pathlib import Path, PurePosixPath
import shlex
import sys
from time import monotonic, sleep

from collect_masks import audit, prepare, read, write


HERE = Path(__file__).resolve().parent
sys.path[:0] = [str(HERE.parent / directory) for directory in ("round13", "round15")]
from remote_readiness import connect, remote_python
from deploy_smoke import RESOURCE, mkdir
from host_access import PYTHON, transport

transport.LOCAL = HERE
REMOTE = PurePosixPath("/home/hzeng/project/MASKCO-Main/_maskco_v2_20261204/mask_labels01")
SESSION = "maskco_spatial_labels01"
FROZEN = HERE.parent / "round15/bundle02/frozen_solver"


def launch(client, output):
    sample = json.loads(remote_python(client, RESOURCE))
    write(output / "resources.json", sample)
    available = [row for row in sample["cores"] if row["max_sibling_load"] < 40]
    if len(available) < 2 or sample["available_ram_GiB"] < 4 or sample["free_disk_GiB"] < 2:
        raise RuntimeError("Expected two low-load physical cores, 4 GiB available RAM, and 2 GiB free disk")
    chosen = [available[0]]
    for row in available[1:]:
        if abs(row["cpu"] - chosen[0]["cpu"]) > 1:
            chosen.append(row)
            break
    if len(chosen) != 2:
        raise RuntimeError("Expected two separate non-adjacent core allocations")
    cores = [row["cpu"] for row in chosen]
    dispatch = {"cpus": cores, "topology": chosen, "remote": str(REMOTE), "tmux": SESSION}
    command = ["env", "JAX_PLATFORMS=cpu", "CUDA_VISIBLE_DEVICES=", "OMP_NUM_THREADS=1",
               "OPENBLAS_NUM_THREADS=1", "MKL_NUM_THREADS=1", PYTHON, "-B", str(REMOTE / "native_labels.py")]
    wrapper = "\n".join((
        "#!/bin/bash", shlex.join(command) + " > " + shlex.quote(str(REMOTE / "batch.log")) + " 2>&1",
        "code=$?", "printf '%s\\n' \"$code\" > " + shlex.quote(str(REMOTE / "batch.exit")), 'exit "$code"', "",
    ))
    with client.open_sftp() as sftp:
        try:
            sftp.stat(str(REMOTE))
        except FileNotFoundError:
            pass
        else:
            raise ValueError("The remote batch directory exists. Use follow mode for the existing job.")
        mkdir(sftp, REMOTE / "frozen_solver")
        for name in ("plan.json", "inputs.json"):
            sftp.put(str(output / name), str(REMOTE / name))
        sftp.put(str(HERE / "native_labels.py"), str(REMOTE / "native_labels.py"))
        for name in ("pool_search.py", "masked_repair.cpp", "block_split.py", "split_order.cpp"):
            sftp.put(str(FROZEN / name), str(REMOTE / "frozen_solver" / name))
        write(output / "dispatch.json", dispatch)
        sftp.put(str(output / "dispatch.json"), str(REMOTE / "dispatch.json"))
        with sftp.file(str(REMOTE / "run.sh"), "w") as stream:
            stream.write(wrapper)
    transport.remote_exec(client, shlex.join(["tmux", "new-session", "-d", "-s", SESSION, "bash", str(REMOTE / "run.sh")]))
    print("Started", str(REMOTE), "on", cores, flush=True)


def follow(client, output):
    code = f'''import json
from pathlib import Path
p=Path({str(REMOTE)!r})
status=json.loads((p/'state.json').read_text()) if (p/'state.json').is_file() else None
code=int((p/'batch.exit').read_text()) if (p/'batch.exit').is_file() else None
print(json.dumps(dict(state=status,exit=code,parents=len(list((p/'native').glob('*.json'))))))'''
    begin, previous = monotonic(), None
    while monotonic() - begin < 720:
        state = json.loads(remote_python(client, code))
        if state != previous:
            write(output / "state.json", state)
            print(state, flush=True)
            previous = state
        if state["exit"] is not None:
            break
        sleep(20)
    else:
        raise TimeoutError("The private tmux job can be checked separately in follow mode")
    with client.open_sftp() as sftp:
        for name in ("batch.log", "batch.exit", "worker0.log", "worker1.log",
                     "worker0_complete.json", "worker1_complete.json"):
            try:
                sftp.get(str(REMOTE / name), str(output / name))
            except FileNotFoundError:
                if state["exit"] == 0:
                    raise
        if state["exit"] or state["parents"] != 30 or state["state"]["state"] != "COMPLETE":
            raise RuntimeError(f"Private label collection did not complete: {state}")
        (output / "native").mkdir(exist_ok=True)
        for parent_id in read(output / "plan.json")["parents"]:
            name = f"{parent_id}.json"
            sftp.get(str(REMOTE / "native" / name), str(output / "native" / name))


def main():
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument("mode", choices=("launch", "follow"))
    parser.add_argument("--output", type=Path, required=True)
    args = parser.parse_args()
    output = args.output.resolve()
    if args.mode == "launch" and not (output / "plan.json").is_file():
        output.mkdir(parents=True, exist_ok=False)
        prepare(output)
    with connect() as client:
        if args.mode == "launch":
            launch(client, output)
        follow(client, output)
    audit(output)


if __name__ == "__main__":
    main()
