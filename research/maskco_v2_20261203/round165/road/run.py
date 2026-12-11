"""Run the registered V2 and cached ALNS under directed road travel times."""
from concurrent.futures import ThreadPoolExecutor
import ctypes
import json
import math
import os
from pathlib import Path
from random import Random
import subprocess
import sys
from time import perf_counter
from unittest.mock import patch
import numpy as np

HERE = Path(__file__).resolve().parent
from pricing import RoadTask, nearest, route_score


def blocks(mode):
    rows = json.loads((HERE/"panel.json").read_text())
    if mode=="pilot01":
        return [(next(r for r in rows if r["mother"]=="pb-0068" and r["N"]==n),74121) for n in (100,500,1000)]
    return [(r,s) for s in (74131,74132) for r in rows]


def road_economy(source):
    import trial
    return trial.replace(source,[
        ("distance += link;","distance += dist[(customers+1)*(customers+1)+(customers+1)*prev+i];"),
        ("distance += arc(prev, 0);","distance += dist[(customers+1)*(customers+1)+(customers+1)*prev];")])


ROAD_SCORE = """EXPORTED double road_route(const double* nodes,const double* dist,const double* p,
    const int* ids,int count) { Economy e{nodes,dist,p}; return e.value(Route(ids,ids+count)); }"""


def compile_kernels(additional_source=""):
    import trial
    import v1_native
    for n in (100,500,1000):
        base = trial.replace((v1_native.ASSETS/"masked_repair.cpp").read_text(),[
            ("constexpr int customers = 100;",f"constexpr int customers = {n};"),("101","(customers + 1)")])
        sources = [road_economy(base)]+[(HERE/f).read_text() for f in ("neighborhood.cpp","regret.cpp","descent.cpp","exchange.cpp","reuse.cpp")]
        sources.extend([additional_source,ROAD_SCORE])
        subprocess.run(["g++","-x","c++","-O3","-std=c++17","-fPIC","-shared","-","-o",str(HERE/f"strict{n}.so")],
                       input="\n".join(sources),text=True,check=True)


def load_library(n):
    import trial
    lib = trial.search_kernel(n)
    lib.road_route.argtypes = [trial.F64,trial.F64,trial.F64,trial.I32,ctypes.c_int]
    lib.road_route.restype = ctypes.c_double
    lib.granular_reuse.argtypes,lib.granular_reuse.restype = lib.granular_step.argtypes,None
    return lib


class Operators:
    def __init__(self,task):
        self.task=task

    def granular_step(self,nodes,distance,*rest):
        return self.task.library.granular_reuse(nodes,self.task.native_inputs,*rest)

    def repair_exact_cached(self,nodes,distance,*rest):
        return self.task.library.repair_exact_cached(nodes,self.task.native_inputs,*rest)


def qualify(row,minutes,lib):
    task=RoadTask(row,minutes,lib,perf_counter(),0)
    rng=np.random.default_rng(74120)
    n=row["N"]
    samples=[(i,) for i in range(1,n+1)]
    samples.extend(tuple(map(int,rng.choice(np.arange(1,n+1),length,replace=False)))
                   for length in (2,5,15,50) for _ in range(15))
    valid=invalid=0
    error=0.
    for seq in samples:
        observed=task.route(seq)
        calculated=route_score(row,task.model,minutes,task.geometry,seq)
        if observed.feasible!=(calculated is not None):
            raise ValueError("Native directed feasibility differs from backward route")
        if observed.feasible:
            error=max(error,abs(calculated[0]-observed.net_benefit))
            valid+=1
        else:
            invalid+=1
    if error>1e-6:
        raise ValueError("Maximum native road score difference exceeds tolerance")
    return dict(case=row["case"],routes=len(samples),valid=valid,invalid=invalid,max_error_U=error)


