"""Stage the isolated comparison bundle and launch its one registered Linux smoke."""

import argparse
import json
from pathlib import Path, PurePosixPath
import shlex
import sys

HERE = Path(__file__).resolve().parent
sys.path.insert(0, str(HERE.parent / "round13"))
from remote_readiness import connect, remote_python
from host_access import transport, PYTHON

transport.LOCAL = HERE

REMOTE = PurePosixPath("/home/hzeng/project/MASKCO-Main/_maskco_v2_20261204/v1_matched01")
SESSION = "maskco_v2_v1_smoke01"


RESOURCE = '''import os,json,psutil,shutil
from pathlib import Path
load=psutil.cpu_percent(interval=2,percpu=True)
cores={}
for cpu in os.sched_getaffinity(0):
 p=Path(f'/sys/devices/system/cpu/cpu{cpu}/topology')
 key=tuple((p/n).read_text().strip() for n in ('physical_package_id','core_id'))
 cores.setdefault(key,[]).append(cpu)
print(json.dumps(dict(available_ram_GiB=psutil.virtual_memory().available/2**30,free_disk_GiB=shutil.disk_usage('/home/hzeng/project/MASKCO-Main').free/2**30,cores=sorted([dict(cpu=min(v),siblings=v,max_sibling_load=max(load[c] for c in v)) for v in cores.values()],key=lambda r:r['max_sibling_load']),python=[dict(pid=p.info['pid'],name=p.info['name']) for p in psutil.process_iter(['pid','name']) if 'python' in (p.info['name'] or '').lower()])))'''


def mkdir(sftp, path):
    parts = PurePosixPath(path).parts
    current = PurePosixPath(parts[0])
    for part in parts[1:]:
        current /= part
        try:
            sftp.stat(str(current))
        except FileNotFoundError:
            sftp.mkdir(str(current))


def main():
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument("--bundle", type=Path, required=True)
    parser.add_argument("--output", type=Path, required=True)
    args = parser.parse_args()
    args.output.mkdir(parents=True, exist_ok=False)
    with connect() as client:
        resources = json.loads(remote_python(client, RESOURCE))
        (args.output / "resources.json").write_text(json.dumps(resources, indent=2) + "\n", encoding="utf-8")
        eligible = [r for r in resources["cores"] if r["max_sibling_load"] < 40]
        if not eligible or resources["available_ram_GiB"] < 4 or resources["free_disk_GiB"] < 2:
            result = dict(status="WAITING_RESOURCE", remote=str(REMOTE), eligible_core_count=len(eligible))
            (args.output / "status.json").write_text(json.dumps(result, indent=2) + "\n", encoding="utf-8")
            print(json.dumps(result))
            return
        cpu = eligible[0]["cpu"]
        with client.open_sftp() as sftp:
            try:
                sftp.stat(str(REMOTE))
            except FileNotFoundError:
                pass
            else:
                raise ValueError("Private smoke directory already exists; do not upload or launch twice")
            mkdir(sftp, REMOTE)
            for path in sorted(args.bundle.rglob("*")):
                if not path.is_file():
                    continue
                relative = path.relative_to(args.bundle).as_posix()
                target = REMOTE / "bundle" / relative
                mkdir(sftp, target.parent)
                sftp.put(str(path), str(target))
        vendor = REMOTE / "vendor"
        install = ["taskset", "-c", str(cpu), PYTHON, "-m", "pip", "install", "--quiet", "--no-cache-dir",
                   "--no-deps", "--only-binary=:all:", "--target", str(vendor), "numba==0.61.2", "llvmlite==0.44.0"]
        transport.remote_exec(client, shlex.join(install))
        smoke = REMOTE / "runs/smoke01"
        command = ["env", f"PYTHONPATH={vendor}", "JAX_PLATFORMS=cpu", "CUDA_VISIBLE_DEVICES=",
                   "OMP_NUM_THREADS=1", "OPENBLAS_NUM_THREADS=1", "MKL_NUM_THREADS=1", "taskset", "-c", str(cpu),
                   PYTHON, "-B", str(REMOTE / "bundle/v1_v2_matched.py"), "--case", "vrppdl_be_fr_2_f_p100",
                   "--seed", "72319", "--cpu", str(cpu), "--smoke", "--output", str(smoke)]
        runner = "\n".join(("#!/bin/bash", "set +e", shlex.join(command) + " > " + shlex.quote(str(REMOTE / "smoke.log")) + " 2>&1",
                              "result_code=$?", "printf '%s\\n' \"$result_code\" > " + shlex.quote(str(REMOTE / "smoke.exit")),
                              "exit \"$result_code\"", ""))
        with client.open_sftp() as sftp:
            with sftp.file(str(REMOTE / "run_smoke.sh"), "w") as stream:
                stream.write(runner)
        launch = ["tmux", "new-session", "-d", "-s", SESSION, "bash", str(REMOTE / "run_smoke.sh")]
        transport.remote_exec(client, shlex.join(launch))
        result = dict(status="RUNNING", remote=str(REMOTE), tmux=SESSION, cpu=cpu, private_vendor=str(vendor),
                      command=command, output=str(smoke))
        (args.output / "status.json").write_text(json.dumps(result, indent=2) + "\n", encoding="utf-8")
        print(json.dumps(result, indent=2))


if __name__ == "__main__":
    main()
