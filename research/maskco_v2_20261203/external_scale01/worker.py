"""Run the registered cold-chain comparators sequentially on a paired physical core."""
from pathlib import Path
import gzip
import importlib
import json
import os
import random
import sys
from time import perf_counter
from unittest.mock import patch

HERE=Path(__file__).resolve().parent
BASE=Path("/home/hzeng/project/MASKCO-Main/_maskco_v2_20261208/round142_round157/bundle")
V2=BASE/"research/maskco_v2_20261203"
sys.path[:0]=[str(V2/"round142"),str(V2/"round153"),str(BASE/"C-VRP_Cold-chainVehicleRoutingProblem/scripts/static_profit")]
from native_size import ProjectionTask, specialize
import v2_arms
import numpy as np
import torch
import pyvrp
import nds_economic
import profit_search
from timed_search import SearchClock

ARMS=("ALNS+","NDS-Econ","PyVRP-HGS")
SEEDS=(73101,73102)

class Task(ProjectionTask):
    def identity(self):
        return {k:self.row[k] for k in ("case","mother","N","source")}

def scaled_policy():
    # The pretrained network accepts variable node counts. Only rollout buffers are size dependent.
    policy=nds_economic.Destroy()
    masks=specialize(nds_economic.Destroy.masks,
                     [("(1,100)","(1,feat.node_xy.shape[1])"),
                      ("(1,100,2)","(1,feat.node_xy.shape[1],2)"),
                      ("(1,k,101)","(1,k,feat.node_xy.shape[1]+1)")],vars(nds_economic).copy())
    policy.masks=masks.__get__(policy)
    return policy

def hgs(task,clock,seed):
    module=importlib.import_module("pyvrp.solve")
    nodes=task.ins["nodes"]
    tick=lambda v:round(1000*v)
    clients=[pyvrp.Client(tick(x),tick(y),delivery=[tick(q)],service_duration=tick(s),
                          tw_early=tick(a),tw_late=tick(b)) for _,x,y,q,a,b,s in nodes[1:]]
    depot=pyvrp.Depot(tick(nodes[0][1]),tick(nodes[0][2]))
    vehicle=pyvrp.VehicleType(num_available=len(clients),capacity=[tick(task.c["routing"]["capacity_kg"])],
                 tw_early=tick(nodes[0][4]),tw_late=tick(nodes[0][5]),
                 unit_distance_cost=tick(task.c["money"]["distance_U_per_km"]),
                 unit_duration_cost=tick(task.model.cold))
    distance=np.asarray(task.ins["distance"])
    data=pyvrp.ProblemData(clients,[depot],[vehicle],[np.rint(1000*distance).astype("int64")],
             [np.rint(1000*distance/task.c["routing"]["speed_km_per_min"]).astype("int64")])
    common=pyvrp.Solution(data,[list(r) for r in task.initial()])
    ga=module.GeneticAlgorithm
    calls=0
    class SeededGA(ga):
        def __init__(self,data,pm,rng,pop,ls,xover,initial,params):
            super().__init__(data,pm,rng,pop,ls,xover,[common,*initial[1:]],params)
        def run(self,stop,collect_stats,display):
            last=None
            def observe(cost):
                nonlocal last,calls
                if perf_counter()>=clock.deadline:
                    return True
                if self._best.is_feasible() and self._best is not last:
                    last=self._best
                    routes=[]
                    for route in last.routes():
                        part=()
                        for i in route.visits():
                            joined=part+(i,)
                            if part and not task.route(joined).feasible:
                                routes.append(part)
                                joined=(i,)
                            part=joined
                        routes.append(part)
                    calls+=1
                    clock.offer(routes,calls)
                return perf_counter()>=clock.deadline
            return super().run(observe,collect_stats,display)
    with patch.object(module,"GeneticAlgorithm",SeededGA):
        result=module.solve(data,lambda _:perf_counter()>=clock.deadline,seed,False)
    return dict(iterations=result.num_iterations,proposals=calls)

def solve(row,arm,seed,seconds,policy):
    task=Task(row)
    common=task.initial()
    torch.manual_seed(seed)
    np.random.seed(seed)
    random.seed(seed)
    # Compile the shared insertion kernel on one trivial input, before the online clock.
    insert=v2_arms.core.JitOptions(task)
    with v2_arms.core.operation_scope(task):
        insert(task,((2,),),1)
    task.route.cache_clear()
    start=perf_counter()
    if arm=="ALNS+":
        out=v2_arms.run(task,common,seed,seconds,"alns60",None,started=start)
        history=out["history"]
        walk=out["accepted_current"]
        info=out["telemetry"]
    else:
        clock=SearchClock(task,seconds)
        clock.start=start
        clock.deadline=start+seconds
        if arm=="NDS-Econ":
            # The search constructs the JIT insertion inputs within the paid budget.
            with v2_arms.core.operation_scope(task),patch.object(profit_search,"insertion_options",v2_arms.core.JitOptions(task)):
                out=nds_economic.search(policy,task,clock,seed)
            info={k:out.get(k) for k in ("iterations","learned_proposals")}
        else:
            clock.initialize()
            info=hgs(task,clock,seed)
        history=[dict(routes=h["routes"],elapsed_s=h["elapsed_s"],U=h["score"]["net_benefit_U"]) for h in clock.events]
        walk=[]
    wall=perf_counter()-start
    if history[0]["routes"]!=row["initial_routes"] or abs(history[0]["U"]-row["initial_U"])>1e-6:
        raise ValueError("Common starting fleet mismatch")
    fresh=Task(row)
    for h in history+walk:
        audited=fresh.evaluate(h["routes"],audit=True)
        if abs(audited["net_benefit_U"]-h["U"])>1e-6 or not 0<=h["elapsed_s"]<=seconds:
            raise ValueError("Trace replay or selection time mismatch")
    return dict(**task.identity(),seed=seed,method=arm,budget_s=seconds,cpu=list(os.sched_getaffinity(0)),
                U=history[-1]["U"],initial_U=row["initial_U"],elapsed_s=wall,selected_s=history[-1]["elapsed_s"],
                history=history,alns_accepted_walk=walk,info=info)

def save(out,key,value):
    tmp=out/(key+".tmp")
    with gzip.open(tmp,"wt",compresslevel=2) as f:
        json.dump(value,f,allow_nan=False,separators=(",",":"))
    tmp.rename(out/(key+".json.gz"))

def main():
    mode,cpu,slot,workers=sys.argv[1:]
    os.sched_setaffinity(0,{int(cpu)})
    torch.set_num_threads(1)
    torch.set_num_interop_threads(1)
    v2_arms.load_pinned_alns()
    policy=scaled_policy()
    rows=json.loads((HERE/"panel.json").read_text())
    blocks=[(r,s) for s in SEEDS for r in rows]
    if mode.startswith("smoke"):
        blocks=[(r,SEEDS[0]) for r in rows[:3]]
    seconds=14 if mode.startswith("smoke") else 60
    out=HERE/mode
    for i,(row,seed) in enumerate(blocks):
        if i%int(workers)!=int(slot):
            continue
        for arm in random.Random(73400+i).sample(ARMS,len(ARMS)):
            key=f"{row['case']}_{seed}_{arm}"
            if (out/(key+".json.gz")).exists():
                continue
            value=solve(row,arm,seed,seconds,policy)
            save(out,key,value)
            print(key,value["U"],value["info"],flush=True)

if __name__=="__main__":
    main()
