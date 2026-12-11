"""Allocate the final eight seconds of cached ALNS to exact granular neighborhoods."""
from concurrent.futures import ThreadPoolExecutor
import ctypes
from importlib.util import module_from_spec,spec_from_file_location
from pathlib import Path
import os
from random import Random
import subprocess
import sys
from time import perf_counter
from unittest.mock import patch

HERE=Path(__file__).resolve().parent
ROOT=HERE.parent
spec=spec_from_file_location("cachetrial",ROOT/"round160_1000/trial.py")
cached=module_from_spec(spec)
spec.loader.exec_module(cached)
granular=cached.previous
from trial import Task, panel, save, core, np, v2_arms, NATIVE
from native_size import runtime

ARMS=("alns","cached","distance","augment")
SEEDS=(73101,73102)

def peer_arrays(task,fixed,parent,arm,deadline):
    d=np.asarray(task.ins["distance"])[1:,1:]
    near=np.empty((1001,16),np.int32)
    near[0]=np.arange(1,17)
    np.fill_diagonal(d,np.inf)
    near[1:]=np.argsort(d,axis=1,kind="stable")[:,:16]+1
    if arm=="distance":
        return near,0,0
    with fixed.access.restricted_scope(fixed.scope):
        proposals,calls=granular.peers(task,parent,fixed.model,min(deadline,perf_counter()+1.25))
    more=np.empty((1001,24),np.int32)
    updated=0
    for i,n in enumerate(near):
        extra=[j for j in proposals[i,8:] if j!=0 and j!=i and j not in n]
        updated+=bool(extra)
        # A repeated candidate makes no change to the exact search order.
        more[i]=[*n,*extra,*n[:8-len(extra)]]
    return more,calls,updated

def solve(row,task,fixed,cachelib,lib,arm,seed,cpu):
    if arm in ("alns","cached"):
        return cached.solve(row,task,fixed,cachelib,seed,cpu,arm,output=HERE/"paired")
    initial=task.initial()
    root=v2_arms.core
    search=root.staged.jit_alns.profit_search
    task.route.cache_clear()
    started=perf_counter()
    deadline=started+60
    insertion=root.JitOptions(task)
    inject=cached.Exact(task,fixed,cachelib)
    with patch.object(search,"repair",inject):
        history=granular.prefix(task,initial,insertion,seed,52,started)
    phase=history[-1]["U"]
    elapsed=perf_counter()-started
    pool=fixed.pool
    args=pool.inputs(task)
    rng=np.random.default_rng([seed,73501])
    stats=np.empty(2,np.int64)
    answer=np.empty(2001,np.int32)
    stamp=perf_counter()
    candidates,calls,touched=peer_arrays(task,fixed,history[-1]["routes"],arm,deadline)
    policy=perf_counter()-stamp
    packed=pool.pack(history[-1]["routes"])
    queries=accepted=0
    while (left:=deadline-perf_counter())>.025:
        order=rng.permutation(np.arange(1,1001,dtype=np.int32))
        lib.granular_step(*args,candidates,candidates.shape[1],order,packed,min(.50,left-.020),answer,stats)
        queries+=int(stats[1])
        if not stats[0]:
            break
        routes=pool.unpack(answer)
        u=task.evaluate(routes,audit=True)["net_benefit_U"]
        t=perf_counter()-started
        if t>60 or u<=history[-1]["U"]+1e-7:
            break
        history.append(dict(routes=routes,U=u,elapsed_s=t,origin="granular"))
        packed=answer.copy()
        accepted+=1
    wall=perf_counter()-started
    fresh=Task(row)
    last=-float("inf")
    if core.fleet(history[0]["routes"])!=initial or abs(history[0]["U"]-row["initial_U"])>1e-6:
        raise ValueError("Initial fleet differs")
    for h in history:
        value=fresh.evaluate(h["routes"],audit=True)["net_benefit_U"]
        if not 0<=h["elapsed_s"]<=60 or abs(value-h["U"])>1e-6 or h["U"]<last-1e-6:
            raise ValueError("Replay differs")
        last=h["U"]
    key=f"{row['case']}_{seed}"
    out=dict(key=key,case=row["case"],N=1000,seconds=60,cpu=cpu,seed=seed,arm=arm,source=row["source"],
             mother=row["mother"],initial_U=row["initial_U"],history=history,U=last,
             U45=next(h["U"] for h in reversed(history) if h["elapsed_s"]<=45),
             wall_s=wall,accepted=accepted,policy_s=policy,forwards=calls,iterations=inject.calls,
             strict_states=len(history),prices=inject.prices,prefix_U=phase,prefix_return_s=elapsed,
             learned_coverage=touched,queries=queries)
    save(HERE/"paired"/f"{key}_{arm}.json.gz",out)
    print(key,arm,last,accepted,flush=True)

def lane(index,cpu):
    os.sched_setaffinity(0,{cpu})
    row=panel()[index%8]
    task=Task(row)
    fixed=runtime(NATIVE)
    fixed.scope=fixed.access.Scope("round161-development",frozenset({(task.fold,task.role,task.ins["name"])}),
                                  frozenset({"initialize","infer","search"}))
    v2_arms.load_pinned_alns()
    cachelib=ctypes.CDLL(str(ROOT/"round160_1000/cached.so"))
    lib=ctypes.CDLL(str(ROOT/"round159_1000/granular.so"))
    p=fixed.pool
    lib.granular_step.argtypes=[p.F64,p.F64,p.F64,p.I32,ctypes.c_int,p.I32,p.I32,ctypes.c_double,p.I32,p.I64]
    lib.granular_step.restype=None
    seed=SEEDS[index//8]
    order=list(ARMS)
    Random(73510+index).shuffle(order)
    for arm in order:
        if not (HERE/"paired"/f"{row['case']}_{seed}_{arm}.json.gz").exists():
            solve(row,task,fixed,cachelib,lib,arm,seed,cpu)

def main():
    if sys.argv[1]=="lane":
        lane(int(sys.argv[2]),int(sys.argv[3]))
        return
    cpus=list(map(int,sys.argv[2:]))
    folder=HERE/"paired"
    folder.mkdir(exist_ok=True)
    def worker(slot):
        for i in range(slot,16,len(cpus)):
            cpu=cpus[slot]
            with (folder/f"lane{i}_{os.environ['ROUND161_ATTEMPT']}.log").open("x") as log:
                result=subprocess.run(["taskset","-c",str(cpu),sys.executable,"-B",str(Path(__file__).resolve()),
                                       "lane",str(i),str(cpu)],stdout=log,stderr=subprocess.STDOUT)
            if result.returncode:
                return result.returncode
        return 0
    with ThreadPoolExecutor(len(cpus)) as pool:
        exits=list(pool.map(worker,range(len(cpus))))
    if any(exits) or len(list(folder.glob("*.json.gz")))!=64:
        raise RuntimeError(f"Incomplete comparison: {exits}")

if __name__=="__main__":
    main()
