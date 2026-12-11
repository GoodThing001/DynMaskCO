"""Submit or retrieve a development batch for the strict pricing kernel."""
import argparse
import json
from pathlib import Path
import shlex
import sys
import time

HERE = Path(__file__).resolve().parent
V2 = HERE.parents[1]
sys.path.insert(0, str(V2 / "round163"))
import host

ROOT = host.BASE / "_maskco_v2_20261208/round165_kernel"


def launch(client, sftp, name):
    resource = json.loads(host.remote_python(client, host.RESOURCE))
    reserved = {10,12,27,30,37,44,5,36,23,25,26,28}
    cpus = sorted((r["cpu"] for r in resource["cores"] if r["max_sibling_load"] < 40 and
                   r["cpu"] not in reserved), reverse=True)[:4]
    if name == "factor01":
        cpus = [r["cpu"] for r in resource["cores"]
                if r["cpu"] in {1,2,3,4,6,13} and r["max_sibling_load"] < 40][:1]
    elif name != "medium01":
        cpus = json.loads((HERE / "resources_medium01.json").read_text())["cores"]
        needed = 1 if name.startswith("refs") else len(cpus)
        while sum(r["cpu"] in cpus and r["max_sibling_load"] < 40 for r in resource["cores"]) < needed:
            busy = [(r["cpu"],r["max_sibling_load"]) for r in resource["cores"]
                    if r["cpu"] in cpus and r["max_sibling_load"] >= 40]
            print("Waiting for matched CPU lanes", busy, flush=True)
            time.sleep(30)
            resource = json.loads(host.remote_python(client, host.RESOURCE))
    if not cpus or resource["available_ram_GiB"] < 5 + 2*len(cpus) or resource["free_disk_GiB"] < 2:
        raise RuntimeError("Insufficient CPU, RAM or disk")
    target = ROOT / name
    host.mkdir(sftp, ROOT)
    sftp.mkdir(str(target))
    files = [HERE / f for f in ("run.py", "reuse.cpp", "solve_instance.py", "PROTOCOL.md")]
    files += [V2 / "round163" / f for f in ("trial.py", "construct.py", "convergence.py", "descent.cpp", "exchange.cpp")]
    files += [V2 / "round159/neighborhood.cpp", V2 / "round160/regret.cpp"]
    if name.startswith("refs"):
        files.append(V2 / "round163/references.py")
        cores = [r for r in resource["cores"] if r["cpu"] in cpus]
        with sftp.file(str(target / "lanes.json"), "wx") as f:
            f.write(json.dumps(cores))
    for source in files:
        sftp.put(str(source), str(target / source.name))
    (HERE / f"resources_{name}.json").write_text(json.dumps(dict(cores=cpus, resources=resource), indent=2))
    wall_cap = 9000 if name.startswith("refs") else 4800
    command = ["timeout", "-k", "15", str(wall_cap), "taskset", "-c", ",".join(map(str,cpus)), "env",
               "CUDA_VISIBLE_DEVICES=", "JAX_PLATFORMS=cpu", f"PYTHONPATH={host.VENDOR}",
               "OMP_NUM_THREADS=1", "MKL_NUM_THREADS=1", "OPENBLAS_NUM_THREADS=1", "NUMBA_NUM_THREADS=1",
               host.PYTHON, "-B", str(target / "run.py"), name, *map(str,cpus)]
    with sftp.file(str(target / "run.sh"), "wx") as f:
        f.write(shlex.join(command) + f" > {target}/driver.log 2>&1\ncode=$?\necho $code > {target}/exit\nexit $code\n")
    host.transport.remote_exec(client, shlex.join(["tmux", "new-session", "-d", "-s", "maskco_kernel_" + name,
                                                  "bash", str(target / "run.sh")]))
    print("Started", name, "on physical CPUs", cpus)


def main():
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument("action", choices=("run", "status", "collect", "watch", "slice", "platform"))
    parser.add_argument("name", choices=("medium01", "scales01", "refs01", "refs02", "factor01"))
    parser.add_argument("--size", type=int, choices=(100,500,1000))
    args = parser.parse_args()
    host.HERE = HERE
    host.transport.LOCAL = HERE
    with host.connect() as client, client.open_sftp() as sftp:
        target = ROOT / args.name
        if args.action == "platform":
            platform_info = json.loads(host.remote_python(client, """
import json, platform, subprocess, sys
from pathlib import Path
models = [s.split(':',1)[1].strip() for s in Path('/proc/cpuinfo').read_text().splitlines()
          if s.startswith('model name')]
print(json.dumps(dict(cpu=models[0], kernel=platform.release(), python=sys.version.split()[0],
                     compiler=subprocess.check_output(['g++', '--version'], text=True).splitlines()[0],
                     build_flags='-O3 -std=c++17 -fPIC -shared', solver_threads=1)))
"""))
            (HERE / "platform.json").write_text(json.dumps(platform_info, indent=2))
            print(platform_info)
            return
        if args.action == "run":
            launch(client, sftp, args.name)
            return
        if args.action == "slice":
            if args.name != "refs02" or args.size is None:
                parser.error("Specify refs02 and --size for a complete comparator panel")
            out = target / args.name
            files = [f for f in sftp.listdir(str(out)) if f.endswith(".json.gz") and f"_p{args.size}_" in f]
            if len(files) != 80:
                print(f"{args.size}: {len(files)}/80 comparator endpoints")
                return
            local = HERE / args.name
            local.mkdir(exist_ok=True)
            for f in files:
                sftp.get(str(out/f), str(local/f))
            print(f"Retrieved {len(files)} completed comparator endpoints")
            return
        state = host.status(client, target, args.name)
        if args.action == "status" and args.name.startswith("refs"):
            print(host.remote_python(client, f"""
from pathlib import Path
from collections import Counter
out = Path({str(target / args.name)!r})
print({{'blocks_started':len(list(out.glob('block*.log'))),
        'size_counts':dict(Counter(f.name.rsplit('_p',1)[-1].split('_')[0] for f in out.glob('*.json.gz')))}})
""").strip())
        if args.action == "watch":
            last_count = -1
            last_errors = []
            while state["exists"] and state["exit"] is None:
                if state["cells"] != last_count:
                    print(f"{args.name}: {state['cells']} endpoints", flush=True)
                    last_count = state["cells"]
                if state["errors"] != last_errors:
                    print(json.dumps(state["errors"]), flush=True)
                    last_errors = state["errors"]
                time.sleep(45)
                state = host.status(client, target, args.name)
        print(json.dumps(state))
        if state["cells"] and not args.name.startswith("refs") and not (HERE / args.name / "equivalence.csv").exists():
            (HERE / args.name).mkdir(exist_ok=True)
            sftp.get(str(target / args.name / "equivalence.csv"), str(HERE / args.name / "equivalence.csv"))
        if args.action in ("collect", "watch") and state["exit"] is not None:
            host.collect(sftp, target, args.name, state)
            if state["exit"] == "0" and not args.name.startswith("refs"):
                sftp.get(str(target / args.name / "equivalence.csv"), str(HERE / args.name / "equivalence.csv"))
            if args.name.startswith("refs") and not (HERE / "single_instance.json.gz").exists():
                sftp.get(str(ROOT / "refs01/single_instance.json.gz"), str(HERE / "single_instance.json.gz"))


if __name__ == "__main__":
    main()
