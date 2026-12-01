"""Run the three-case P6 sensitivity pilot with both frozen methods."""
import json
import shlex
import sys

from p8_remote import TARGET, ENV, HERE
from probe_remote import PROBE,connect,remote_exec,remote_python
from host_access import PYTHON

FOLDER=TARGET+"/p6_pilot01"
SESSION="maskco_p6_pilot_20261127"


def start(client,sftp):
    panel=json.loads((HERE/"wall01/wall_panel.json").read_text())
    cases=[panel[i] for i in (1,4,7)]
    resources=json.loads(remote_python(client,PROBE))
    cores=[c for c in resources["eligible_cores"] if c>=25][:3]
    if len(cores)!=3 or resources["ram_gib"]<10:
        raise RuntimeError("Three idle cores and 10 GiB RAM required")
    local=HERE/"p6_pilot01"
    local.mkdir()
    for case,core in zip(cases,cores):
        case["core"]=core
    (local/"p6_pilot.json").write_text(json.dumps(cases,indent=2),encoding="utf8")
    sftp.mkdir(FOLDER)
    for name,path in (("p6_pilot.py",HERE/"p6_pilot.py"),("p6_pilot.json",local/"p6_pilot.json"),
                      ("p6_admission.py",HERE/"p6_admission.py")):
        sftp.put(str(path),FOLDER+"/"+name)
    job=["#!/bin/bash",f"cd {FOLDER} || exit 1"]
    for i,core in enumerate(cores):
        job.append(f"(timeout 900s taskset -c {core} env {ENV} {PYTHON} -B p6_pilot.py {i} "
                   f"> {i}.log 2>&1; echo $? > {i}.exit) &")
    job.append("wait")
    with sftp.open(FOLDER+"/job.sh","w") as stream:
        stream.write("\n".join(job)+"\n")
    remote_exec(client,f"tmux new-session -d -s {SESSION} {shlex.quote('bash '+FOLDER+'/job.sh')}")
    print(json.dumps(dict(session=SESSION,cores=cores,planned=18)))


def recover(sftp):
    folder=HERE/"p6_pilot01"
    for name in sftp.listdir(FOLDER):
        if name.endswith((".exit",".log",".json")) and name!="p6_pilot.json":
            sftp.get(FOLDER+"/"+name,str(folder/name))
    print(json.dumps(dict(exit_codes={p.stem:int(p.read_text()) for p in folder.glob("*.exit")},
                          completed=len(list(folder.glob("*_ORDER_SPLIT*.json"))))))


if __name__=="__main__":
    with connect() as client, client.open_sftp() as sftp:
        if sys.argv[1]=="start":
            start(client,sftp)
        else:
            recover(sftp)
