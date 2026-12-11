"""Rerun the retained methods on the directed operating panels on the same server."""
import argparse
import ctypes
import gzip
import importlib.util
import json
import os
from pathlib import Path
import sys
from time import perf_counter
from types import SimpleNamespace
from unittest.mock import patch

import numpy as np

from external import Case, HERE, SEED


STUDY=HERE.parent
REFERENCES=STUDY/"round165_reference/main01"
ARMS=("MASKCO_V2","ALNS_cached","OR_Tools_economic")


def load(name,path):
    spec=importlib.util.spec_from_file_location(name,path)
    m=importlib.util.module_from_spec(spec)
    spec.loader.exec_module(m)
    return m


sys.path.insert(0,str(REFERENCES))
import trial
import v2_arms

baseline=load("original_road",STUDY/"round165_road/main01/run.py")
with patch.dict(sys.modules,{"run":baseline}):
    import cap_run as road
repair_module=load("strict_cached_alns",REFERENCES/"run.py")
VOLUME_M3=3.65

runtime = HERE/"road_runtime.py"
exec(compile(runtime.read_text(encoding="utf-8"),str(runtime),"exec"),globals())


def measure(row,arm,budget):
    v2_arms.load_pinned_alns()
    trial.sized_evaluator(row["N"])
    audit=Case(row,budget)
    minutes,km=audit.minutes,audit.km
    athens=row["group"]=="雅典四车"
    if athens:
        lib=kernel(HERE/"athens.so",True,True)
        lib.athens_size.argtypes=[ctypes.c_int]
        lib.athens_size.restype=None
        lib.athens_size(row["N"])
        task=lambda start: AthensTask(row,minutes,km,lib,start,budget)
    else:
        file=STUDY/f"round165_road/cap_main01/strict{row['N']}.so"
        lib=kernel(file,True,True)
        task=lambda start: road.LimitedRoadTask(row,minutes,lib,start,budget)

    def opening(t):
        first=road.nearest(t)
        if len(first)>row["K"]:
            first,_=road.consolidate(t,road.FleetOperators(t),first,t.started+min(15,budget))
        return first

    if arm=="OR_Tools_economic":
        oracle=load("previous_econ_or",STUDY/"final_external_20261210_attempt03/economic_or.py")
        result=oracle.ortools_run(row,budget,make_task=task,open_fleet=opening,
                                   volume_capacity=row.get("volume_limit_m3"),seed=SEED,cold_on_warm_rejection=True)
    elif athens:
        result=run_arm(row,minutes,km,lib,"V2" if arm=="MASKCO_V2" else "cached_ALNS",SEED,budget)
    elif arm=="MASKCO_V2":
        result=road.solve(row,minutes,lib,SEED,budget)
    else:
        with patch.dict(sys.modules,{"strong":repair_module}):
            result=baseline.solve(row,minutes,lib,SEED,"cached_ALNS",budget)
    last=-float("inf")
    final=None
    for h in result["history"]:
        final=audit.score(h["routes"],audit=True)
        if final is None or abs(h["U"]-final["net_benefit_U"])>1e-6 or h["U"]<=last or h["elapsed_s"]>budget:
            raise ValueError(f"Unverifiable route or cutoff: {row['case']} {arm}")
        last=h["U"]
    route={}
    if final:
        vehicles=final["used_vehicles"]
        duty=final["refrigeration_cost_U"]/audit.model.cold
        route=dict(vehicles=vehicles,km=final["distance_km"],drive_min=final["drive_min"],
                   waiting_min=max(0,duty-final["drive_min"]-float(audit.nodes[:,6].sum())),route_min=duty,
                   mean_load=float(audit.nodes[:,3].sum())/(vehicles*audit.mass_limit),
                   weighted_quality=1-final["quality_loss_value_U"]/audit.nominal,min_quality=final["minimum_quality"])
    result.update(case=row["case"],group=row["group"],N=row["N"],family=None,arm=arm,seed=SEED,
                  cpu=sorted(os.sched_getaffinity(0)),budget_s=budget,status="FEASIBLE" if final else "NO_FEASIBLE_INCUMBENT",
                  terminal_U=last if final else None,terminal_score=final,route_metrics=route)
    return result


def main():
    p=argparse.ArgumentParser(description=__doc__)
    p.add_argument("method",choices=ARMS)
    p.add_argument("case")
    p.add_argument("budget",type=float)
    p.add_argument("dest",type=Path)
    a=p.parse_args()
    row=next(r for r in json.loads((HERE/"panel.json").read_text(encoding="utf-8")) if r["case"]==a.case)
    result=measure(row,a.method,a.budget)
    with gzip.open(a.dest,"wt",encoding="utf-8") as f:
        json.dump(result,f,allow_nan=False)
    print(a.case,a.method,result["status"],result["terminal_U"],flush=True)


if __name__=="__main__":
    main()
