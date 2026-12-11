"""Compare one restart intervention per arm followed by equal paid search time."""
from concurrent.futures import ProcessPoolExecutor
import ctypes
import gzip
from importlib.util import module_from_spec, spec_from_file_location
import json
import os
from pathlib import Path
import sys
from time import perf_counter
import numpy as np

HERE = Path(__file__).resolve().parent
STUDIES = HERE.parents[1]
spec = spec_from_file_location("route_groups",STUDIES / "round165_route_groups/batch02/run.py")
groups = module_from_spec(spec)
spec.loader.exec_module(groups)
trial = groups.trial


def counterfactual(task, native, fast, data, routes, base, ids, seed):
    nodes, distance, params, peers = data
    n = task.row["N"]
    ids = list(ids)
    task.route.cache_clear()
    task.evaluate(routes)
    out = np.empty(2*n+1,np.int32)
    stats = np.zeros(2,np.int64)
    clients = np.arange(1,n+1,dtype=np.int32)
    rng = np.random.default_rng(seed)
    begin = perf_counter()
    deadline = begin + .6
    best, best_u = routes, base
    state = None
    moves = kicks = 0
    while (remaining := deadline - perf_counter()) > .010:
        if state is not None:
            fast(nodes,distance,params,peers,16,rng.permutation(clients),state,min(.25,remaining-.008),out,stats)
            moves += int(stats[0])
        if state is None or not stats[0]:
            if state is not None:
                a = int(rng.integers(1,n+1))
                ids = [a,*map(int,peers[a,:int(rng.integers(3,10))])]
            removed = set(ids)
            partial = [tuple(i for i in r if i not in removed) for r in best]
            remaining = deadline - perf_counter()
            if remaining <= .010:
                break
            flag = native.repair_exact_cached(nodes,distance,params,trial.packed(partial,n),
                        np.asarray(ids,np.int32),len(ids),True,min(.25,remaining-.008),out,stats)
            if flag < 0:
                raise ValueError("Strict repair rejected a registered removal")
            if not flag:
                continue
            kicks += 1
        candidate = trial.unpacked(out)
        utility = task.evaluate(candidate)["net_benefit_U"]
        if perf_counter() > deadline:
            break
        if utility > best_u + 1e-7:
            best,best_u = candidate,utility
        state = out.copy()
    elapsed = perf_counter()-begin
    value = task.evaluate(best,audit=True)["net_benefit_U"]
    if abs(value-best_u)>1e-6:
        raise ValueError("Timed successor did not reproduce")
    return dict(routes=best,U=best_u,wall_s=elapsed,moves=moves,kicks=kicks)


def run_case(row,seed,folder):
    path = STUDIES / "round165_policy/sample01/sample01" / f"{row['case']}_{seed}.json.gz"
    with gzip.open(path,"rt") as f:
        source = json.load(f)
    task = trial.ProjectionTask(row)
    native = trial.search_kernel(500)
    fast = ctypes.CDLL(str(STUDIES / "round165_kernel/medium01/strict500.so")).granular_reuse
    fast.argtypes,fast.restype = native.granular_step.argtypes,None
    nodes = np.asarray(task.ins["nodes"],np.float64)
    d = np.asarray(task.ins["distance"])
    m,c = task.model,task.c
    params = np.array([c["routing"]["speed_km_per_min"],m.rate,m.minimum,m.price,c["money"]["distance_U_per_km"],m.cold,c["routing"]["capacity_kg"]])
    near = np.argsort(d,axis=1,kind="stable")
    peers = np.array([s[(s!=0)&(s!=i)][:17] for i,s in enumerate(near)],np.int32)
    data = (nodes,d,params,np.ascontiguousarray(peers[:,:16]))
    rows = []
    for i,p in enumerate(source["parents"]):
        parent = tuple(map(tuple,p["routes"]))
        owner = {v:j for j,r in enumerate(parent) for v in r}
        rng = np.random.default_rng([74070,i,seed,sum(map(ord,row["case"]))])
        for j,a in enumerate(rng.choice(500,3,replace=False)+1):
            a = int(a)
            options = {"small":[a,*map(int,peers[a,:int(rng.integers(3,10))])],
                       "spatial18":[a,*map(int,peers[a])],"route18":groups.route_group(a,parent,owner,d)}
            s = int(rng.integers(2**31))
            records = []
            for arm in rng.permutation(list(options)):
                ids = options[arm]
                outcome = counterfactual(task,native,fast,data,parent,p["U"],ids,s)
                records.append(dict(arm=str(arm),ids=ids,**outcome))
            rows.append(dict(parent=i,anchor=a,rep=j,search_seed=s,results=records))
    trial.write_result(folder / f"{row['case']}_{seed}.json.gz",dict(case=row["case"],seed=seed,pools=rows))


def lane(args):
    i,cpus,out = args
    os.sched_setaffinity(0,{cpus[i]})
    rows = [(r,s) for r in trial.panel() if r["N"]==500 for s in (73961,73962,73963)]
    for row,s in rows[i::len(cpus)]:
        run_case(row,s,out)
        print(row["case"],s,flush=True)


if __name__=="__main__":
    name,*cpus = sys.argv[1:]
    cpus = list(map(int,cpus))
    out = HERE / name
    out.mkdir()
    with ProcessPoolExecutor(len(cpus)) as pool:
        list(pool.map(lane,((i,cpus,out) for i in range(len(cpus)))))
