"""Submit and observe the matched strong-reference batch."""
import argparse
from collections import defaultdict
import json
from pathlib import Path
import shlex
import sys
from statistics import fmean
import time

HERE = Path(__file__).resolve().parent
V2 = HERE.parent.parent
PRIOR = V2 / "round163"
sys.path.insert(0, str(PRIOR))
import host

ROOT = host.BASE / "_maskco_v2_20261208/round165_reference"
NAME = "main01"


def completed_scales(sftp, folder):
    pairs = defaultdict(dict)
    for name in sftp.listdir(str(folder)):
        if name.startswith("block") and name.endswith(".log"):
            with sftp.file(str(folder / name)) as log:
                for line in log.read().decode(errors="replace").splitlines():
                    fields = line.split()
                    if len(fields) == 4 and fields[2] in {"economic_candidate", "cached_ALNS"}:
                        pairs[fields[0], int(fields[1])][fields[2]] = float(fields[3])
    full = {key: values for key, values in pairs.items() if len(values) == 2}
    for n in (1000, 500, 100):
        delta = [v["economic_candidate"] - v["cached_ALNS"] for (case, _), v in full.items() if case.endswith(f"_p{n}")]
        print(json.dumps(dict(N=n, complete_pairs=len(delta), delta_U=fmean(delta) if len(delta) == 16 else None)), flush=True)


def get_size(sftp, folder, size):
    out = HERE / NAME
    out.mkdir(exist_ok=True)
    names = sftp.listdir(str(folder))
    endpoints = [f for f in names if f"_p{size}_" in f and f.endswith(".json.gz")]
    matched = [f for f in names if f.endswith(f"_p{size}.qualification.json")]
    if len(endpoints) != 32 or len(matched) != 8:
        raise ValueError(f"Scale {size} incomplete: {len(endpoints)} endpoints and {len(matched)} qualifications")
    for name in endpoints + matched:
        destination = out / name
        if not destination.exists():
            temporary = destination.with_suffix(".part")
            sftp.get(str(folder / name), str(temporary))
            temporary.replace(destination)
    print(f"Collected {size}: {len(endpoints)} endpoints and {len(matched)} qualification files", flush=True)


def launch(client, sftp):
    resources = json.loads(host.remote_python(client, host.RESOURCE))
    previous = json.loads((HERE.parent / "online/resources_main01.json").read_text())["cores"]
    unused = [item["cpu"] for item in resources["cores"] if item["max_sibling_load"] < 40 and item["cpu"] in previous]
    # Retain the same physical-core reservation as the completed online experiment.
    cores = unused[:8][:max(0, int((resources["available_ram_GiB"] - 6) // 3))]
    if not cores or resources["free_disk_GiB"] < 2:
        raise RuntimeError("Insufficient available CPU, RAM or disk")
    target = ROOT / NAME
    host.mkdir(sftp, ROOT)
    sftp.mkdir(str(target))
    sources = [HERE / "run.py", HERE / "PROTOCOL.md", V2 / "round159/neighborhood.cpp", V2 / "round160/regret.cpp"]
    sources.extend(PRIOR / k for k in ("construct.py", "trial.py", "references.py", "descent.cpp", "exchange.cpp", "convergence.py"))
    for source in sources:
        sftp.put(str(source), str(target / source.name))
    cap = 7200
    (HERE / "resources_main01.json").write_text(json.dumps(dict(cores=cores, wall_cap_s=cap, resources=resources), indent=2))
    command = ["timeout", "-k", "10", str(cap), "env", "CUDA_VISIBLE_DEVICES=", "JAX_PLATFORMS=cpu",
               f"PYTHONPATH={host.VENDOR}", "OMP_NUM_THREADS=1", "MKL_NUM_THREADS=1", "OPENBLAS_NUM_THREADS=1",
               "NUMBA_NUM_THREADS=1", host.PYTHON, "-B", str(target / "run.py"), *map(str, cores)]
    script = target / "run.sh"
    with sftp.file(str(script), "wx") as stream:
        stream.write(shlex.join(command) + f" > {target}/driver.log 2>&1\ncode=$?\necho $code > {target}/exit\nexit $code\n")
    host.transport.remote_exec(client, shlex.join(["tmux", "new-session", "-d", "-s", "maskco_165_reference", "bash", str(script)]))
    print(f"Started maskco_165_reference, physical CPUs {cores}", flush=True)


def main():
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument("action", choices=("run", "status", "watch", "scales", "get-size"))
    parser.add_argument("--size", type=int, choices=(100, 500, 1000))
    args = parser.parse_args()
    host.HERE = HERE
    host.transport.LOCAL = HERE
    target = ROOT / NAME
    with host.connect() as client, client.open_sftp() as sftp:
        if args.action == "run":
            launch(client, sftp)
            return
        if args.action == "scales":
            completed_scales(sftp, target / NAME)
            return
        if args.action == "get-size":
            get_size(sftp, target / NAME, args.size)
            return
        last = None
        while True:
            record = host.status(client, target, NAME)
            if record != last:
                print(json.dumps(record), flush=True)
                last = record
            if not record["exists"]:
                raise RuntimeError("Missing strong-reference batch")
            if record["exit"] is not None:
                if args.action == "watch":
                    host.collect(sftp, target, NAME, record)
                    for name in sftp.listdir(str(target / NAME)):
                        if name.endswith(".qualification.json"):
                            sftp.get(str(target / NAME / name), str(HERE / NAME / name))
                break
            if args.action != "watch":
                break
            time.sleep(45)


if __name__ == "__main__":
    main()
