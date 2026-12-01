"""Start and recover the P7 ALNS tuning panel."""
import json
import shlex
import sys

from p8_remote import TARGET, ENV, HERE
from probe_remote import PROBE, connect, remote_exec, remote_python

FOLDER = TARGET + "/p7_dev01"
SESSION = "maskco_p7_alns_dev_20261127"
PYTHON = ("/home/hzeng/project/MASKCO-Main/C-VRP_Cold-chainVehicleRoutingProblem/"
          "research/comparison_v2_20261021/run02/envs/AttentionModel/bin/python")


def start(client,sftp,route=False):
    resources=json.loads(remote_python(client,PROBE))
    cores=[c for c in resources["eligible_cores"] if c>=19][:6]
    if len(cores)!=6 or resources["ram_gib"]<10:
        raise RuntimeError("Six idle physical cores and 10 GiB RAM required")
    folder=FOLDER if not route else TARGET+"/p7_route_dev02"
    session=SESSION if not route else "maskco_p7_route_dev_20261127"
    worker="p7_route_dev.py" if route else "p7_tuning.py"
    sftp.mkdir(folder)
    sftp.put(str(HERE/worker),folder+"/"+worker)
    if route:
        sftp.put(str(HERE/"p7_dev01/tuned.json"),folder+"/tuned.json")
    job=["#!/bin/bash",f"cd {folder} || exit 1"]
    for i,core in enumerate(cores):
        job.append(f"(timeout 420s taskset -c {core} env {ENV} {PYTHON} -B {worker} {i} "
                   f"> {i}.log 2>&1; echo $? > {i}.exit) &")
    job.append("wait")
    with sftp.open(folder+"/job.sh","w") as stream:
        stream.write("\n".join(job)+"\n")
    remote_exec(client,f"tmux new-session -d -s {session} {shlex.quote('bash '+folder+'/job.sh')}")
    print(json.dumps(dict(session=session,cores=cores,planned=24 if route else 48)))


def recover(sftp,route=False):
    name="p7_route_dev02" if route else "p7_dev01"
    target=TARGET+"/"+name
    folder=HERE/name
    folder.mkdir(exist_ok=True)
    names=sftp.listdir(target)
    for name in names:
        if name.endswith((".exit",".log",".json")):
            sftp.get(target+"/"+name,str(folder/name))
    print(json.dumps(dict(exit_codes={p.stem:int(p.read_text()) for p in folder.glob("*.exit")},
                          completed=sum(len(json.loads(p.read_text())) for p in folder.glob("*dev_*.json")))))


if __name__=="__main__":
    with connect() as client, client.open_sftp() as sftp:
        if sys.argv[1] in ("start","start-route"):
            start(client,sftp,route=sys.argv[1]=="start-route")
        else:
            recover(sftp,route=sys.argv[1]=="recover-route")
