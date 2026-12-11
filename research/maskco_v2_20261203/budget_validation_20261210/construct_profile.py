"""Measure the stages of the geometric strict economic constructor."""
from functools import wraps
import json
import os
from pathlib import Path
import sys
from time import perf_counter

import numpy as np


HERE=Path(__file__).resolve().parent
ROOT=HERE.parent
sys.path.insert(0,str(ROOT/"round165_reference/main01"))
import trial
from construct import economic, price_slots
from native_size import ProjectionTask, specialize


def measure(row):
    n=row["N"]
    trial.sized_evaluator(n)
    before=perf_counter()
    task=ProjectionTask(row)
    distance=np.asarray(task.ins["distance"],dtype=np.float64)
    model_s=perf_counter()-before
    amounts=dict(slot_ranking_s=0.,strict_price_s=0.,route_check_and_economics_s=0.,state_update_s=0.)
    total_calls=valid_calls=0
    route=task.route
    @wraps(route)
    def counted(sequence):
        nonlocal total_calls,valid_calls
        started=perf_counter()
        r=route(sequence)
        amounts["route_check_and_economics_s"]+=perf_counter()-started
        total_calls+=1
        valid_calls+=int(r.feasible)
        return r
    def priced(*args):
        started=perf_counter()
        result=price_slots(*args)
        amounts["strict_price_s"]+=perf_counter()-started
        return result
    implementation=specialize(economic,[
        ("        slots = [", "        rank_started = perf_counter()\n        slots = ["),
        ("            learned_gain, best_route, best_result, best_slot, valid = price_slots(",
         "            amounts['slot_ranking_s'] += perf_counter()-rank_started\n            learned_gain, best_route, best_result, best_slot, valid = price_slots("),
        ("        elif probe:", "        else:\n            amounts['slot_ranking_s'] += perf_counter()-rank_started\n        if not slots and probe:"),
        ("        if best_route is None:", "        update_started = perf_counter()\n        if best_route is None:"),
        ("        visible[i] = True","        visible[i] = True\n        amounts['state_update_s'] += perf_counter()-update_started")],
        dict(economic.__globals__,price_slots=priced,amounts=amounts))
    task.route=counted
    start=perf_counter()
    routes,stats=implementation(task,distance)
    wall=perf_counter()-start
    task.route=route
    result=task.evaluate(routes,audit=True)
    return dict(case=row["case"],group=row["group"],cpu=list(os.sched_getaffinity(0)),N=n,setup_s=model_s,
                constructor_s=wall,**amounts,route_requests=total_calls,valid_requests=valid_calls,
                cache_info=route.cache_info()._asdict(),mean_route_length=n/len(routes),vehicles=len(routes),
                initial_U=result["net_benefit_U"],candidates=stats["candidates"])


def main():
    os.sched_setaffinity(0,{int(sys.argv[1])})
    cases=json.loads((ROOT/"all_panels_20261210/panel.json").read_text(encoding="utf-8"))
    xltw=sorted((r for r in cases if r["group"]=="XLTW" and r["N"]==1000),key=lambda r:r["case"])[:3]
    routific=[r for r in cases if r["group"]=="Routific几何" and r["N"]==1000]
    result=[]
    for a,b in zip(xltw,routific):
        for r in (a,b):
            result.append(measure(r))
    (HERE/"profile01.json").write_text(json.dumps(result,allow_nan=False),encoding="utf-8")


if __name__=="__main__":
    main()
