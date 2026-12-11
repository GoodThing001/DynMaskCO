"""Submit, observe and retrieve the directed-road experiments."""
import argparse
import json
from pathlib import Path
import shlex
import sys
import time

HERE=Path(__file__).resolve().parent
V2=HERE.parents[1]
sys.path.insert(0,str(V2/"round163"))
import host
ROOT=host.BASE/"_maskco_v2_20261208/round165_road"


def launch(client,sftp,name):
    resources=json.loads(host.remote_python(client,host.RESOURCE))
    cores=[r["cpu"] for r in resources["cores"] if r["cpu"] in (1,19,25,35,40,45)
           and r["max_sibling_load"]<40][:4]
    if name in ("cap_main01","cap_ablation01"):
        previous="main01" if name=="cap_main01" else "cap_main01"
        if host.status(client,ROOT/previous,previous)["exit"]!="0":
            raise RuntimeError(f"Matched CPUs are reserved until {previous} finishes")
        cores=json.loads((HERE/"resources_main01.json").read_text())["cores"]
    if name=="cap_gate01":
        if host.status(client,ROOT/"main01","main01")["exit"] is None:
            raise RuntimeError("Road main01 is still consuming the four study CPU slots")
    if not cores or resources["available_ram_GiB"]<6+2*len(cores):
        raise RuntimeError("Insufficient free road-study cores or memory")
    target=ROOT/name
    host.mkdir(sftp,ROOT)
    sftp.mkdir(str(target))
    sources={f:HERE/f for f in ("run.py","pricing.py","panel.json","minutes.npz","PROTOCOL.md")}
    if name.startswith("cap_"):
        sources.update({f:HERE/f for f in ("cap_run.py","CAP_PROTOCOL.md")})
    sources.update({f:V2/"round163"/f for f in ("trial.py","construct.py","convergence.py","descent.cpp","exchange.cpp")})
    sources.update({"reuse.cpp":HERE.parent/"kernel/reuse.cpp","neighborhood.cpp":V2/"round159/neighborhood.cpp",
                    "regret.cpp":V2/"round160/regret.cpp","strong.py":HERE.parent/"strong_reference/run.py"})
    for dest,p in sources.items():
        sftp.put(str(p),str(target/dest))
    (HERE/f"resources_{name}.json").write_text(json.dumps(dict(cores=cores,resources=resources),indent=2))
    cmd=["timeout","-k","10","2700","taskset","-c",",".join(map(str,cores)),"env",
         "CUDA_VISIBLE_DEVICES=","JAX_PLATFORMS=cpu",f"PYTHONPATH={host.VENDOR}","OPENBLAS_NUM_THREADS=1",
         "OMP_NUM_THREADS=1","NUMBA_NUM_THREADS=1","MKL_NUM_THREADS=1",host.PYTHON,"-B",
         str(target/("cap_run.py" if name.startswith("cap_") else "run.py")),
         name,*map(str,cores)]
    with sftp.file(str(target/"run.sh"),"wx") as f:
        f.write(shlex.join(cmd)+f" > {target}/driver.log 2>&1\ncode=$?\necho $code > {target}/exit\nexit $code\n")
    host.transport.remote_exec(client,shlex.join(["tmux","new-session","-d","-s","maskco_road_"+name,
                                                  "bash",str(target/"run.sh")]))
    print("Started",name,"on",cores)


def main():
    p=argparse.ArgumentParser(description=__doc__)
    p.add_argument("action",choices=("run","status","watch","collect","sources"))
    p.add_argument("name",choices=("pilot01","pilot02","main01","main02","cap_gate01","cap_main01","cap_ablation01"))
    args=p.parse_args()
    host.HERE=HERE
    host.transport.LOCAL=HERE
    with host.connect() as client,client.open_sftp() as sftp:
        target=ROOT/args.name
        if args.action=="run":
            launch(client,sftp,args.name)
            return
        if args.action=="sources":
            folder=HERE/args.name/"source"
            folder.mkdir(parents=True,exist_ok=True)
            names=["run.py","pricing.py","PROTOCOL.md"]
            if args.name.startswith("cap_"):
                names.extend(["cap_run.py","CAP_PROTOCOL.md"])
            for file in names:
                sftp.get(str(target/file),str(folder/file))
            print(f"Retrieved {len(names)} staged road source files for {args.name}")
            return
        last=None
        while True:
            record=host.status(client,target,args.name)
            if record!=last:
                print(json.dumps(record),flush=True)
                last=record
            if record["exit"] is not None or args.action!="watch":
                break
            time.sleep(20)
        if args.action in ("watch","collect") and record["exit"] is not None:
            host.collect(sftp,target,args.name,record)
            for f in sftp.listdir(str(target/args.name)):
                if f.endswith(".qualification.json"):
                    sftp.get(str(target/args.name/f),str(HERE/args.name/f))


if __name__=="__main__":
    main()
