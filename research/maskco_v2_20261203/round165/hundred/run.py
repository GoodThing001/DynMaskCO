"""Compare equal-clock start portfolios using the strict-reuse engine on 100 customers."""
from concurrent.futures import ThreadPoolExecutor
import importlib.util
import os
from pathlib import Path
from random import Random
import subprocess
import sys
from time import perf_counter
from unittest.mock import patch

import numpy as np

HERE = Path(__file__).resolve().parent
KERNEL = HERE.parents[1] / "round165_kernel/scales01"
V2 = HERE.parents[1]
if (V2 / "round163/trial.py").is_file():
    sys.path[:0] = [str(V2 / "round163"),str(V2 / "round142"),str(V2 / "round153"),
                    str(V2.parents[1] / "C-VRP_Cold-chainVehicleRoutingProblem/scripts/static_profit")]
else:
    sys.path.insert(0,str(KERNEL))
import trial

ARMS = ("dual","triple","bearing")
SEEDS = (74011,74012)


def three(row, arm, seed, kernel):
    if arm not in ("triple","bearing"):
        raise ValueError("Choose triple or bearing for the three-start search")
    started = perf_counter()
    task = trial.ProjectionTask(row)
    distance = np.asarray(task.ins["distance"],np.float64)
    phases, common, search = [], [], {}
    schedule = (("economic",20),("nearest",40),("bearing" if arm=="bearing" else "economic",60))
    for stage,(which,until) in enumerate(schedule):
        tick = perf_counter()
        if which=="nearest":
            routes = trial.nearest(task)
        else:
            routes,_ = trial.economic(task,distance,None,time_band=120 if which=="bearing" else 0)
        first_u = task.evaluate(routes)["net_benefit_U"]
        initial_time = perf_counter()-started
        history = [dict(routes=routes,U=first_u,elapsed_s=initial_time,origin=which+"_construct")]
        stats = trial.improve(task,distance,kernel,history,seed+stage*1000000,started,until)
        phases.append(dict(kind=which,cap=until,construct_s=initial_time-(tick-started),
                           search_seed=seed+stage*1000000,history=history,search=stats))
        for k,v in stats.items():
            search[k] = search.get(k,0)+v
        for e in history:
            if not common or e["U"]>common[-1]["U"]+1e-7:
                common.append(e)
    wall = perf_counter()-started
    return dict(**{k:row[k] for k in ("N","case","source","mother")},arm=arm,seed=seed,core=sorted(os.sched_getaffinity(0)),
                cap_s=60,wall_s=wall,phases=phases,history=common,search=search,
                terminal_U=common[-1]["U"],terminal_score=task.evaluate(common[-1]["routes"],audit=True),
                snapshots={str(t):next(e["U"] for e in reversed(common) if e["elapsed_s"]<=t) for t in (20,30,40,45,60)})


def solve(row, arm, seed, kernel):
    if arm not in ARMS:
        raise ValueError(f"Unknown start portfolio {arm}")
    if arm!="dual":
        result = three(row,arm,seed,kernel)
    else:
        nearest = trial.nearest
        timing = []
        def timed_nearest(task):
            tick = perf_counter()
            routes = nearest(task)
            timing.append(perf_counter()-tick)
            return routes
        with patch.object(trial,"nearest",timed_nearest):
            original = trial.solve(row,"dual_economic",seed,60,kernel,None)
        restarted = original["restart_history"]
        history = [e for e in original["history"] if e["elapsed_s"]<restarted[0]["elapsed_s"]]
        phases = [dict(kind="economic",cap=30,search_seed=seed,construct_s=original["construct_s"],history=history),
                  dict(kind="nearest",cap=60,search_seed=seed+1000000,construct_s=timing[0],history=restarted)]
        result = dict(original,arm=arm,phases=phases)
    for phase in result["phases"]:
        trial.replay(row,phase["history"],phase["cap"])
    if arm!="dual":
        trial.replay(row,result["history"],60)
    return result


def blocks():
    return [(r,s) for s in SEEDS for r in trial.panel() if r["N"]==100]


def lane(output,index):
    definition = importlib.util.spec_from_file_location("strict_reuse",KERNEL / "run.py")
    strict_reuse = importlib.util.module_from_spec(definition)
    definition.loader.exec_module(strict_reuse)
    row,seed = blocks()[index]
    trial.sized_evaluator(100)
    trial.nearest_constructor(100)
    kernel = strict_reuse.get_kernels(100)["reuse"]
    for arm in Random(74010+index).sample(ARMS,len(ARMS)):
        result = solve(row,arm,seed,kernel)
        trial.write_result(output / f"{row['case']}_{seed}_{arm}.json.gz",result)
        print(row["case"],seed,arm,result["terminal_U"],flush=True)


if __name__=="__main__":
    if sys.argv[1]=="lane":
        lane(HERE / sys.argv[2],int(sys.argv[3]))
    else:
        name,*cpus = sys.argv[1:]
        out=HERE/name
        out.mkdir()
        matrix=blocks()
        def worker(slot):
            for i in range(slot,len(matrix),len(cpus)):
                with (out / f"block{i:02}.log").open("w") as logs:
                    subprocess.run(["taskset","-c",cpus[slot],sys.executable,"-B",str(HERE/"run.py"),"lane",name,str(i)],
                                   stdout=logs,stderr=subprocess.STDOUT,check=True)
        with ThreadPoolExecutor(len(cpus)) as pool:
            list(pool.map(worker,range(len(cpus))))
        if len(list(out.glob("*.json.gz")))!=len(matrix)*len(ARMS):
            raise RuntimeError("Incomplete portfolio matrix")
