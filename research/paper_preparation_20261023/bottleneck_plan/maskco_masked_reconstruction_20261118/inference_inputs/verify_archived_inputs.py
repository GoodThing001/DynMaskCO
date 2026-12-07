"""Compare input bytes on adjudicated routes and time host-side input assembly only."""
import hashlib
import json
import os
from pathlib import Path
import platform
from statistics import median
import sys
import time

import numpy as np

HERE=Path(__file__).resolve().parent
SERVER=sys.argv[1:]==["--server-archive"]
if SERVER:
    sys.path.insert(0,str(HERE.parent))
    from train import FROZEN
    sys.path.insert(0,str(FROZEN))
else:
    ROOT=next(p for p in HERE.parents if (p/"CC_Compare/configs/methods.json").exists())
    sys.path.insert(0,str(ROOT/"C-VRP_Cold-chainVehicleRoutingProblem/scripts/static_profit"))
from profit_core import partial_batch
from publication_model_v1_strict import PublicationModel,load_config
from base_inputs import BaseInferenceInputs


def read(path):
    return json.loads(path.read_text(encoding="utf8"))


class ArchivedTask:
    def __init__(self,ins,solutions):
        self.ins=ins
        self.model=PublicationModel(ins,load_config(),"main_Product1",.8)
        self.scores=solutions
        self.calls=0

    def evaluate(self,routes):
        self.calls+=1
        return self.scores[tuple(tuple(r) for r in routes)]


def replay():
    first=HERE.parent if SERVER else HERE.parent/"run01"
    source=first if SERVER else HERE.parents[1]/"current_state_economic_plan_20261117/B"
    dev=read(first/"development.json")["derived_instances"]
    cells=first/"A/cells" if SERVER else first/"recovered/A/cells"
    archived=[read(p) for p in cells.glob("*.json")]
    if len(archived)!=66:raise ValueError("Complete screen required")
    blocks=[]
    for case in sorted(dev,key=lambda n:int(n.split("_")[1][1:])):
        raw=(source/dev[case]["file"]).read_bytes()
        if hashlib.sha256(raw).hexdigest()!=dev[case]["sha256"]:raise ValueError("Different geometry input")
        rows=sorted((x for x in archived if x["case"]==case),key=lambda x:(x["seed"],x["arm"]))
        if len(rows)!=6 or not all(x["endpoint_audit"]["independently_audited"] for x in rows):
            raise ValueError("All six audited endpoints required")
        solutions=[tuple(tuple(r) for r in x["routes"]) for x in rows]
        task=ArchivedTask(dict(name=case,nodes=json.loads(raw)["nodes"]),dict(zip(solutions,(x["endpoint_audit"] for x in rows))))
        masks=[]
        for row in rows:
            rng=np.random.default_rng(row["seed"])
            masks.append([tuple(map(int,rng.choice(np.arange(1,101),10,replace=False))) for _ in range(32)])
        blocks.append((task,solutions,masks))
    return blocks


def verify(blocks):
    checked=0; fields=("features","adjacency","timestep")
    for task,routes,masks in blocks:
        cached=BaseInferenceInputs(task)
        for j,state in enumerate(routes):
            extras=[tuple(range(1,k+1)) for k in (1,5,20,100)]
            for mask in masks[j]+extras:
                before=task.calls
                ref,_=partial_batch(task,state,mask,"maskco_base")
                fast=cached.build(state,mask)
                for key in fields:
                    if fast[key].dtype!=ref[key].dtype or fast[key].shape!=ref[key].shape or fast[key].tobytes()!=ref[key].tobytes():
                        raise ValueError("Prediction input changed: "+key)
                if task.calls-before!=2:raise ValueError("Endpoint validation call count differs")
                checked+=1
    return checked


def bench(blocks,cadence,mode):
    tic=time.perf_counter();cpu=time.process_time()
    count=0
    for task,routes,masks in blocks:
        cached=BaseInferenceInputs(task)
        sequence=([(j,k) for j in range(6) for k in range(32)] if cadence=="32_masks_per_incumbent" else
                  [(j,k) for k in range(32) for j in range(6)])
        for j,k in sequence:
            if mode=="original":partial_batch(task,routes[j],masks[j][k],"maskco_base")
            else:cached.build(routes[j],masks[j][k])
            count+=1
    return dict(calls=count,wall_s=time.perf_counter()-tic,cpu_s=time.process_time()-cpu)


def main():
    blocks=replay()
    tests=verify(blocks)
    measurements={}
    for cadence in ("32_masks_per_incumbent","rotate_six_archived_endpoints"):
        results={k:[] for k in ("original","inference_only")}
        for index in range(6):
            for mode in (("original","inference_only") if index%2==0 else ("inference_only","original")):
                results[mode].append(bench(blocks,cadence,mode))
        med={mode:median(x["cpu_s"]/x["calls"] for x in runs)*1000 for mode,runs in results.items()}
        measurements[cadence]=dict(samples=results,median_cpu_ms_per_call=med,
                                    saved_ms_per_call=med["original"]-med["inference_only"])
    output=dict(status="PASS_ARCHIVED_INPUT_EQUIVALENCE",host=platform.system(),python=sys.version.split()[0],
                affinity=sorted(os.sched_getaffinity(0)) if hasattr(os,"sched_getaffinity") else None,
                geometries=len(blocks),archived_endpoints=66,checked_conditions=tests,
                fields=["features","adjacency","timestep"],bitwise_equal=True,cpu_measurements=measurements,
                real_route_evaluations=0,model_forwards=0,timed_solves=0,
                scope="CPU input construction with lookup of already audited route scores; no GPU or solver speed claim")
    filename="server_input_results.json" if SERVER else "archived_input_results.json"
    (HERE/filename).write_text(json.dumps(output,indent=2),encoding="utf8")
    print(json.dumps(dict(cases=tests,medians={k:v["median_cpu_ms_per_call"] for k,v in measurements.items()})))


if __name__=="__main__":
    main()

