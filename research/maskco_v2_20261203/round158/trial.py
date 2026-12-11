"""Matched 1000-customer deadline diagnostic and five-arm online comparison."""
from concurrent.futures import ThreadPoolExecutor
from contextlib import contextmanager
from copy import copy
import ctypes
import gzip
import json
import os
from pathlib import Path
from random import Random
import subprocess
import sys
from time import perf_counter
from types import SimpleNamespace
from unittest.mock import patch

HERE=Path(__file__).resolve().parent
PRIOR=HERE.parent/"external_scale01"
V2=HERE.parent/"round142_round157/bundle/research/maskco_v2_20261203"
EXT=V2.parents[1]/"C-VRP_Cold-chainVehicleRoutingProblem/scripts/static_profit"
sys.path[:0]=[str(V2/"round155"),str(V2/"round142"),str(EXT)]
import run_fast
from run_fast import core,trial
from native_size import ProjectionTask,SizedProvider,prepare
import handoff
import compact_graph
import v1_native
import v2_arms
import numpy as np
from heat import Carry,Local,warm
from trace import Tap,stage

NATIVE=PRIOR/"model_native/n1000"
POLICIES=dict(reuse=Carry,local=Local)
ARMS=("v1","current","alns","reuse","local")
SEEDS=(73101,73102)

class Task(ProjectionTask):
    def identity(self):
        return {k:self.row[k] for k in ("case","mother","source","N")}

def save(path,data):
    with gzip.open(str(path)+".tmp","wt",compresslevel=2) as f:
        json.dump(data,f,allow_nan=False,separators=(",",":"))
    Path(str(path)+".tmp").rename(path)

def panel():
    return [r for r in json.loads((PRIOR/"panel.json").read_text()) if r["N"]==1000]

@contextmanager
def graph_for(row):
    original=handoff.GraphProcess.propose
    def bounded(graph,parent,start,deadline):
        tick=perf_counter()
        cand,status=original(graph,parent,start,min(deadline,tick+.15))
        if cand is not None:
            cand["roundtrip_s"]=perf_counter()-tick
        return cand,status
    with (patch.object(handoff,"graph_worker",compact_graph.graph_worker),
          patch.object(handoff.GraphProcess,"propose",bounded),handoff.GraphProcess(row) as graph):
        yield graph

def gate(row,task,fixed,index):
    pool=fixed.pool
    fn=fixed.library.repair_fixed
    fn.argtypes=[pool.F64,pool.F64,pool.F64,pool.F64,pool.I32,ctypes.c_int,pool.I32,pool.I32]
    fn.restype=None
    args=pool.inputs(task)
    initial=task.initial()
    packed=pool.pack(initial)
    rng=np.random.default_rng(73201+index)
    policies={name:p("ORDER_SPLIT",fixed.model,False) for name,p in POLICIES.items()}
    records=[]
    with fixed.access.restricted_scope(fixed.scope):
        for step in range(9):
            group=rng.choice(np.arange(1,1001),40,replace=False).astype(np.int32)
            mask=group[:12].copy()
            for name in (("reuse","local") if (step+index)%2==0 else ("local","reuse")):
                task.route.cache_clear()
                answer=packed.copy()
                tick=perf_counter()
                provider=policies[name]
                h=np.ascontiguousarray(provider.heatmap(task,initial,group,"maskco_base",step),dtype=np.float64)
                ready=perf_counter()
                fn(*args,h,mask,len(mask),packed,answer)
                repaired=perf_counter()
                fleet=pool.unpack(answer)
                u=task.evaluate(fleet,audit=True)["net_benefit_U"]
                elapsed=perf_counter()-tick
                records.append(dict(arm=name,step=step,mask=group.tolist(),repair_mask=mask.tolist(),**provider.last,
                                    heat_s=ready-tick,repair_s=repaired-ready,elapsed_s=elapsed,timely=elapsed<=1.6,
                                    U=u,routes=fleet,changed=fleet!=initial))
    return records

