"""Submit one combined development batch or collect its durable outputs."""
import argparse
import json
from pathlib import Path
import shlex
import sys
import time

HERE = Path(__file__).resolve().parent
V2 = HERE.parent.parent
sys.path.insert(0, str(V2 / "round163"))
import host

ROOT = host.BASE / "_maskco_v2_20261208/round165_combined"
NAME = "main01"


def launch(client, sftp):
    resources = json.loads(host.remote_python(client, host.RESOURCE))
    previous = json.loads((HERE.parent / "online/resources_main01.json").read_text())["cores"]
    available = [item["cpu"] for item in resources["cores"] if item["max_sibling_load"] < 40 and item["cpu"] in previous]
    cores = available[:8][:max(0, int((resources["available_ram_GiB"] - 6) // 3))]
    if not cores or resources["free_disk_GiB"] < 2:
        raise RuntimeError("Insufficient available CPU, RAM or disk")
    target = ROOT / NAME
    host.mkdir(sftp, ROOT)
    sftp.mkdir(str(target))
    for name in ("run.py", "recipe.py", "PROTOCOL.md"):
        sftp.put(str(HERE / name), str(target / name))
    cap = 9000
    (HERE / "resources_main01.json").write_text(json.dumps(dict(cores=cores, wall_cap_s=cap, resources=resources), indent=2))
    command = ["timeout", "-k", "10", str(cap), "env", "CUDA_VISIBLE_DEVICES=", "JAX_PLATFORMS=cpu",
               f"PYTHONPATH={host.VENDOR}", "OMP_NUM_THREADS=1", "MKL_NUM_THREADS=1", "OPENBLAS_NUM_THREADS=1",
               "NUMBA_NUM_THREADS=1", host.PYTHON, "-B", str(target / "run.py"), *map(str, cores)]
    script = target / "run.sh"
    with sftp.file(str(script), "wx") as stream:
        stream.write(shlex.join(command) + f" > {target}/driver.log 2>&1\ncode=$?\necho $code > {target}/exit\nexit $code\n")
    host.transport.remote_exec(client, shlex.join(["tmux", "new-session", "-d", "-s", "maskco_165_combined", "bash", str(script)]))
    print(f"Started maskco_165_combined, physical CPUs {cores}", flush=True)


def get_size(sftp, target, n):
    names = [f for f in sftp.listdir(str(target / NAME)) if f"_p{n}_" in f and f.endswith(".json.gz")]
    if len(names) != 80:
        raise ValueError(f"Scale {n} incomplete with {len(names)}/80")
    folder = HERE / NAME
    folder.mkdir(exist_ok=True)
    for name in names:
        p = folder / name
        if not p.exists():
            temporary = p.with_suffix(".part")
            sftp.get(str(target / NAME / name), str(temporary))
            temporary.replace(p)
    print(f"Collected {n}: 80 endpoints", flush=True)


def main():
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument("action", choices=("run", "status", "watch", "get-size"))
    parser.add_argument("--size", type=int, choices=(500, 1000))
    args = parser.parse_args()
    target = ROOT / NAME
    host.HERE = HERE
    host.transport.LOCAL = HERE
    with host.connect() as client, client.open_sftp() as sftp:
        if args.action == "run":
            launch(client, sftp)
            return
        if args.action == "get-size":
            get_size(sftp, target, args.size)
            return
        last = None
        while True:
            record = host.status(client, target, NAME)
            if record != last:
                print(json.dumps(record), flush=True)
                last = record
            if not record["exists"]:
                raise RuntimeError("Missing combined experiment")
            if record["exit"] is not None:
                if args.action == "watch":
                    host.collect(sftp, target, NAME, record)
                break
            if args.action != "watch":
                break
            time.sleep(45)


if __name__ == "__main__":
    main()
