"""Compare equal-size spatial and route-coherent groups at identical anchors."""
from concurrent.futures import ProcessPoolExecutor
import gzip
import importlib.util
import json
import os
from pathlib import Path
import sys
from time import perf_counter

import numpy as np

HERE = Path(__file__).resolve().parent
PREVIOUS = HERE.parents[1] / "round165_diagnostic/batch01"
definition = importlib.util.spec_from_file_location("seven_customer_diagnostic", PREVIOUS / "run.py")
previous = importlib.util.module_from_spec(definition)
definition.loader.exec_module(previous)
trial = previous.trial


def route_group(anchor, routes, owner, distance):
    anchor_route = owner[anchor]
    ordered = sorted((i for i in range(len(routes)) if i != anchor_route),
                     key=lambda i:min(distance[anchor,x] for x in routes[i]))
    members = [anchor]
    for i in (anchor_route, *ordered):
        ordered_members = sorted((x for x in routes[i] if x != anchor), key=lambda x:(distance[anchor,x],x))
        members.extend(ordered_members[:18-len(members)])
        if len(members) == 18:
            break
    return members


def execute_case(idx, row, out):
    n = row["N"]
    task = trial.ProjectionTask(row)
    kernel = trial.search_kernel(n)
    nodes = np.asarray(task.ins["nodes"], np.float64)
    distance = np.asarray(task.ins["distance"], np.float64)
    model, cfg = task.model, task.c
    params = np.array([cfg["routing"]["speed_km_per_min"], model.rate, model.minimum, model.price,
                       cfg["money"]["distance_U_per_km"], model.cold, cfg["routing"]["capacity_kg"]])
    ordered = np.argsort(distance, axis=1, kind="stable")
    closest = np.array([line[(line != i) & (line != 0)][:17] for i,line in enumerate(ordered)],np.int32)
    peers = np.ascontiguousarray(closest[:,:16])
    arrays = (nodes,distance,params,peers)
    customers = np.arange(1,n+1,dtype=np.int32)
    baseline = json.load(gzip.open(PREVIOUS / "batch01" / f"{row['case']}.json.gz", "rt"))
    parents = []
    for p in baseline["parents"]:
        routes = tuple(map(tuple,p["routes"]))
        base = task.evaluate(routes, audit=True)["net_benefit_U"]
        if abs(base-p["U"])>1e-6:
            raise ValueError("Archived diagnostic parent did not reproduce")
        owner = {x:i for i,r in enumerate(routes) for x in r}
        anchors = [g["ids"][0] for g in p["groups"]]
        srng = np.random.default_rng([165,idx,p["seed"],p["cutoff_s"],1])
        orders = [srng.permutation(customers) for _ in range(12)]
        groups = []
        for j,a in enumerate(anchors):
            # Alternate order to balance the timing of strict repair on the same anchor.
            modes = ("spatial","route") if j%2==0 else ("route","spatial")
            for mode in modes:
                started = perf_counter()
                ids = [a,*map(int,closest[a])] if mode=="spatial" else route_group(a,routes,owner,distance)
                form_s = perf_counter()-started
                candidate = previous.evaluate_group(task,kernel,arrays,routes,ids,orders)
                groups.append(dict(group=j, mode=mode, form_s=form_s, **candidate))
        parents.append(dict(seed=p["seed"], cutoff_s=p["cutoff_s"], elapsed_s=p["elapsed_s"], routes=routes,
                            source_file=p["source_file"], U=base, groups=groups))
    trial.write_result(out / f"{row['case']}.json.gz",dict(case=row["case"],source=row["source"],
                       mother=row["mother"], N=n, index=idx, parents=parents,cpu=sorted(os.sched_getaffinity(0))))


def worker(block):
    i, cores, out = block
    os.sched_setaffinity(0,{cores[i]})
    rows = sorted((r for r in trial.panel() if r["N"]==500),key=lambda r:r["case"])
    for idx in range(i,len(rows),len(cores)):
        execute_case(idx, rows[idx], out)


if __name__ == "__main__":
    name, *arguments = sys.argv[1:]
    cpus = list(map(int,arguments))
    output = HERE / name
    output.mkdir()
    with ProcessPoolExecutor(len(cpus)) as pool:
        list(pool.map(worker, ((i,cpus,output) for i in range(len(cpus)))))
