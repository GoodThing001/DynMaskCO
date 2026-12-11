"""Execute the frozen-V1 / V2 comparison from the 56 original Solomon files."""
import argparse
from concurrent.futures import ThreadPoolExecutor
import json
import os
from pathlib import Path
from random import Random
import re
import subprocess
import sys
from time import perf_counter
from types import SimpleNamespace

from frozen_windows import HERE, PROJECT, configure

os.environ["JAX_PLATFORMS"]="cpu"
for var in ("OMP_NUM_THREADS","OPENBLAS_NUM_THREADS","MKL_NUM_THREADS","NUMEXPR_NUM_THREADS"):
    os.environ[var]="1"
sys.path.insert(0,str(PROJECT/"round166_athens"))
import numpy as np
from benchmark import load as road_kernel, read_day, run_arm, solve, trial, v2_arms
from native_size import ProjectionTask
import v1_native as frozen
from profit_core import fold_definition, load_config, load_original
from publication_model_v1 import EXTENSION_ROOT
sys.path.insert(0,str(EXTENSION_ROOT/"tools"))


SEED=74501
ARMS=("V1","V2","cached_ALNS","economic_OR-Tools")
OR_SITE="D:/AA_Py/A_Anaconda/envs/cc_ortools/Lib/site-packages"


def panel():
    cfg=load_config()
    fold=fold_definition(0)
    for path in sorted((EXTENSION_ROOT/cfg["dataset"]["root"]).glob("*.txt")):
        case=path.stem.lower()
        family=re.match(r"(rc|r|c)[12]",case)[0].upper()
        source=load_original(case,cfg)
        row=dict(case=case,source="Solomon",mother=family,N=100,config=cfg,nodes=source["nodes"],
                 geometry=source["geometry_sha256"],fold0_training=case in fold["train"],
                 fold0_validation=case in fold["validation"],
                 condition=dict(profile="main_Product1",minimum_quality=.8,value_multiplier=1,fleet_limit=100))
        yield row


def screen(task):
    return [dict(customer=i,reason=r.reason) for i in range(1,101) if not (r:=task.route((i,))).feasible]


def v1(row, ready, budget, *, qualify=False):
    started=perf_counter()
    task=ProjectionTask(row)
    first=trial.nearest(task)
    check=frozen.qualify(task,first,ready) if qualify else None
    scope=ready.access.Scope("round169-solomon-same-clock",frozenset({(0,"development",row["case"])}),
                             frozenset({"initialize","infer","search"}))
    runtime=SimpleNamespace(**(vars(ready)|{"scope":scope}))
    setup_s=perf_counter()-started
    result=frozen.run(task,first,SEED,budget-setup_s,runtime)
    offset=result["clock_start_perf_counter"]-started
    for event in result["history"]:
        event["elapsed_s"]+=offset
    result["history"]=[event for event in result["history"] if event["elapsed_s"]<=budget]
    result.update(initialization_before_native_s=setup_s, qualification=check,wall_s=perf_counter()-started,
                  terminal_U=result["history"][-1]["U"] if result["history"] else None)
    return result


def measure(row, arm, ready, library, or_reference, budget, qualification):
    if arm=="V1":
        return v1(row,ready,budget,qualify=qualification)
    if arm=="V2":
        if budget==60:
            return solve.run(row,"reuse",SEED,False,library)
        return trial.solve(row,"economic",SEED,budget,library,None)
    if arm=="cached_ALNS":
        task=ProjectionTask(row)
        km=np.asarray(task.ins["distance"])
        minutes=km/task.c["routing"]["speed_km_per_min"]
        raw=run_arm(dict(row,K=100,volume=[0.]*101),minutes,km,road_kernel(100),arm,SEED,budget,
                    recover_overflow=None)
        raw["terminal_U"]=raw["history"][-1]["U"] if raw["history"] else None
        return raw
    return or_reference.ortools_run(row,budget,seed=SEED,cold_on_warm_rejection=True)


def audit(task, history, cap):
    previous=-float("inf")
    time=0.
    discrepancy=0.
    for event in history:
        value=task.evaluate(event["routes"],audit=True)["net_benefit_U"]
        discrepancy=max(discrepancy,abs(value-event["U"]))
        if discrepancy>1e-6 or event["U"]<=previous or not time<=event["elapsed_s"]<=cap:
            raise ValueError(f"Unverifiable route, score or deadline for {task.row['case']}")
        previous=event["U"]
        time=event["elapsed_s"]
    return discrepancy


def worker(work,cpu,output,qualification):
    sys.path.append(OR_SITE)
    import ortools
    if ortools.__version__!="9.11.4210":
        raise ValueError("Use the registered OR-Tools 9.11.4210")
    budget=12. if qualification else 60.
    with solve.on_cpu(cpu):
        configure(frozen)
        library=solve.kernel(solve.binary(100),True)
        trial.sized_evaluator(100)
        trial.nearest_constructor(100)
        v2_arms.load_pinned_alns()
        or_reference=solve.load_module("solomon_full_ortools",PROJECT/"round165/or_economic/compare.py")
        ready=None
        for row in work:
            task=ProjectionTask(row)
            failures=screen(task)
            for order,arm in enumerate(Random(SEED+sum((j+1)*ord(ch) for j,ch in enumerate(row["case"]))).sample(ARMS,4)):
                path=output/f"{row['case']}_{arm}.json.gz"
                if path.exists():
                    continue
                if failures:
                    raw=dict(status="CERTIFIED_INFEASIBLE",history=[],terminal_U=None,failures=failures,wall_s=0.)
                else:
                    if arm=="V1" and ready is None:
                        ready=frozen._ready()
                    raw=measure(row,arm,ready,library,or_reference,budget,qualification)
                    raw["status"]="FEASIBLE" if raw["history"] else "NO_FEASIBLE_INCUMBENT"
                error=audit(task,raw["history"],budget)
                raw.update(case=row["case"],family=row["mother"],arm=arm,seed=SEED,cpu=cpu,order=order,
                           budget_s=budget,route_audit_error_U=error,ortools=ortools.__version__)
                trial.write_result(path,raw)
                print(row["case"],arm,raw["status"],raw.get("terminal_U"),flush=True)


def main():
    parser=argparse.ArgumentParser(description=__doc__)
    parser.add_argument("--cpus",type=int,nargs="+",default=[0,2,4,6])
    parser.add_argument("--lane",type=int)
    parser.add_argument("--qualification",action="store_true")
    args=parser.parse_args()
    rows=list(panel())
    Random(SEED).shuffle(rows)
    if args.qualification:
        output=HERE/"qualification"
        output.mkdir(exist_ok=True)
        worker([next(r for r in rows if r["case"]=="c105")],args.cpus[0],output,True)
    elif args.lane is not None:
        output=HERE/"full01"
        output.mkdir(exist_ok=True)
        worker(rows[args.lane::len(args.cpus)],args.cpus[args.lane],output,False)
    else:
        if set(p.name for p in (HERE/"qualification").glob("*.json.gz"))!={f"c105_{a}.json.gz" for a in ARMS}:
            raise ValueError("Finish the Windows four-method qualification before the full panel")
        def lane(i):
            subprocess.run([sys.executable,"-B","-X","utf8",__file__,"--lane",str(i),
                            "--cpus",*map(str,args.cpus)],check=True)
        with ThreadPoolExecutor(len(args.cpus)) as pool:
            list(pool.map(lane,range(len(args.cpus))))


if __name__=="__main__":
    main()
