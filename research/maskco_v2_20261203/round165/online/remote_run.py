"""Submit, observe or retrieve the 500-customer online comparison."""
import argparse
import json
from pathlib import Path
import shlex
import sys
import time

HERE = Path(__file__).resolve().parent
V2 = HERE.parent.parent
PRIOR = V2 / "round163"
sys.path.insert(0, str(PRIOR))
import host

ROOT = host.BASE / "_maskco_v2_20261208/round165_online"
NAME = "main01"


def launch(client, sftp):
    resources = json.loads(host.remote_python(client, host.RESOURCE))
    unused = [item["cpu"] for item in resources["cores"] if item["max_sibling_load"] < 40]
    # The concurrent four-core diagnostics take low-numbered admitted physical cores.
    cores = unused[-8:][:max(0, int((resources["available_ram_GiB"] - 6) // 3))]
    if not cores or resources["free_disk_GiB"] < 2:
        raise RuntimeError("Insufficient available physical cores, RAM or disk")
    target = ROOT / NAME
    host.mkdir(sftp, ROOT)
    sftp.mkdir(str(target))
    sources = [HERE / "run.py", HERE / "PROTOCOL.md", V2 / "round159/neighborhood.cpp", V2 / "round160/regret.cpp"]
    sources.extend(PRIOR / name for name in ("construct.py", "trial.py", "descent.cpp", "exchange.cpp", "convergence.py"))
    for source in sources:
        sftp.put(str(source), str(target / source.name))
    cap = 5400
    (HERE / "resources_main01.json").write_text(json.dumps(dict(cores=cores, wall_cap_s=cap, resources=resources), indent=2))
    command = ["timeout", "-k", "10", str(cap), "env", "CUDA_VISIBLE_DEVICES=", "JAX_PLATFORMS=cpu",
               f"PYTHONPATH={host.VENDOR}", "OMP_NUM_THREADS=1", "MKL_NUM_THREADS=1", "OPENBLAS_NUM_THREADS=1",
               "NUMBA_NUM_THREADS=1", host.PYTHON, "-B", str(target / "run.py"), *map(str, cores)]
    script = target / "run.sh"
    with sftp.file(str(script), "wx") as stream:
        stream.write(shlex.join(command) + f" > {target}/driver.log 2>&1\ncode=$?\necho $code > {target}/exit\nexit $code\n")
    host.transport.remote_exec(client, shlex.join(["tmux", "new-session", "-d", "-s", "maskco_165_online", "bash", str(script)]))
    print(f"Started maskco_165_online, physical CPUs {cores}", flush=True)


def main():
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument("action", choices=("run", "status", "watch"))
    args = parser.parse_args()
    host.HERE = HERE
    host.transport.LOCAL = HERE
    with host.connect() as client, client.open_sftp() as sftp:
        if args.action == "run":
            launch(client, sftp)
            return
        last = None
        while True:
            record = host.status(client, ROOT / NAME, NAME)
            if record != last:
                print(json.dumps(record), flush=True)
                last = record
            if not record["exists"]:
                raise RuntimeError("Missing online batch")
            if record["exit"] is not None:
                if args.action == "watch":
                    host.collect(sftp, ROOT / NAME, NAME, record)
                break
            if args.action != "watch":
                break
            time.sleep(45)


if __name__ == "__main__":
    main()
