"""Measure the marginal contribution of a learned third raw start within 60 seconds."""
from concurrent.futures import ThreadPoolExecutor
from contextlib import nullcontext
import ctypes
from importlib.util import module_from_spec,spec_from_file_location
import json
import os
from pathlib import Path
from random import Random
import subprocess
import sys
from time import perf_counter
from types import SimpleNamespace
from unittest.mock import patch
import numpy as np

HERE=Path(__file__).resolve().parent
ROOT=HERE.parents[1]
sys.path.insert(0,str(ROOT/"round165_reference/main01"))
ARMS=("dual","economic3","heat3","permuted3")


def matrix(name):
    panel="confirmation_panel.json" if name=="portfolioconfirm01" else "panel.json"
    rows=json.loads((HERE/panel).read_text())
    seeds=(74113,74114) if name=="portfolioconfirm01" else (74111,74112)
    return [(row,seed) for seed in seeds for row in rows]


def imported(key,path):
    spec=spec_from_file_location(key,path)
    mod=module_from_spec(spec)
    spec.loader.exec_module(mod)
    return mod


def three(row,seed,arm,kernel,model):
    import trial,construct
    tick=perf_counter()
    task=trial.ProjectionTask({k:row[k] for k in trial.RAW_FIELDS})
    distance=np.asarray(task.ins["distance"],np.float64)
    stages=[]
    shared=[]
    for i,kind in enumerate(("economic","nearest",arm)):
        start=perf_counter()
        if kind=="nearest":
            routes=trial.nearest(task)
            costs={}
        else:
            perm=nullcontext()
            if kind=="permuted3":
                refresh=construct.LocalPrior.refresh
                rng=np.random.default_rng(seed+931)
                def randomized(prior,*args):
                    refresh(prior,*args)
                    begin=perf_counter()
                    indices=np.r_[0,rng.permutation(np.arange(1,len(prior.edge)))]
                    prior.edge=prior.edge[np.ix_(indices,indices)]
                    prior.seconds+=perf_counter()-begin
                perm=patch.object(construct.LocalPrior,"refresh",randomized)
            with perm:
                routes,costs=trial.economic(task,distance,model if kind in ("heat3","permuted3") else None)
        score=task.evaluate(routes)["net_benefit_U"]
        h=[dict(routes=routes,U=score,elapsed_s=perf_counter()-tick,origin=kind+"_construct")]
        used=perf_counter()-start
        until=(i+1)*20
        search=trial.improve(task,distance,kernel,h,seed+i*1000000,tick,until)
        stages.append(dict(kind=kind,cap=until,construct_s=used,construct_stats=costs,history=h,search=search))
        shared.extend(e for e in h if not shared or e["U"]>shared[-1]["U"]+1e-7)
    wall=perf_counter()-tick
    return dict(**{k:row[k] for k in ("case","mother","source","N")},seed=seed,arm=arm,
                core=list(os.sched_getaffinity(0)),cap_s=60,wall_s=wall,phases=stages,history=shared,
                terminal_U=shared[-1]["U"],terminal_score=task.evaluate(shared[-1]["routes"],audit=True))


def lane(batch,index):
    import trial
    from profit_neural import predict
    row,seed=matrix(batch)[index]
    frozen=trial.v1_native._ready()
    scope=frozen.access.Scope("raw-third-opening",frozenset({(0,"development",row["case"])}),
                              frozenset({"initialize","infer","search"}))
    three_start=imported("three_start",ROOT/"round165_hundred/main01/run.py")
    trial.sized_evaluator(100)
    trial.nearest_constructor(100)
    base=trial.search_kernel(100)
    strict=ctypes.CDLL(str(ROOT/"round165_kernel/scales01/strict100.so")).granular_reuse
    strict.argtypes,strict.restype=base.granular_step.argtypes,None
    kernel=SimpleNamespace(granular_step=strict,repair_exact_cached=base.repair_exact_cached)
    with frozen.access.restricted_scope(scope):
        predict(frozen.model,dict(features=np.zeros((1,51,16),np.float32),adjacency=np.zeros((1,51,51),np.float32),
                                  timestep=np.zeros(1,np.float32)))
        for arm in Random(74110+index).sample(ARMS,len(ARMS)):
            raw={k:row[k] for k in trial.RAW_FIELDS}
            if arm=="dual":
                result=three_start.solve(raw,arm,seed,kernel)
            else:
                result=three(raw,seed,arm,kernel,frozen.model)
            trial.write_result(HERE/batch/f"{row['case']}_{seed}_{arm}.json.gz",result)
            print(row["case"],seed,arm,result["terminal_U"],flush=True)


def main(batch,cores):
    work=matrix(batch)
    output=HERE/batch
    output.mkdir()
    def worker(slot):
        for i in range(slot,len(work),len(cores)):
            with (output/f"block{i:03}.log").open("x") as f:
                subprocess.run(["taskset","-c",cores[slot],sys.executable,"-B",str(Path(__file__).resolve()),
                                "lane",batch,str(i)],stdout=f,stderr=subprocess.STDOUT,check=True)
    with ThreadPoolExecutor(len(cores)) as workers:
        list(workers.map(worker,range(len(cores))))
    if len(list(output.glob("*.json.gz")))!=len(work)*len(ARMS):
        raise ValueError("Incomplete portfolio comparison")


if __name__=="__main__":
    if sys.argv[1]=="lane":
        lane(sys.argv[2],int(sys.argv[3]))
    else:
        main(sys.argv[1],sys.argv[2:])
