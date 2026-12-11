"""Compare all existing road-capable economic solvers on the original road cases."""
import argparse
from concurrent.futures import ThreadPoolExecutor
import json
from pathlib import Path
from random import Random
import subprocess
import sys
from time import perf_counter


HERE = Path(__file__).resolve().parent
V2 = HERE.parent
PREVIOUS = V2/"round165"
REGISTRY = PREVIOUS/"road/panel.json"
SEED = 74701
ARMS = ("MASKCO_V2", "ALNS_cached", "OR_Tools_economic")


def cases():
    route_rows = json.loads(REGISTRY.read_text(encoding="utf-8"))
    todo = [("athens",d) for d in range(1,10)] + [("road",i) for i in range(len(route_rows))]
    Random(SEED).shuffle(todo)
    return todo


def compare(typ,index,output,cap):
    sys.path.insert(0,str(V2/"round166_athens"))
    sys.path.append("D:/AA_Py/A_Anaconda/envs/cc_ortools/Lib/site-packages")
    from benchmark import solve
    import psutil

    with solve.on_cpu(psutil.Process().cpu_affinity()[0]):
        compare_on_core(typ,index,output,cap)


def compare_on_core(typ,index,output,cap):
    from benchmark import AthensTask, load, read_day, road, row_for, run_arm, solve, trial, v2_arms
    import numpy as np

    v2_arms.load_pinned_alns()
    reference = solve.load_module("final_road_or",PREVIOUS/"or_economic/compare.py")
    if typ=="athens":
        orders,matrix=read_day(index)
        row=row_for(index,4,orders)
        minutes,km=matrix["mostlikely"],matrix["distance_matrix"]
        lib=load(row["N"])
        group="雅典四车"
        task=lambda start: AthensTask(row,minutes,km,lib,start,cap)
    else:
        row=json.loads(REGISTRY.read_text(encoding="utf-8"))[index]
        row["condition"]["fleet_limit"]=row["K"]
        n=row["N"]
        with np.load(PREVIOUS/"road/minutes.npz") as matrices:
            minutes=matrices[row["case"]]
        lib=solve.kernel(solve.binary(n,road=True),True,road=True)
        group="Routific道路限车"
        task=lambda start: road.LimitedRoadTask(row,minutes,lib,start,cap)
    trial.sized_evaluator(row["N"])
    key="road_"+row["case"]

    def opening(t):
        fleet=road.nearest(t)
        if len(fleet)>row["K"]:
            fleet,_=road.consolidate(t,road.FleetOperators(t),fleet,t.started+min(15,cap))
        return fleet

    for arm in Random(SEED+index).sample(ARMS,len(ARMS)):
        if arm=="OR_Tools_economic":
            result=reference.ortools_run(row,cap,make_task=task,open_fleet=opening,
                                         volume_capacity=row.get("volume_limit_m3",3.65) if typ=="athens" else None,
                                         seed=SEED,cold_on_warm_rejection=True)
        elif typ=="athens":
            result=run_arm(row,minutes,km,lib,"V2" if arm=="MASKCO_V2" else "cached_ALNS",SEED,cap)
        elif arm=="MASKCO_V2":
            result=road.solve(row,minutes,lib,SEED,cap)
        else:
            import importlib
            from unittest.mock import patch
            strong=solve.load_module("final_road_cached",PREVIOUS/"strong_reference/run.py")
            baseline=importlib.import_module("run")
            with patch.dict(sys.modules,{"strong":strong}):
                result=baseline.solve(row,minutes,lib,SEED,"cached_ALNS",cap)

        h=result["history"]
        checker=task(perf_counter()-cap-1)
        audit=None
        last_time,last_value=-1,-float("inf")
        for event in h:
            if len(event["routes"])>row["K"] or not last_time<=event["elapsed_s"]<=cap:
                raise ValueError(f"Unverifiable cap or clock in {key}, {arm}")
            audit=checker.evaluate(event["routes"],audit=True)
            if abs(audit["net_benefit_U"]-event["U"])>1e-6 or not event["U"]>last_value:
                raise ValueError(f"Unverifiable candidate score in {key}, {arm}")
            last_time,last_value=event["elapsed_s"],event["U"]
        metrics={}
        if h:
            rr=[checker.full(tuple(route)) for route in h[-1]["routes"]]
            score=audit
            metrics=dict(km=score["distance_km"],vehicles=score["used_vehicles"],
                         drive_min=sum(r[2] for r in rr),min_quality=score["minimum_quality"],
                         route_min=score["refrigeration_cost_U"]/checker.model.cold,
                         mean_load=sum(n[3] for n in row["nodes"])/(len(rr)*row["config"]["routing"]["capacity_kg"]))
        result.update(case=key,group=group,family=None,N=row["N"],arm=arm,seed=SEED,budget_s=cap,
                      status="FEASIBLE" if h else "NO_FEASIBLE_INCUMBENT", terminal_U=h[-1]["U"] if h else None,
                      terminal_score=audit,route_metrics=metrics)
        trial.write_result(output/f"{key}_{arm}.json.gz",result)
        print(key,arm,result["status"],result["terminal_U"],flush=True)


def main():
    p=argparse.ArgumentParser(description=__doc__)
    p.add_argument("mode", choices=("qualification","road60"))
    p.add_argument("--lane",type=int)
    a=p.parse_args()
    output=HERE/f"operating_{a.mode}"
    work=[("athens",9),("road",0)] if a.mode=="qualification" else cases()
    cpus=(2,4)
    if a.lane is not None:
        import psutil
        psutil.Process().cpu_affinity([cpus[a.lane]])
        for typ,index in work[a.lane::len(cpus)]:
            compare(typ,index,output,6 if a.mode=="qualification" else 60)
        return
    output.mkdir()
    def launch(lane):
        with (output/f"lane{lane}.log").open("x",encoding="utf-8") as f:
            return subprocess.run([sys.executable,"-X","utf8","-B",__file__,a.mode,"--lane",str(lane)],
                                  stdout=f,stderr=subprocess.STDOUT).returncode
    with ThreadPoolExecutor(max_workers=len(cpus)) as executor:
        status=list(executor.map(launch,range(len(cpus))))
    r=dict(expected=len(work)*len(ARMS),completed=len(list(output.glob("*.json.gz"))),status=status)
    (output/"receipt.json").write_text(json.dumps(r,indent=2))
    print(r,flush=True)
    raise SystemExit(1 if any(status) or r["completed"]!=r["expected"] else 0)


if __name__=="__main__":
    main()
