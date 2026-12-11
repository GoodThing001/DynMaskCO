"""Pair learned and distance granular neighborhoods after the same type of economic prefix."""
from concurrent.futures import ThreadPoolExecutor
import ctypes
from pathlib import Path
import os
from random import Random
import subprocess
import sys
from time import perf_counter
from unittest.mock import patch

HERE=Path(__file__).resolve().parent
sys.path.insert(0,str(HERE.parent/"round158_1000"))
from trial import NATIVE, Task, panel, save, core, np, v2_arms
from native_size import inputs, runtime
from profit_neural import predict

ARMS=("alns","distance40","learned40","distance52","learned52")
SEEDS=(73101,73102)

def peers(task, parent, model, deadline):
    d=np.asarray(task.ins["distance"])
    near=np.argsort(d,axis=1,kind="stable")
    near=np.array([row[row!=i][:16] for i,row in enumerate(near)],dtype=np.int32)
    if model is None:
        return near,0
    assigned=set()
    top={}
    routes=sorted(parent,key=lambda r:(-len(r),min(r)))
    hidden={i for k,r in enumerate(routes) for j,i in enumerate(r) if (k+j)%4==0}
    if not hidden:
        hidden={routes[0][0]}
    data=inputs(1000)(task).build(parent,hidden)
    remaining=set(range(len(routes)))
    count=0
    while remaining and perf_counter()<deadline-.2:
        anchor=min(remaining)
        distances=d[list(routes[anchor])].min(axis=0)
        ranked=sorted(remaining,key=lambda k:(min(distances[i] for i in routes[k]),k))
        block=[]
        for k in ranked:
            route=routes[k]
            if len(block)+len(route)>100 and block:
                continue
            block.extend(route[:100-len(block)])
            if len(block)==100:
                break
        primary=[i for i in block if i not in assigned]
        assigned.update(primary)
        remaining.difference_update(k for k in ranked if all(i in assigned for i in routes[k]))
        if anchor in remaining:
            remaining.remove(anchor)
        if len(block)<100:
            used=set(block)
            block.extend([int(i) for i in np.argsort(distances) if i and i not in used][:100-len(block)])
        ids=np.array([0,*block])
        adj=data["adjacency"][0][np.ix_(ids,ids)]
        batch=dict(features=data["features"][:,ids,:],adjacency=adj[None],
                   timestep=np.asarray([adj[1:].sum()/200],np.float32))
        heat=predict(model,batch)
        ranking=np.argsort(-(heat+heat.T),axis=1,kind="stable")
        primary=set(primary)
        for slot,i in enumerate(block,1):
            if i not in primary:
                continue
            selected=list(near[i,:8])
            selected+= [int(ids[j]) for j in ranking[slot] if j and int(ids[j])!=i and int(ids[j]) not in selected][:8]
            top[i]=selected
        count+=1
    for i,row in top.items():
        near[i]=row
    return near,count

def prefix(task, initial, insertion, seed, cut, started):
    c=v2_arms.core
    c.staged.SEED=seed
    search=v2_arms.search_for_size(1000)
    with patch.object(c.staged.jit_alns,"search_scope",lambda _:c.operation_scope(task)):
        run=c.staged.alns_phase(task,initial,insertion,search,started+cut,started)
    return [dict(routes=e["routes"],U=e["score"]["net_benefit_U"],elapsed_s=e["global_elapsed_s"],
                 origin="alns") for e in run["history"]]

