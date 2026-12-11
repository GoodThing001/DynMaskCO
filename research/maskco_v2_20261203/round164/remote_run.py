"""Launch one registered batch or observe and retrieve its durable output."""
import argparse
import json
from pathlib import Path
import shlex
import sys
import time

HERE = Path(__file__).resolve().parent
PRIOR = HERE.parent / "round163"
sys.path.insert(0, str(PRIOR))
import host as transport

ROOT = transport.BASE / "_maskco_v2_20261208/round164_supplement"
FILES = ("trial.py", "references.py", "construct.py", "convergence.py", "descent.cpp", "exchange.cpp")


def launch(client, sftp, name):
    resources = json.loads(transport.remote_python(client, transport.RESOURCE))
    smoke = name.startswith("smoke")
    limit = 4 if smoke else 16
    cpus = [entry["cpu"] for entry in resources["cores"] if entry["max_sibling_load"] < 40][:limit]
    cpus = cpus[:max(0, int((resources["available_ram_GiB"] - 6) // 3))]
    if len(cpus) < (2 if smoke else 8) or resources["free_disk_GiB"] < 2:
        raise RuntimeError("Insufficient available physical cores, RAM or disk for the registered batch")
    cap = {"regret01": 3600}.get(name, 1800 if smoke else 9000)
    target = ROOT / name
    transport.mkdir(sftp, ROOT)
    sftp.mkdir(str(target))
    sources = [HERE / key for key in ("run.py", "panel.json", "PROTOCOL.md")]
    sources.extend(PRIOR / key for key in FILES)
    sources.extend((HERE.parent / "round159/neighborhood.cpp", HERE.parent / "round160/regret.cpp"))
    for source in sources:
        sftp.put(str(source), str(target / source.name))
    (HERE / f"resources_{name}.json").write_text(json.dumps(dict(cores=cpus, wall_cap_s=cap, resources=resources), indent=2))
    command = ["timeout", "-k", "10", str(cap), "env", "CUDA_VISIBLE_DEVICES=", "JAX_PLATFORMS=cpu",
               f"PYTHONPATH={transport.VENDOR}", "OMP_NUM_THREADS=1", "MKL_NUM_THREADS=1", "OPENBLAS_NUM_THREADS=1",
               "NUMBA_NUM_THREADS=1", transport.PYTHON, "-B", str(target / "run.py"), name, *map(str, cpus)]
    shell = target / "run.sh"
    with sftp.file(str(shell), "wx") as stream:
        stream.write(shlex.join(command) + f" > {target}/driver.log 2>&1\n"
                     f"code=$?\necho $code > {target}/exit\nexit $code\n")
    session = f"maskco_164_{name}"
    transport.transport.remote_exec(client, shlex.join(["tmux", "new-session", "-d", "-s", session, "bash", str(shell)]))
    print(f"Started {session}, timeout {cap}s, physical CPUs {cpus}", flush=True)


def main():
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument("action", choices=("run", "watch", "status"))
    parser.add_argument("name", choices=("smoke01", "smoke02", "main01", "regret01"))
    args = parser.parse_args()
    transport.HERE = HERE
    transport.transport.LOCAL = HERE
    with transport.connect() as client, client.open_sftp() as sftp:
        if args.action == "run":
            launch(client, sftp, args.name)
            return
        previous = None
        target = ROOT / args.name
        while True:
            record = transport.status(client, target, args.name)
            if record != previous:
                print(json.dumps(record), flush=True)
                previous = record
            if not record["exists"]:
                raise RuntimeError("No launched batch exists")
            if record["exit"] is not None:
                if args.action == "watch":
                    transport.collect(sftp, target, args.name, record)
                break
            if args.action != "watch":
                break
            time.sleep(45)


if __name__ == "__main__":
    main()
