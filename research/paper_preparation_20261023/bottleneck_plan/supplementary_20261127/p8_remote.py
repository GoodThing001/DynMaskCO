"""Start and collect the finite P8 fixed-state batch on the project server."""
import json
from pathlib import Path
import shlex
import sys

from probe_remote import HERE, PROBE, connect, remote_exec, remote_python
from host_access import PROJECT, PYTHON

TARGET = PROJECT + "/_maskco_supplementary_20261127"
TMUX = "maskco_p8_state_20261127"
SOURCES = ("VRPPDL", "XTW", "RWVRP")
ENV = "JAX_PLATFORMS=cpu CUDA_VISIBLE_DEVICES= OMP_NUM_THREADS=1 OPENBLAS_NUM_THREADS=1 MKL_NUM_THREADS=1"


def start(client, sftp):
    info = json.loads(remote_python(client, PROBE))
    if (len(info["eligible_cores"]) < len(SOURCES) or info["ram_gib"] < 8
            or info["disk_gib"] < .1 or not all(info["checkpoints"].values())
            or not info["prospective"] or "external_common.py" not in info["retail_files"]):
        raise RuntimeError(info)
    cores = dict(zip(SOURCES, info["eligible_cores"]))
    (HERE / "remote_resources.json").write_text(json.dumps(info, indent=2), encoding="utf8")
    (HERE / "assigned_cores.json").write_text(json.dumps(cores, indent=2), encoding="utf8")
    sftp.mkdir(TARGET)
    for name in ("p8_state.py", "p8_fixed_state.json"):
        sftp.put(str(HERE / name), f"{TARGET}/{name}")
    job = ["#!/bin/bash", "cd " + shlex.quote(TARGET) + " || exit 1"]
    for source, core in cores.items():
        job.append(f"(timeout 1800s taskset -c {core} env {ENV} {PYTHON} -B p8_state.py {source} "
                   f"> {source}.log 2>&1; echo $? > {source}.exit) &")
    job.append("wait")
    with sftp.open(TARGET + "/job.sh", "w") as stream:
        stream.write("\n".join(job) + "\n")
    command = f"tmux new-session -d -s {TMUX} {shlex.quote('bash ' + TARGET + '/job.sh')}"
    remote_exec(client, command)
    print(json.dumps(dict(session=TMUX, directory=TARGET, cores=cores)))


def status(sftp, recover=False):
    names = set(sftp.listdir(TARGET))
    result = {}
    for source in SOURCES:
        name = f"{source}.exit"
        with sftp.open(f"{TARGET}/{source}.log") as stream:
            stream.seek(max(0, stream.stat().st_size-2400))
            log = stream.read().decode("utf8", errors="replace")
        code = None
        if name in names:
            with sftp.open(f"{TARGET}/{name}") as stream:
                code = int(stream.read())
        result[source] = dict(exit=code, log=log)
        if recover and code is not None:
            for name in (f"{source}.log", f"{source}.exit", f"p8_{source}.jsonl"):
                if name in names:
                    sftp.get(f"{TARGET}/{name}", str(HERE / name))
    print(json.dumps(result, indent=2))


def main(action):
    with connect() as client, client.open_sftp() as sftp:
        if action == "start":
            start(client, sftp)
        else:
            status(sftp, recover=action=="recover")


if __name__ == "__main__":
    main(sys.argv[1])
