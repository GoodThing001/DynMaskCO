"""Run the two frozen CPU comparators on the registered seed after both model gates."""
import gzip
import json
import os
from pathlib import Path
import shutil
from statistics import mean
import subprocess
import sys

from train import HERE, PROJECT, read


def run():
    if not all(read(HERE/s/"summary.json")["pass_gate"] for s in ("A","B")):
        raise ValueError("Both complete MASKCO gates are required")
    program=PROJECT/"_throughput_tw_B_20261117"
    old=read(program/"plan.json")
    dev=read(HERE/"development.json")
    if dev["derived_instances"]!=old["derived_instances"]:
        raise ValueError("Frozen control panel differs")
    workspace=HERE/"strong_runtime"
    workspace.mkdir()
    for path in program.iterdir():
        if path.is_file() and path.suffix in (".py",".so"):
            shutil.copy2(path,workspace/path.name)
    for item in dev["derived_instances"].values():
        shutil.copy2(HERE/item["file"],workspace/item["file"])
    scope=read(program/"scope.json")
    scope["scope_id"]="MASKCO_BALANCE_DEVELOPMENT_STRONG"
    def write(path,data):
        with path.open("x",encoding="utf8") as f:json.dump(data,f,indent=2,allow_nan=False)
    write(workspace/"scope.json",scope)
    seed=read(HERE/"budget.json")["strong_comparison"]["search_seed"]
    cells=[]
    for cell in old["cells"]:
        if cell["block_seed"]!=22700 or cell["arm"] not in ("REFERENCE","ALNS"):
            continue
        key=f'MR_{cell["geometry"]}_{seed}'
        cells.append(dict(cell,id=key+"_"+cell["arm"],block_id=key,block_seed=seed,search_seed=seed))
    if len(cells)!=22 or len({(c["case"],c["arm"]) for c in cells})!=22:
        raise ValueError("Incomplete classical matrix")
    cpu,=os.sched_getaffinity(0)
    plan=dict(old,cells=cells,scope_file=str(workspace/"scope.json"),worker_entry=str(workspace/"online_worker.py"),
              paths=dict(root=str(workspace),workspace=str(workspace)),runtime=dict(cpu=cpu,gpu=None,threads=1),
              worker_s=1575,post_s=75,cell_protection_s=66,stage_s=1600,shell_s=1590)
    write(workspace/"plan.json",plan)
    outputs=workspace/"outputs"
    outputs.mkdir()
    env=dict(os.environ,JAX_PLATFORMS="cpu",CUDA_VISIBLE_DEVICES="")
    subprocess.run([sys.executable,"-B",str(workspace/"online_worker.py"),str(workspace),str(outputs)],
                   env=env,check=True)
    receipt=read(outputs/"completion.json")
    if receipt["status"]!="COMPLETE" or receipt["ledger"]["complete"]!=22 or receipt["accounting"]["status"]!="PASS":
        raise ValueError("Classical control receipts incomplete")
    out=HERE/"strong"
    out.mkdir()
    data=[]
    for cell in cells:
        folder=outputs/"cells"/cell["id"]
        with gzip.open(folder/"terminal.json.gz","rt",encoding="utf8") as f:res=json.load(f)
        audit=read(outputs/"audit"/(cell["id"]+"_receipt.json"))
        matched=read(HERE/"A/cells"/f'{cell["case"]}_{seed}_BALANCED.json')
        if (audit["status"]!="COMPLETE" or res["anytime"]["60"]["status"]!="VALID" or
            res["history"][0]["routes"]!=matched["initial_routes"]):
            raise ValueError("Unpaired classical endpoint")
        data.append(dict(case=cell["case"],arm=cell["arm"],seed=seed,U=res["final"]["net_benefit_U"],
                         balanced_U=matched["U"],delta=matched["U"]-res["final"]["net_benefit_U"]))
    pairs={}
    for arm in ("ALNS","REFERENCE"):
        selected=[r for r in data if r["arm"]==arm]
        pairs[arm]=dict(mean_U=mean(r["delta"] for r in selected),positive=sum(r["delta"]>1e-7 for r in selected))
    write(out/"summary.json",dict(status="COMPLETE",rows=data,pairs=pairs,accounting=receipt["ledger"],
                wall_s=receipt["elapsed_s"],cpu_s=receipt["total_process_tree_cpu_s"],
                pass_gate=all(p["mean_U"]>0 and p["positive"]>=7 for p in pairs.values())))


if __name__=="__main__":
    run()

