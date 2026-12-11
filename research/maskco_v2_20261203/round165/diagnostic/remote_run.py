"""Run and retrieve the same-parent diagnostic using the registered 500-customer runtime."""
import argparse
import json
from pathlib import Path
import shlex
import sys
import time

HERE = Path(__file__).resolve().parent
sys.path.insert(0, str(HERE.parents[1] / "round163"))
import host

ROOT = host.ROOT.parent / "round165_diagnostic"
PRIOR = host.ROOT / "candidate01"


def submit(client, sftp, name):
    data = json.loads(host.remote_python(client, host.RESOURCE))
    active = {10, 12, 27, 30, 37, 44, 5, 36}
    cores = [c["cpu"] for c in data["cores"] if c["max_sibling_load"] < 40 and c["cpu"] not in active]
    cores = [c for c in cores if c not in sorted(cores)[-4:]][8:12]
    if not cores or data["available_ram_GiB"] < 8 or data["free_disk_GiB"] < 2:
        raise RuntimeError("Insufficient admitted CPU, RAM or disk")
    target = ROOT / name
    for key in ("trial.py", "strict500.so", "candidate01/C1_10_1_p500_73811_economic_candidate.json.gz"):
        sftp.stat(str(PRIOR / key))
    host.mkdir(sftp, ROOT)
    sftp.mkdir(str(target))
    for key in ("run.py", "PROTOCOL.md"):
        sftp.put(str(HERE / key), str(target / key))
    (HERE / f"resources_{name}.json").write_text(json.dumps(dict(cores=cores, resources=data), indent=2))
    command = ["timeout", "-k", "10", "2700", "env", "CUDA_VISIBLE_DEVICES=", "JAX_PLATFORMS=cpu",
               f"PYTHONPATH={host.VENDOR}", "OPENBLAS_NUM_THREADS=1", "MKL_NUM_THREADS=1", "OMP_NUM_THREADS=1",
               "NUMBA_NUM_THREADS=1", host.PYTHON, "-B", str(target / "run.py"), name, *map(str, cores)]
    launcher = target / "run.sh"
    with sftp.file(str(launcher), "wx") as stream:
        stream.write(shlex.join(command) + f" > {target}/driver.log 2>&1\n"
                     f"code=$?\necho $code > {target}/exit\nexit $code\n")
    host.transport.remote_exec(client, shlex.join(["tmux", "new-session", "-d", "-s",
                                                  f"maskco165_diagnostic_{name}", "bash", str(launcher)]))
    print("Started diagnostic on physical CPUs", cores, flush=True)


def main():
    parser = argparse.ArgumentParser()
    parser.add_argument("action", choices=("run", "watch", "status"))
    parser.add_argument("name", nargs="?", default="batch01")
    args = parser.parse_args()
    host.HERE = HERE
    host.transport.LOCAL = HERE
    with host.connect() as client, client.open_sftp() as sftp:
        if args.action == "run":
            submit(client, sftp, args.name)
            return
        last = None
        while True:
            record = host.status(client, ROOT / args.name, args.name)
            if record != last:
                print(json.dumps(record), flush=True)
                last = record
            if not record["exists"]:
                raise FileNotFoundError(ROOT / args.name)
            if record["exit"] is not None:
                if args.action == "watch":
                    host.collect(sftp, ROOT / args.name, args.name, record)
                break
            if args.action == "status":
                break
            time.sleep(12)


if __name__ == "__main__":
    main()
