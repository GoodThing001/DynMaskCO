"""Collect the short trace in a fresh private Linux directory and audit locally."""

import argparse
import json
from pathlib import Path, PurePosixPath
import shlex
import sys

from collect_data import audit, prepare, write

HERE = Path(__file__).resolve().parent
sys.path[:0] = [str(HERE.parent / folder) for folder in ("round13", "round15")]
from remote_readiness import connect, remote_python
from deploy_smoke import RESOURCE, mkdir
from host_access import PYTHON, transport

REMOTE = PurePosixPath("/home/hzeng/project/MASKCO-Main/_maskco_v2_20261205/insert_trace01")
FROZEN = HERE.parent / "round15/bundle02/frozen_solver"
transport.LOCAL = HERE


def main(output):
    if not (output / "manifest.json").is_file():
        output.mkdir(parents=True, exist_ok=False)
        prepare(output)
    with connect() as client:
        sample = json.loads(remote_python(client, RESOURCE))
        write(output / "resources.json", sample)
        eligible = [r for r in sample["cores"] if r["max_sibling_load"] < 40]
        if not eligible or sample["available_ram_GiB"] < 4 or sample["free_disk_GiB"] < 2:
            raise RuntimeError("No lightly loaded CPU, sufficient RAM and disk for the native short trace")
        core = eligible[0]
        cpu = core["cpu"]
        with client.open_sftp() as sftp:
            try:
                sftp.stat(str(REMOTE))
            except FileNotFoundError:
                pass
            else:
                raise ValueError("Native collection directory already exists")
            mkdir(sftp, REMOTE)
            for directory, names in (
                (output, ("manifest.json", "inputs.json")),
                (HERE, ("collect_native.py", "collect_native_hook.inc", "collect_native_export.inc")),
                (FROZEN, ("masked_repair.cpp", "pool_search.py")),
            ):
                for name in names:
                    sftp.put(str(directory / name), str(REMOTE / name))
            args = ["env", "JAX_PLATFORMS=cpu", "CUDA_VISIBLE_DEVICES=", "OMP_NUM_THREADS=1",
                    "OPENBLAS_NUM_THREADS=1", "MKL_NUM_THREADS=1", "taskset", "-c", str(cpu), PYTHON,
                    "-B", str(REMOTE / "collect_native.py"), "--cpu", str(cpu)]
            write(output / "launch.json", {"cpu": core, "remote": str(REMOTE), "command": args})
            (output / "native.log").write_text(transport.remote_exec(client, shlex.join(args)), encoding="utf-8")
            sftp.get(str(REMOTE / "native.json"), str(output / "native.json"))
    audit(output)


if __name__ == "__main__":
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument("--output", type=Path, required=True)
    main(parser.parse_args().output.resolve())
