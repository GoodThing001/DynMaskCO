"""Measure exact insertion reuse separately from learned removal in CPU ALNS."""
import ctypes
from concurrent.futures import ThreadPoolExecutor
from importlib.util import module_from_spec,spec_from_file_location
import json
import os
from pathlib import Path
from random import Random
import subprocess
import sys
from time import perf_counter
from unittest.mock import patch

HERE=Path(__file__).resolve().parent
spec=spec_from_file_location("granular_trial",HERE.parent/"round159_1000/trial.py")
previous=module_from_spec(spec)
spec.loader.exec_module(previous)
from trial import Task, panel, save, core, np, v2_arms, NATIVE
from native_size import runtime,specialize

ARMS=("alns","cached","learned")
SEEDS=(73101,73102)

class Exact:
    def __init__(self,task,fixed,library):
        self.pool=fixed.pool
        self.params=self.pool.inputs(task)
        self.fn=library.repair_exact_cached
        p=self.pool
        self.fn.argtypes=[p.F64,p.F64,p.F64,p.I32,p.I32,ctypes.c_int,ctypes.c_bool,ctypes.c_double,p.I32,p.I64]
        self.fn.restype=ctypes.c_int
        self.out=np.empty(2001,np.int32)
        self.stats=np.zeros(1,np.int64)
        self.calls=self.prices=0
    def __call__(self,task,partial,removed,*,regret,deadline):
        search=v2_arms.core.staged.jit_alns.profit_search
        if perf_counter()>=deadline:
            raise search.BudgetExpired
        pending=np.array(sorted(removed),np.int32)
        flag=self.fn(*self.params,self.pool.pack(partial),pending,len(pending),regret,
                     deadline-perf_counter(),self.out,self.stats)
        self.calls+=1
        if flag==0 or perf_counter()>=deadline:
            raise search.BudgetExpired
        if flag!=1:
            raise ValueError("Strict cache requires a feasible partial fleet")
        self.prices+=int(self.stats[0])
        return self.pool.unpack(self.out)

def qualification(row,task,fixed,lib,index):
    root=v2_arms.core
    search=root.staged.jit_alns.profit_search
    exact=Exact(task,fixed,lib)
    jit=root.JitOptions(task)
    rng=np.random.default_rng(73450+index)
    records=[]
    with root.operation_scope(task),patch.object(search,"insertion_options",jit):
        jit(task,((2,),),1)
        for trial in range(4):
            removed=tuple(map(int,rng.choice(np.arange(1,1001),10,replace=False)))
            partial=search.remove_customers(task.initial(),removed)
            for regret in (False,True):
                tick=perf_counter()
                base=search.repair(task,partial,removed,regret=regret,deadline=tick+60)
                old=perf_counter()-tick
                tick=perf_counter()
                got=exact(task,partial,removed,regret=regret,deadline=tick+60)
                new=perf_counter()-tick
                a,b=(task.evaluate(s,audit=True)["net_benefit_U"] for s in (base,got))
                if abs(a-b)>1e-6:
                    raise ValueError(f"Cached repair changed utility: {a} {b}")
                records.append(dict(regret=regret,matched=base==got,removed=removed,
                                    base_s=old,cached_s=new,U=a))
    save(HERE/"gate"/f"{row['case']}.json.gz",records)

def result_file(folder,case,seed,arm):
    name="learned02" if arm=="learned" else arm
    return folder/f"{case}_{seed}_{name}.json.gz"