def solve(row,task,fixed,lib,arm,seed,cpu):
    initial=task.initial()
    b=dict(cpu=cpu,case=row["case"],seed=seed,seconds=60,N=1000,key=f"{row['case']}_{seed}")
    warm=v2_arms.core.JitOptions(task)
    with v2_arms.core.operation_scope(task):
        warm(task,((2,),),1)
    task.route.cache_clear()
    started=perf_counter()
    end=started+60
    cut=60 if arm=="alns" else int(arm[-2:])
    insertion=v2_arms.core.JitOptions(task)
    history=prefix(task,initial,insertion,seed,cut,started)
    parent=history[-1]
    u0=history[0]["U"]
    phase_u=parent["U"]
    actual=perf_counter()-started
    calls=queries=accepted=0
    policy_time=0.
    if cut<60:
        pool=fixed.pool
        args=pool.inputs(task)
        answer=np.empty(2001,np.int32)
        stats=np.empty(2,np.int64)
        rng=np.random.default_rng([seed,73410])
        stamp=perf_counter()
        with fixed.access.restricted_scope(fixed.scope):
            candidates,calls=peers(task,parent["routes"],fixed.model if arm.startswith("learned") else None,end)
        policy_time=perf_counter()-stamp
        pack=pool.pack(parent["routes"])
        while (left:=end-perf_counter())>.025:
            order=rng.permutation(np.arange(1,1001,dtype=np.int32))
            lib.granular_step(*args,candidates,16,order,pack,min(.50,left-.020),answer,stats)
            queries+=int(stats[1])
            if not stats[0]:
                break
            routes=pool.unpack(answer)
            u=task.evaluate(routes,audit=True)["net_benefit_U"]
            elapsed=perf_counter()-started
            if elapsed<=60 and u>history[-1]["U"]+1e-7:
                history.append(dict(routes=routes,U=u,elapsed_s=elapsed,origin="granular"))
                accepted+=1
                pack=answer.copy()
            else:
                break
    wall=perf_counter()-started
    fresh=Task(row)
    if core.fleet(history[0]["routes"])!=initial or abs(u0-row["initial_U"])>1e-6:
        raise ValueError("Common initial differs")
    last=-float("inf")
    for h in history:
        value=fresh.evaluate(h["routes"],audit=True)["net_benefit_U"]
        if not 0<=h["elapsed_s"]<=60 or abs(value-h["U"])>1e-6 or h["U"]<last-1e-6:
            raise ValueError("Acceptance trace did not pass")
        last=h["U"]
    return dict(**b,arm=arm,source=row["source"],mother=row["mother"],initial_U=u0,history=history,
                U=last,U45=next(h["U"] for h in reversed(history) if h["elapsed_s"]<=45),
                wall_s=wall,prefix_U=phase_u,prefix_return_s=actual,policy_s=policy_time,
                forwards=calls,queries=queries,accepted=accepted)

def lane(index,cpu):
    os.sched_setaffinity(0,{cpu})
    rows=panel()
    row=rows[index%8]
    task=Task(row)
    fixed=runtime(NATIVE)
    fixed.scope=fixed.access.Scope("round159-development",frozenset({(task.fold,task.role,task.ins["name"])}),
                                  frozenset({"initialize","infer","search"}))
    lib=ctypes.CDLL(str(HERE/"granular.so"))
    p=fixed.pool
    lib.granular_step.argtypes=[p.F64,p.F64,p.F64,p.I32,ctypes.c_int,p.I32,p.I32,ctypes.c_double,p.I32,p.I64]
    lib.granular_step.restype=None
    v2_arms.load_pinned_alns()
    seed=SEEDS[index//8]
    order=list(ARMS)
    Random(73411).shuffle(order)
    order=order[index%5:]+order[:index%5]
    for arm in order:
        path=HERE/"paired"/f"{row['case']}_{seed}_{arm}.json.gz"
        if path.exists():
            continue
        r=solve(row,task,fixed,lib,arm,seed,cpu)
        save(path,r)
        print(r["key"],arm,r["U"],r["accepted"],r["forwards"],flush=True)

def main():
    if sys.argv[1]=="lane":
        lane(int(sys.argv[2]),int(sys.argv[3]))
        return
    cpus=list(map(int,sys.argv[2:]))
    code=HERE/"native.cpp"
    code.write_text((NATIVE/"masked_repair.cpp").read_text()+"\n"+(HERE/"neighborhood.cpp").read_text())
    subprocess.run(["g++","-O3","-std=c++17","-fPIC","-shared",str(code),"-o",str(HERE/"granular.so")],check=True)
    (HERE/"paired").mkdir(exist_ok=True)
    def worker(slot):
        for i in range(slot,16,len(cpus)):
            cpu=cpus[slot]
            with (HERE/"paired"/f"lane{i}_{os.environ['ROUND159_ATTEMPT']}.log").open("x") as log:
                ret=subprocess.run(["taskset","-c",str(cpu),sys.executable,"-B",str(Path(__file__).resolve()),
                                    "lane",str(i),str(cpu)],stdout=log,stderr=subprocess.STDOUT)
            if ret.returncode:
                return ret.returncode
        return 0
    with ThreadPoolExecutor(len(cpus)) as pool:
        exits=list(pool.map(worker,range(len(cpus))))
    if any(exits) or len(list((HERE/"paired").glob("*.json.gz")))!=80:
        raise RuntimeError(f"Incomplete matrix: {exits}")

if __name__=="__main__":
    main()
