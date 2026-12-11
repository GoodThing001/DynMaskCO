"""Pair the confirmed four-neighbour method and both controls against the saved external blocks."""
from concurrent.futures import ThreadPoolExecutor
from pathlib import Path
import gzip
import json
import os
import random
import subprocess
import sys
from time import perf_counter
from unittest.mock import patch

HERE=Path(__file__).resolve().parent
BASE=Path("/home/hzeng/project/MASKCO-Main/_maskco_v2_20261208/round142_round157/bundle")
V2=BASE/"research/maskco_v2_20261203"
sys.path[:0]=[str(V2/"round155"),str(V2/"round142"),str(BASE/"C-VRP_Cold-chainVehicleRoutingProblem/scripts/static_profit")]
import run_fast
from native_size import ProjectionTask, SizedProvider, prepare, stage
import handoff
import v1_native
import v2_arms
import compact_graph
from run_fast import core,trial

OUT=HERE/"models"
ASSETS=HERE/"model_native"

def worker(cpu):
    rows=json.loads((HERE/"panel.json").read_text())
    for i,(row,seed) in enumerate((r,s) for s in (73101,73102) for r in rows):
        key=f"{row['case']}_{seed}"
        ref=HERE/"development"/(key+"_PyVRP-HGS.json.gz")
        with gzip.open(ref,"rt") as f:
            prior=json.load(f)
        if prior["cpu"] != [cpu]:
            continue
        task=ProjectionTask(row)
        initial,u0=trial.common(row,task)
        prep=perf_counter()
        fixed=prepare(task,ASSETS/f"n{row['N']}",False)
        split=v2_arms.prepare(task,initial)
        order=random.Random(73900+i).sample(("v1","economic","economic_first"),3)
        b=dict(cpu=cpu,key=key,seed=seed,seconds=60,N=row["N"],case=row["case"])
        original=handoff.GraphProcess.propose
        def bounded(graph,parent,started,deadline):
            tick=perf_counter()
            candidate,status=original(graph,parent,started,min(deadline,tick+.15))
            if candidate is not None:
                candidate["roundtrip_s"]=perf_counter()-tick
            return candidate,status
        with (patch.object(handoff,"graph_worker",compact_graph.graph_worker),
              patch.object(handoff.GraphProcess,"propose",bounded),
              patch.object(v1_native,"RepairProvider",SizedProvider),
              handoff.GraphProcess(row) as graph):
            setup=perf_counter()-prep
            for arm in order:
                dest=OUT/f"{key}_{arm}.json.gz"
                if dest.exists():
                    continue
                task.route.cache_clear()
                tick=perf_counter()
                if arm=="v1":
                    r=v1_native.run(task,initial,seed,60,fixed)
                else:
                    r=handoff.run(task,initial,seed,60,arm,split,fixed,graph if arm=="economic_first" else None)
                r.update(managed_wall_s=perf_counter()-tick,cpu_affinity=sorted(os.sched_getaffinity(0)),budget_s=60)
                fresh=ProjectionTask(row)
                audit=core.audit_arm(fresh,b,"v1",r,initial,u0)
                if arm!="v1":
                    audit["module"]=trial.audit_phase(fresh,r,formal=True)
                with gzip.open(str(dest)+".tmp","wt",compresslevel=2) as f:
                    json.dump(dict(**b,method=arm,arm_order=order,source=row["source"],mother=row["mother"],
                                   setup_s=setup,result=r,audit=audit),f,allow_nan=False,separators=(",",":"))
                Path(str(dest)+".tmp").rename(dest)
                print(key,arm,r["U"],flush=True)

def main():
    if sys.argv[1]=="worker":
        cpu=int(sys.argv[2])
        os.sched_setaffinity(0,{cpu})
        worker(cpu)
        return
    cpus=list(map(int,sys.argv[2:]))
    if not (HERE/"development/complete.json").exists():
        raise RuntimeError("External cells are incomplete")
    OUT.mkdir(exist_ok=True)
    if not ASSETS.exists():
        stage(ASSETS,(100,500,1000))
    def lane(cpu):
        with (OUT/f"lane{cpu}.log").open("a") as log:
            return subprocess.run(["taskset","-c",str(cpu),sys.executable,"-B",str(Path(__file__).resolve()),
                                   "worker",str(cpu)],stdout=log,stderr=subprocess.STDOUT).returncode
    # Each lane inherits exactly the CPU of its external comparators.
    with ThreadPoolExecutor(min(len(cpus),12)) as pool:
        exits=list(pool.map(lane,cpus))
    if any(exits) or len(list(OUT.glob("*.json.gz")))!=144:
        raise RuntimeError(f"Incomplete model comparison: lane exits {exits}")
    (OUT/"complete.json").write_text(json.dumps(dict(endpoints=144,cpus=cpus)))

if __name__=="__main__":
    main()