def compare(row,task,fixed,seed,cpu,order):
    initial=task.initial()
    split=v2_arms.prepare(task,initial)
    key=f"{row['case']}_{seed}"
    b=dict(cpu=cpu,key=key,seed=seed,seconds=60,case=row["case"],N=1000)
    for arm in order:
        path=HERE/"paired"/f"{key}_{arm}.json.gz"
        if path.exists():
            continue
        tap=None
        task.route.cache_clear()
        if arm=="v1":
            with patch.object(v1_native,"RepairProvider",SizedProvider):
                tick=perf_counter()
                r=v1_native.run(task,initial,seed,60,fixed)
        elif arm=="alns":
            tick=perf_counter()
            r=v2_arms.run(task,initial,seed,60,"alns60",split,started=tick)
        else:
            variant=copy(fixed)
            if arm in POLICIES:
                tap=Tap(fixed)
                variant.library=tap
                ns=dict(vars(fixed.pool),_tap=tap,__file__=str(HERE/"observed_pool.py"))
                variant.pool=SimpleNamespace(**ns)
            with graph_for(row) as graph, patch.object(v1_native,"RepairProvider",POLICIES.get(arm,SizedProvider)):
                tick=perf_counter()
                r=handoff.run(task,initial,seed,60,"economic_first",split,variant,graph)
                wall=perf_counter()-tick
        r.update(managed_wall_s=perf_counter()-tick if arm in ("alns","v1") else wall,
                 cpu_affinity=sorted(os.sched_getaffinity(0)),budget_s=60)
        fresh=Task(row)
        audit=core.audit_arm(fresh,b,"alns60" if arm=="alns" else "v1",r,initial,row["initial_U"])
        if arm not in ("v1","alns"):
            audit["module"]=trial.audit_phase(fresh,r,formal=arm!="reuse")
        if tap is not None:
            if len(tap.rounds)!=r["epochs"] or not 45<=r["midpoint"]["opened_s"]<60:
                raise ValueError("Missing round or scheduled handoff")
            if r["midpoint"]["epoch"]>=r["epochs"]:
                raise ValueError("No native continuation after handoff")
        save(path,dict(**b,arm=arm,source=row["source"],mother=row["mother"],arm_order=order,result=r,
                       rounds=tap.rounds if tap else [],audit=audit))
        print(key,arm,r["U"],flush=True)

def lane(mode,index,cpu):
    os.sched_setaffinity(0,{cpu})
    rows=panel()
    row=rows[index%len(rows)]
    task=Task(row)
    trial.common(row,task)
    fixed=prepare(task,NATIVE,False)
    warm(fixed)
    if mode=="gate":
        records=gate(row,task,fixed,index)
        save(HERE/"gate"/(row["case"]+".json.gz"),dict(case=row["case"],source=row["source"],cpu=cpu,records=records))
        return
    order=list(ARMS)
    Random(73203).shuffle(order)
    offset=index%len(order)
    compare(row,task,fixed,SEEDS[index//len(rows)],cpu,order[offset:]+order[:offset])

def main():
    if sys.argv[1]=="lane":
        lane(sys.argv[2],int(sys.argv[3]),int(sys.argv[4]))
        return
    cpus=list(map(int,sys.argv[2:]))
    stage(NATIVE)
    for mode,count in (("gate",8),("paired",16)):
        folder=HERE/mode
        folder.mkdir(exist_ok=True)
        def work(slot):
            cpu=cpus[slot]
            for i in range(slot,count,len(cpus)):
                if mode=="gate" and (folder/(panel()[i]["case"]+".json.gz")).exists():
                    continue
                cmd=["taskset","-c",str(cpu),sys.executable,"-B",str(Path(__file__).resolve()),
                     "lane",mode,str(i),str(cpu)]
                with (folder/f"lane{i}_{os.environ['ROUND158_ATTEMPT']}.log").open("x") as log:
                    code=subprocess.run(cmd,stdout=log,stderr=subprocess.STDOUT).returncode
                if code:
                    return code
            return 0
        lanes=min(count,len(cpus))
        with ThreadPoolExecutor(lanes) as pool:
            exits=list(pool.map(work,range(lanes)))
        if any(exits) or len(list(folder.glob("*.json.gz")))!=(8 if mode=="gate" else 80):
            raise RuntimeError(f"Incomplete {mode}: {exits}")
        print(mode,"complete",flush=True)

if __name__=="__main__":
    main()
