"""Execute the registered short probe in a fresh private Linux directory."""

import argparse
import json
from pathlib import Path, PurePosixPath
import shlex
import sys

from mask_probe import audit, prepare, write


HERE = Path(__file__).resolve().parent
sys.path[:0] = [str(HERE.parent / name) for name in ("round13", "round15")]
from remote_readiness import connect, remote_python
from deploy_smoke import RESOURCE, mkdir
from host_access import PYTHON, transport


transport.LOCAL = HERE
REMOTE = PurePosixPath("/home/hzeng/project/MASKCO-Main/_maskco_v2_20261204/mask_eligibility01")
FROZEN = HERE.parent / "round15/bundle02/frozen_solver"
ROUND22_RESERVED = {2, 3, 50, 51}


def main():
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument("--output", type=Path, required=True)
    args = parser.parse_args()
    output = args.output.resolve()
    plan, results = output / "plan.json", output / "native_results.json"
    if not plan.is_file():
        output.mkdir(parents=True, exist_ok=False)
        prepare(plan)
    with connect() as client:
        resources = json.loads(remote_python(client, RESOURCE))
        write(output / "resources.json", resources)
        eligible = [row for row in resources["cores"] if row["max_sibling_load"] < 40
                    and ROUND22_RESERVED.isdisjoint(row["siblings"])]
        if not eligible or resources["available_ram_GiB"] < 4 or resources["free_disk_GiB"] < 2:
            raise RuntimeError("No eligible unreserved CPU, RAM or disk for the registered short probe")
        chosen = eligible[0]
        cpu = chosen["cpu"]
        with client.open_sftp() as sftp:
            try:
                sftp.stat(str(REMOTE))
            except FileNotFoundError:
                pass
            else:
                raise ValueError("The private run directory already exists")
            mkdir(sftp, REMOTE / "frozen_solver")
            sftp.put(str(plan), str(REMOTE / plan.name))
            sftp.put(str(HERE / "mask_probe.py"), str(REMOTE / "mask_probe.py"))
            for name in ("pool_search.py", "masked_repair.cpp", "block_split.py", "split_order.cpp"):
                sftp.put(str(FROZEN / name), str(REMOTE / "frozen_solver" / name))
            command = [
                "env", "JAX_PLATFORMS=cpu", "CUDA_VISIBLE_DEVICES=", "OMP_NUM_THREADS=1", "OPENBLAS_NUM_THREADS=1",
                "MKL_NUM_THREADS=1", "taskset", "-c", str(cpu), PYTHON, "-B", str(REMOTE / "mask_probe.py"), "native",
                "--plan", str(REMOTE / plan.name), "--results", str(REMOTE / results.name), "--cpu", str(cpu),
            ]
            write(output / "launch.json", {"remote": str(REMOTE), "cpu": chosen, "command": command,
                                          "excluded_round22_cpus": sorted(ROUND22_RESERVED)})
            log = transport.remote_exec(client, shlex.join(command))
            (output / "native.log").write_text(log, encoding="utf-8")
            sftp.get(str(REMOTE / results.name), str(results))
    audit(plan, results, output)


if __name__ == "__main__":
    main()