def solve(row,task,fixed,lib,seed,cpu,arm,output=HERE/"paired"):
    initial=task.initial()
    root=v2_arms.core
    search=root.staged.jit_alns.profit_search
    insertion=root.JitOptions(task)
    with root.operation_scope(task):
        insertion(task,((2,),),1)
    task.route.cache_clear()
    start=perf_counter()
    cache=Exact(task,fixed,lib) if arm!="alns" else search.repair
    forwards=0
    policy_s=0.
    base=v2_arms.search_for_size
    def shaped(size):
        configured=base(size)
        # Specialize the original source directly, retaining cooling and all other operators.
        if arm!="learned":
            return configured
        return specialize(search.alns_search,
                          [("1,101","1,1001"),
                           ("0.01,0.98",f"0.01,{root.staged.jit_alns.COOLING}"),
                           ("removed = sorted(range(1,1001),key=lambda i:(task.ins['distance'][center][i],i))[:remove_count]",
                            "removed = learned_removed(center, remove_count)")],
                          dict(vars(search),learned_removed=learned_removed))
    def learned_removed(center,count):
        return [center,*map(int,candidates[center,:count-1])]
    if arm=="learned":
        tick=perf_counter()
        with fixed.access.restricted_scope(fixed.scope):
            candidates,forwards=previous.peers(task,initial,fixed.model,start+60)
        # The depot participates in inference but is never eligible for removal.
        merged=np.zeros((1001,9),np.int32)
        for i in range(1,1001):
            spatial=[int(j) for j in candidates[i,:8] if j>0 and j!=i][:5]
            learned=[int(j) for j in candidates[i,8:] if j>0 and j!=i and j not in spatial][:4]
            ordered=list(dict.fromkeys(spatial+learned+
                         [int(j) for j in candidates[i] if j>0 and j!=i]))
            merged[i]=ordered[:9]
        candidates=merged
        policy_s=perf_counter()-tick
    with patch.object(search,"repair",cache),patch.object(v2_arms,"search_for_size",shaped):
        r=v2_arms.run(task,initial,seed,60,"alns60",None,started=start)
    wall=perf_counter()-start
    r.update(budget_s=60,managed_wall_s=wall,cpu_affinity=[cpu])
    key=f"{row['case']}_{seed}"
    b=dict(key=key,case=row["case"],N=1000,seconds=60,cpu=cpu,seed=seed)
    fresh=Task(row)
    a=core.audit_arm(fresh,b,"alns60",r,initial,row["initial_U"])
    hist=r["history"]
    out=dict(**b,arm=arm,source=row["source"],mother=row["mother"],initial_U=row["initial_U"],history=hist,
             U=r["U"],U45=next(h["U"] for h in reversed(hist) if h["elapsed_s"]<=45),
             wall_s=wall,accepted=len(hist)-1,policy_s=policy_s,forwards=forwards,
             iterations=r["telemetry"]["alns_iterations"],strict_states=a["strict_states"],
             prices=cache.prices if arm!="alns" else None)
    save(result_file(output,row["case"],seed,arm),out)
    print(key,arm,r["U"],out["iterations"],flush=True)

def lane(mode,index,cpu):
    os.sched_setaffinity(0,{cpu})
    row=panel()[index%8]
    task=Task(row)
    lib=ctypes.CDLL(str(HERE/"cached.so"))
    fixed=runtime(NATIVE)
    fixed.scope=fixed.access.Scope("round160-development",frozenset({(task.fold,task.role,task.ins["name"])}),
                                  frozenset({"initialize","infer","search"}))
    v2_arms.load_pinned_alns()
    if mode=="gate":
        qualification(row,task,fixed,lib,index)
        return
    arms=list(ARMS)
    Random(73452+index).shuffle(arms)
    seed=SEEDS[index//8]
    for arm in arms:
        if not result_file(HERE/"paired",row["case"],seed,arm).exists():
            solve(row,task,fixed,lib,seed,cpu,arm)

def main():
    if sys.argv[1]=="lane":
        lane(sys.argv[2],int(sys.argv[3]),int(sys.argv[4]))
        return
    cpus=list(map(int,sys.argv[2:]))
    code=HERE/"native.cpp"
    code.write_text((NATIVE/"masked_repair.cpp").read_text()+"\n"+(HERE/"regret.cpp").read_text())
    subprocess.run(["g++","-O3","-std=c++17","-fPIC","-shared",str(code),"-o",str(HERE/"cached.so")],check=True)
    for mode,count,expected in (("gate",8,8),("paired",16,48)):
        folder=HERE/mode
        folder.mkdir(exist_ok=True)
        def worker(slot):
            for i in range(slot,count,len(cpus)):
                if mode=="gate" and (folder/f"{panel()[i]['case']}.json.gz").exists():
                    continue
                cpu=cpus[slot]
                with (folder/f"lane{i}_{os.environ['ROUND160_ATTEMPT']}.log").open("x") as log:
                    r=subprocess.run(["taskset","-c",str(cpu),sys.executable,"-B",str(Path(__file__).resolve()),
                                      "lane",mode,str(i),str(cpu)],stdout=log,stderr=subprocess.STDOUT)
                if r.returncode:
                    return r.returncode
            return 0
        with ThreadPoolExecutor(min(len(cpus),count)) as pool:
            exits=list(pool.map(worker,range(min(len(cpus),count))))
        files=[p for p in folder.glob("*.json.gz") if not p.name.endswith("_learned.json.gz")]
        if any(exits) or len(files)!=expected:
            raise RuntimeError(f"Incomplete {mode}: {exits}")
        print(mode,"complete",flush=True)

if __name__=="__main__":
    main()