def solve(row,minutes,lib,seed,arm,cap):
    import trial
    import v2_arms
    import strong
    from native_size import specialize
    original=trial.improve
    if arm=="V2" and row["N"]!=100:
        improve=specialize(original,[("ids = [anchor, *map(int, peers[anchor, :int(rng.integers(3, 10))])]",
            "ids = [anchor, *map(int, near[anchor][(near[anchor] != anchor) & (near[anchor] != 0)][:17])]")],
            original.__globals__.copy())
    else:
        improve=original
    start=perf_counter()
    task=RoadTask(row,minutes,lib,start,cap)
    operators=Operators(task)
    if arm=="V2":
        first,meta=trial.economic(task,task.distance)
    else:
        first,meta=nearest(task),{}
    task.initial_fleet=first
    score=task.evaluate(first,audit=True)
    first_s=perf_counter()-start
    search={}
    if first_s<cap and arm=="V2":
        history=[dict(routes=first,U=score["net_benefit_U"],elapsed_s=first_s,origin="construct")]
        dual = row["N"]==100
        search=improve(task,task.distance,operators,history,seed,start,cap/2 if dual else cap)
        if dual and perf_counter()-start < cap:
            fleet=nearest(task)
            score2=task.evaluate(fleet,audit=True)
            second=[dict(routes=fleet,U=score2["net_benefit_U"],elapsed_s=perf_counter()-start,origin="nearest")]
            costs=improve(task,task.distance,operators,second,seed+1000000,start,cap)
            search={k:search[k]+v for k,v in costs.items()}
    elif first_s<cap:
        exact=strong.ExactRepair(operators)
        api=v2_arms.core.staged.jit_alns.profit_search
        with patch.object(api,"repair",exact):
            result=v2_arms.run(task,first,seed,cap,"alns60",None,started=start)
        search=dict(cached_calls=exact.calls,cached_prices=exact.prices,iterations=result["telemetry"]["alns_iterations"])
    return dict(**task.identity(),seed=seed,arm=arm,core=list(os.sched_getaffinity(0)),source_vehicle_limit=row["K"],
                cap_s=cap,wall_s=perf_counter()-start,construct_s=first_s,construct_vehicles=len(first),
                construct_U=score["net_benefit_U"],construct=meta,search=search,
                history=task.accepted,least_vehicles_state=task.least)


def lane(mode,index):
    import trial
    import v2_arms
    row,seed=blocks(mode)[index]
    lib=load_library(row["N"])
    trial.sized_evaluator(row["N"])
    v2_arms.load_pinned_alns()
    with np.load(HERE/"minutes.npz") as data:
        minutes=data[row["case"]]
    if seed in (74121,74131):
        gate=qualify(row,minutes,lib)
        (HERE/mode/f"{row['case']}.qualification.json").write_text(json.dumps(gate))
    for arm in Random(74130+index).sample(["V2","cached_ALNS"],2):
        result=solve(row,minutes,lib,seed,arm,30 if mode=="pilot01" else 60)
        trial.write_result(HERE/mode/f"{row['case']}_{seed}_{arm}.json.gz",result)
        print(row["case"],arm,"accepted",len(result["history"]),flush=True)


def main(mode,cpus):
    compile_kernels()
    out=HERE/mode
    out.mkdir()
    rows=blocks(mode)
    def worker(slot):
        for i in range(slot,len(rows),len(cpus)):
            with (out/f"block{i:03}.log").open("x") as log:
                subprocess.run(["taskset","-c",str(cpus[slot]),sys.executable,"-B",str(Path(__file__).resolve()),
                                "lane",mode,str(i)],stdout=log,stderr=subprocess.STDOUT,check=True)
    with ThreadPoolExecutor(len(cpus)) as pool:
        list(pool.map(worker,range(len(cpus))))
    if len(list(out.glob("*.json.gz")))!=2*len(rows):
        raise RuntimeError("Incomplete road panel")


if __name__=="__main__":
    if sys.argv[1]=="lane":
        lane(sys.argv[2],int(sys.argv[3]))
    else:
        main(sys.argv[1],list(map(int,sys.argv[2:])))
