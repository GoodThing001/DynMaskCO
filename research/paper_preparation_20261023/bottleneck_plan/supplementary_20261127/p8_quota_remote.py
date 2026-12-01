"""Run the matched repair quota on disjoint spare physical cores."""
import json
import shlex
import sys

from p8_remote import ENV, HERE
from p8_wall_remote import FOLDER
from probe_remote import PROBE, connect, remote_exec, remote_python
from host_access import PYTHON

SESSION = "maskco_p8_quota_20261127"


def start(client,sftp):
    blocks = json.loads((HERE/"wall01/wall_panel.json").read_text())
    excluded = {b["core"] for b in blocks}
    resources = json.loads(remote_python(client,PROBE))
    cores = [core for core in resources["eligible_cores"] if core not in excluded][:len(blocks)]
    if len(cores) != len(blocks) or resources["ram_gib"] < 24:
        raise RuntimeError("Quota panel requires nine additional idle physical cores and 24 GiB RAM")
    sftp.put(str(HERE/"p8_quota.py"),FOLDER+"/p8_quota.py")
    job = ["#!/bin/bash",f"cd {FOLDER} || exit 1"]
    for index,core in enumerate(cores):
        job.append(f"(timeout 900s taskset -c {core} env {ENV} {PYTHON} -B p8_quota.py {index} "
                   f"> quota_{index}.log 2>&1; echo $? > quota_{index}.exit) &")
    job.append("wait")
    with sftp.open(FOLDER+"/quota.sh","xw") as stream:
        stream.write("\n".join(job)+"\n")
    remote_exec(client,f"tmux new-session -d -s {SESSION} {shlex.quote('bash '+FOLDER+'/quota.sh')}")
    print(json.dumps(dict(session=SESSION,cores=cores,planned=45)))


if __name__ == "__main__":
    with connect() as client, client.open_sftp() as sftp:
        start(client,sftp)
