"""Paired road-network tests on nine original operating days, with fixed wall time."""
import argparse
import json
import os
from pathlib import Path
from random import Random
import subprocess
import sys
from concurrent.futures import ThreadPoolExecutor
from time import perf_counter
from unittest.mock import patch

for name in ("OMP_NUM_THREADS","OPENBLAS_NUM_THREADS","MKL_NUM_THREADS","NUMEXPR_NUM_THREADS"):
    os.environ[name]="1"
import numpy as np

from data import HERE,PREVIOUS,VOLUME_M3,read_day,row_for
from kernel import load,solve
import v2_arms

road=solve.road_method
trial=solve.trial
repair_module=solve.load_module("athens_cached_repair",PREVIOUS/"strong_reference/run.py")
ARMS=("V2","cached_ALNS")
OUT=HERE/"paired01"


class AthensTask(road.LimitedRoadTask):
    def __init__(self,row,minutes,km,lib,start,seconds):
        super().__init__(row,minutes,lib,start,seconds,road_km=km)
        self.ins["nodes"]=self.nodes
        self.volumes=np.asarray(row["volume"])
        self.volume_limit=row.get("volume_limit_m3",VOLUME_M3)
        self.native_inputs=np.ascontiguousarray(np.concatenate(
            (self.distance.ravel(),self.geometry.ravel(),[self.volume_limit],self.volumes[1:])))

    def full_route(self,sequence):
        if sum(self.volumes[i] for i in sequence)>self.volume_limit+1.e-7:
            raise ValueError("Complete fleet exceeds the refrigerated van volume")
        return super().full_route(sequence)


def run_arm(row,minutes,km,lib,arm,seed,seconds,*,recover_overflow=road.recover_vehicle_limit):
    start=perf_counter()
    task=AthensTask(row,minutes,km,lib,start,seconds)
    operators=road.FleetOperators(task)
    nearest=road.nearest(task)
    openings=[("nearest",nearest)]
    if arm=="V2":
        econ,_=trial.economic(task,task.distance)
        openings.append(("economic",econ))
    ranked=[]
    for method,fleet in openings:
        u=task.evaluate(fleet,audit=True)["net_benefit_U"]
        ranked.append((method,fleet,u))
    legal=[x for x in ranked if len(x[1])<=row["K"]]
    method,first,_=max(legal,key=lambda x:x[2]) if legal else min(ranked,key=lambda x:(len(x[1]),-x[2]))
    tries=0
    if len(first)>row["K"]:
        first,tries=road.consolidate(task,operators,first,start+min(15,seconds))
    recovery_attempts=0
    if arm=="V2" and len(first)>row["K"] and recover_overflow is not None:
        first,recovery_attempts=recover_overflow(task,operators,first,start+seconds,seed)
    u=task.evaluate(first,audit=True)["net_benefit_U"]
    opened=perf_counter()-start
    search={}
    if opened<seconds and arm=="V2" and len(first)<=row["K"]:
        task.search_active=True
        history=[dict(routes=first,U=u,elapsed_s=opened)]
        search=trial.improve(task,task.distance,operators,history,seed,start,seconds)
    elif opened<seconds and arm=="cached_ALNS":
        # A failed capped insertion discards the proposal via the existing ALNS fallback.
        # An over-limit opening can search through complete intermediate fleets.
        adapter=operators if len(first)<=row["K"] else road.baseline.Operators(task)
        cached=repair_module.ExactRepair(adapter)
        task.initial_fleet=first
        api=v2_arms.core.staged.jit_alns.profit_search
        with patch.object(api,"repair",cached):
            run=v2_arms.run(task,first,seed,seconds,"alns60",None,started=start)
        search=dict(iterations=run["telemetry"]["alns_iterations"],repairs=cached.calls,prices=cached.prices)
    return dict(case=row["case"],N=row["N"],K=row["K"],arm=arm,seed=seed,budget_s=seconds,
                wall_s=perf_counter()-start,openings=[dict(name=m,vehicles=len(f),U=u) for m,f,u in ranked],
                start_selected=method,start_s=opened,start_U=u,start_vehicles=len(first),consolidate_tries=tries,
                history=task.accepted,least_vehicles=task.least,recovery_attempts=recovery_attempts,search=search)


def blocks():
    work=[]
    for traffic,k,seeds in (("mostlikely",6,(74201,74202)),("mostlikely",4,(74201,)),
                            ("mostlikely",8,(74201,)),("pessimistic",6,(74201,))):
        for seed in seeds:
            days=list(range(1,10))
            Random(211*k+seed+len(traffic)).shuffle(days)
            work.extend((d,k,traffic,seed) for d in days)
    return work


def lane(args):
    cpu,work,output,seconds,original_v2=args
    v2_arms.load_pinned_alns()
    with solve.on_cpu(cpu):
        for day,k,traffic,seed in work:
            orders,data=read_day(day)
            row=row_for(day,k,orders)
            lib=load(row["N"])
            trial.sized_evaluator(row["N"])
            arms=Random(seed+day*211+k*43+len(traffic)).sample(list(ARMS),2)
            for index,arm in enumerate(arms):
                path=output/f"d{day}_{traffic}_k{k}_{seed}_{arm}.json.gz"
                if path.exists():
                    continue
                repair=None if original_v2 else road.recover_vehicle_limit
                result=run_arm(row,data[traffic],data["distance_matrix"],lib,arm,seed,seconds,recover_overflow=repair)
                result.update(day=day,traffic=traffic,cpu=cpu,order=index)
                trial.write_result(path,result)
                last=result["history"][-1] if result["history"] else None
                print(path.stem,round(last["U"],3) if last else "NO_FEASIBLE",flush=True)


if __name__=="__main__":
    parser=argparse.ArgumentParser(description=__doc__)
    parser.add_argument("--check",action="store_true")
    parser.add_argument("--cpus",type=int,nargs="+",default=[0,2,4])
    parser.add_argument("--lane",type=int)
    parser.add_argument("--output",type=Path)
    parser.add_argument("--original-v2",action="store_true",help="Reproduce the round 166 V2 before overflow recovery")
    args=parser.parse_args()
    base=HERE if args.original_v2 else HERE.parent/"round167_fleet_repair"
    output=args.output or (base/"qualification" if args.check else (OUT if args.original_v2 else base/"traffic_panel"))
    output.mkdir(parents=True,exist_ok=True)
    work=[(1,6,"mostlikely",74200)] if args.check else blocks()
    if args.check:
        lane((args.cpus[0],work,output,2.5,args.original_v2))
    elif args.lane is not None:
        lane((args.cpus[args.lane],work[args.lane::len(args.cpus)],output,60.,args.original_v2))
    else:
        def execute(index):
            subprocess.run([sys.executable,"-B","-X","utf8",__file__,"--lane",str(index),
                            "--cpus",*map(str,args.cpus),"--output",str(output),
                            *(["--original-v2"] if args.original_v2 else [])],check=True)
        with ThreadPoolExecutor(len(args.cpus)) as pool:
            list(pool.map(execute,range(len(args.cpus))))
