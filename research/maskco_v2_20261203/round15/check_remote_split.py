"""Run only the native Split qualification in the existing private study."""

import json
from pathlib import Path
import shlex
import sys

HERE = Path(__file__).resolve().parent
sys.path.insert(0, str(HERE.parent / "round13"))
from remote_readiness import connect, remote_python
from host_access import transport, PYTHON
from deploy_smoke import REMOTE, RESOURCE

transport.LOCAL = HERE


def main():
    output = HERE / "native_split_check01"
    output.mkdir(exist_ok=False)
    with connect() as client:
        resource = json.loads(remote_python(client, RESOURCE))
        eligible = [row for row in resource["cores"] if row["max_sibling_load"] < 40]
        if not eligible:
            raise RuntimeError("No currently eligible physical core")
        cpu = eligible[0]["cpu"]
        (output / "resources.json").write_text(json.dumps(resource, indent=2) + "\n", encoding="utf-8")
        with client.open_sftp() as sftp:
            sftp.get(str(REMOTE / "bundle/v1_v2_matched.py"), str(HERE / "linux_poll02/worker_used.py"))
            for name in ("v1_v2_matched.py", "qualify_split.py"):
                sftp.put(str(HERE / name), str(REMOTE / "bundle" / name))
        destination = REMOTE / "runs/native_split_check01"
        command = ["env", "JAX_PLATFORMS=cpu", "CUDA_VISIBLE_DEVICES=", "OMP_NUM_THREADS=1", "OPENBLAS_NUM_THREADS=1",
                   "MKL_NUM_THREADS=1", "taskset", "-c", str(cpu), PYTHON, "-B", str(REMOTE / "bundle/qualify_split.py"),
                   "--cpu", str(cpu), "--output", str(destination)]
        result = transport.remote_exec(client, shlex.join(command))
        with client.open_sftp() as sftp:
            sftp.get(str(destination / "qualification.json"), str(output / "qualification.json"))
        print(result)


if __name__ == "__main__":
    main()
