"""Audit the 56 cold-chain originals and run one timed comparison in each family."""
import argparse
import gzip
import json
from pathlib import Path
from random import Random
import re
import sys

import numpy as np
from exact_panel import HERE, PREVIOUS, load_config, load_original, solve, trial, ProjectionTask, ATHENS
from benchmark import load as load_road, run_arm
from publication_model_v1 import EXTENSION_ROOT
import v2_arms


def eligible():
    config = load_config()
    cases = []
    screen = []
    for path in sorted((EXTENSION_ROOT / config["dataset"]["root"]).glob("*.txt")):
        name = path.stem.lower()
        family = re.match(r"(rc|r|c)[12]", name).group().upper()
        origin = load_original(name, config)
        row = dict(case=name, source="Solomon", mother=family, N=100, config=config, nodes=origin["nodes"],
                   condition=dict(profile="main_Product1", minimum_quality=.8, value_multiplier=1, fleet_limit=100))
        task = ProjectionTask(row)
        bad = [(i, r.reason) for i in range(1,101) if not (r := task.route((i,))).feasible]
        screen.append(dict(case=name, family=family, singleton_failures=bad))
        if not bad and family not in {p["mother"] for p in cases}:
            cases.append(row)
    return cases,screen


def run(index,cpu,ortools_site):
    sys.path.append(ortools_site)
    cases,_=eligible()
    row=cases[index]
    library=solve.kernel(solve.binary(100),True)
    trial.sized_evaluator(100)
    trial.nearest_constructor(100)
    v2_arms.load_pinned_alns()
    ort=solve.load_module("full_loss_ortools", PREVIOUS/"or_economic/compare.py")
    output=HERE/"cold180_development"
    output.mkdir(exist_ok=True)
    seed=74411
    with solve.on_cpu(cpu):
        for order,arm in enumerate(Random(seed+index).sample(["V2","cached_ALNS","economic_OR-Tools"],3)):
            dest=output/f"{row['case']}_{arm}.json.gz"
            if dest.exists():
                continue
            if arm=="V2":
                result=solve.run(row,"reuse",seed,False,library)
            elif arm=="cached_ALNS":
                task=ProjectionTask(row)
                km=np.asarray(task.ins["distance"])
                minutes=km / task.c["routing"]["speed_km_per_min"]
                result=run_arm(dict(row,K=100,volume=[0.]*101),minutes,km,load_road(100),arm,seed,60.,
                               recover_overflow=None)
                result["terminal_U"]=result["history"][-1]["U"] if result["history"] else None
            else:
                result=ort.ortools_run(row,60.)
            result.update(case=row["case"],family=row["mother"],arm=arm,seed=seed,cpu=cpu,order=order)
            trial.write_result(dest,result)
            print(row["case"],arm,result.get("terminal_U",result.get("U")),flush=True)


if __name__=="__main__":
    parser=argparse.ArgumentParser(description=__doc__)
    parser.add_argument("--index",type=int)
    parser.add_argument("--cpu",type=int)
    parser.add_argument("--ortools-site",default="D:/AA_Py/A_Anaconda/envs/cc_ortools/Lib/site-packages")
    args=parser.parse_args()
    if args.index is None:
        cases,screen=eligible()
        (HERE/"solomon_screen.json").write_text(json.dumps(screen,indent=2),encoding="utf-8")
        print(len(screen),sum(bool(x["singleton_failures"]) for x in screen),[x["case"] for x in cases])
    else:
        run(args.index,args.cpu,args.ortools_site)
