"""Submit once, observe, or retrieve a named from-instance development batch."""
import argparse
import json
import math
from pathlib import Path
import re
import shlex
import sys
import time

HERE = Path(__file__).resolve().parent
sys.path.insert(0, str(HERE.parent / "external_scale01"))
from remote import BASE, PYTHON, RESOURCE, VENDOR, connect, mkdir, remote_python, transport

ROOT = BASE / "_maskco_v2_20261208/round163_from_raw"
DEADLINE = 1796816682


def launch(client, sftp, target, name):
    resources = json.loads(remote_python(client, RESOURCE))
    small_batches = ("smoke", "screen", "context", "engine", "portfolio", "tail", "exchange", "prefix", "expand")
    core_limit = (3 if name.startswith(("refcheck", "adaptcheck")) else 6 if name.startswith(small_batches)
                  else 8 if name.startswith(("hundred", "attribution")) else 12)
    excluded = {cpu for receipt in HERE.glob("resources_*.json")
                if not (HERE / receipt.stem.removeprefix("resources_") / "receipt.json").exists()
                for cpu in json.loads(receipt.read_text())["cores"]}
    cores = [entry["cpu"] for entry in resources["cores"]
             if entry["max_sibling_load"] < 40 and entry["cpu"] not in excluded][:core_limit]
    cores = cores[:max(0, int((resources["available_ram_GiB"] - 6) // 3))]
    if not cores or resources["free_disk_GiB"] < 2:
        raise RuntimeError("No admitted CPU, RAM or disk capacity")
    remaining = int(DEADLINE - time.time()) - 35
    estimate = 180 if name.startswith(("smoke", "enginecheck")) else 960
    if name.startswith("reference"):
        estimate = math.ceil(48 / len(cores)) * (7 * 60 + 120)
    if name.startswith("candidate"):
        estimate = math.ceil(48 / len(cores)) * (6 * 60 + 120)
    if name.startswith("hundredrep"):
        estimate = math.ceil(32 / len(cores)) * (4 * 60 + 120)
    elif name.startswith("hundred"):
        estimate = math.ceil(16 / len(cores)) * (9 * 60 + 120)
    if name.startswith(("adaptive", "adaptcheck")):
        profile = json.loads((HERE / "adaptive.json").read_text())
        pilot = name.startswith("adaptcheck")
        count = (2 if pilot else 16) * len(profile["seeds"])
        estimate = math.ceil(count / len(cores)) * ((1 if pilot else 2) * len(profile["arms"]) *
                                                   profile["hard_cap_s"] + 120)
    if remaining < estimate:
        raise RuntimeError("Insufficient time for this batch")
    mkdir(sftp, target.parent)
    sftp.mkdir(str(target))
    sources = (HERE / "construct.py", HERE / "trial.py", HERE / "references.py", HERE / "descent.cpp", HERE / "exchange.cpp",
               HERE / "convergence.py", HERE / "PROTOCOL.md",
               HERE.parent / "round159/neighborhood.cpp", HERE.parent / "round160/regret.cpp")
    if name.startswith(("adaptcheck", "adaptive")):
        sources += (HERE / "adaptive.json",)
    for source in sources:
        sftp.put(str(source), str(target / source.name))
    (HERE / f"resources_{name}.json").write_text(json.dumps(dict(cores=cores, resources=resources), indent=2))
    command = ["timeout", "-k", "10", str(remaining), "env", "CUDA_VISIBLE_DEVICES=", "JAX_PLATFORMS=cpu",
               f"PYTHONPATH={VENDOR}", "OMP_NUM_THREADS=1", "MKL_NUM_THREADS=1", "OPENBLAS_NUM_THREADS=1",
               "NUMBA_NUM_THREADS=1", PYTHON, "-B", str(target / "trial.py"), name, *map(str, cores)]
    script = target / "run.sh"
    with sftp.file(str(script), "wx") as stream:
        stream.write(shlex.join(command) + f" > {target}/driver.log 2>&1\n"
                     f"code=$?\necho $code > {target}/exit\nexit $code\n")
    session = f"maskco_163_{name}"
    transport.remote_exec(client, shlex.join(["tmux", "new-session", "-d", "-s", session, "bash", str(script)]))
    print(f"Started {session}, physical CPUs {cores}", flush=True)


def status(client, target, name):
    return json.loads(remote_python(client, f"""
import json
from pathlib import Path
p = Path({str(target)!r})
out = p / {name!r}
receipt = p / 'exit'
logs = []
for logfile in sorted(out.glob('block*.log')):
    content = logfile.read_text(errors='replace')
    trace = content.rsplit('Traceback (most recent call last)', 1)[-1]
    if trace != content and 'CUDA_ERROR_NO_DEVICE' not in trace:
        logs.append([logfile.name, trace[-1700:]])
print(json.dumps(dict(exists=p.is_dir(), cells=len(list(out.glob('*.json.gz'))), errors=logs[:3],
                      exit=receipt.read_text().strip() if receipt.exists() else None,
                      driver=(p/'driver.log').read_text(errors='replace')[-1200:] if receipt.exists() else '')))
"""))


def collect(sftp, target, name, record):
    folder = HERE / name
    folder.mkdir(exist_ok=True)
    if record["cells"] or record["errors"]:
        for file in sftp.listdir(str(target / name)):
            if file.endswith((".json.gz", ".log")):
                sftp.get(str(target / name / file), str(folder / file))
    sftp.get(str(target / "driver.log"), str(folder / "driver.log"))
    (folder / "receipt.json").write_text(json.dumps(record, indent=2))


def main():
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument("mode", choices=("run", "status", "collect", "watch"))
    parser.add_argument("names", nargs="+")
    args = parser.parse_args()
    names = args.names
    legal = (r"(?:smoke|paired|refcheck|reference|screen|context|enginecheck|engine|portfolio|tail|exchange|prefix|candidate|expand|"
             r"hundred(?:rep)?|attribution|adaptcheck|adaptive)[0-9]{2}")
    if any(not re.fullmatch(legal, name) for name in names):
        parser.error("use a named development batch")
    transport.LOCAL = HERE
    with connect() as client, client.open_sftp() as sftp:
        if args.mode == "run":
            if len(names) != 1:
                parser.error("launch one batch at a time")
            launch(client, sftp, ROOT / names[0], names[0])
            return
        previous = {}
        pending = set(names)
        while pending:
            for name in sorted(pending):
                target = ROOT / name
                record = status(client, target, name)
                if previous.get(name) != record:
                    print(json.dumps(dict(name=name, **record)), flush=True)
                    previous[name] = record
                if not record["exists"]:
                    raise ValueError(f"No launched batch at {target}")
                if record["exit"] is not None:
                    if args.mode in ("collect", "watch"):
                        collect(sftp, target, name, record)
                    pending.remove(name)
            if args.mode != "watch" or not pending or time.time() > DEADLINE + 10:
                break
            time.sleep(45)


if __name__ == "__main__":
    main()
