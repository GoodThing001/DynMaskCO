"""Resolve the frozen geometric and operating-instance solver entry points."""
from dataclasses import replace
from functools import lru_cache
from pathlib import Path
import ctypes
import sys
from types import SimpleNamespace
from unittest.mock import patch

import numpy as np

from campaign import bind, module, runtime

HERE=Path(__file__).resolve().parent
ROOT=HERE.parents[1]
REF=ROOT/"round165_reference/main01"
PANEL=ROOT/"all_panels_20261210"


def environment():
    trial,_,task_type,specialize=runtime()
    budget=module("registered_budget_runner",ROOT/"budget_validation_20261210/run.py")
    import references
    import v2_arms
    torch=references.external.torch
    torch.set_num_threads(1)
    torch.set_num_interop_threads(1)
    v2_arms.load_pinned_alns()
    budget.install(trial,v2_arms)
    combined=module("frozen_v2_recipe",ROOT/"round165_combined/main01/recipe.py")
    strong=module("frozen_cached_alns",REF/"run.py")
    return SimpleNamespace(trial=trial,task_type=task_type,specialize=specialize,budget=budget,
                           combined=combined,strong=strong,ref=references,arms=v2_arms)


def strict_metrics(row, score):
    if score is None:
        return None
    return dict(score,transport_cost_U=score["distance_km"]*row["config"]["money"]["distance_U_per_km"])


def terminal(row,result,cell,cpu):
    history=result.get("history",[])
    end=result.get("terminal_score")
    if end and not result.get("terminal_routes") and history:
        routes=history[-1]["routes"]
    else:
        routes=result.get("terminal_routes")
    first_s=result.get("first_s")
    if first_s is None and history:
        first_s=history[0]["elapsed_s"]
    return dict(cell_id=cell["cell_id"],case=row["case"],case_id=cell["case_id"],N=row["N"],
                mother=row["mother"],group=row["group"],seed=int(cell["seed"]),arm=cell["arm"],
                scenario=cell["scenario"],experiment=cell["experiment"],cpu=cpu,budget_s=int(cell["budget_s"]),
                status=result.get("status","FEASIBLE" if end else "NO_FEASIBLE_INCUMBENT"),
                wall_s=result.get("wall_s"),first_s=first_s,last_s=history[-1]["elapsed_s"] if history else None,
                terminal=strict_metrics(row,end),routes=routes,search=result.get("search",{}),
                audit=result.get("audit",None))


def weighted_type(base, weight):
    class Weighted(base):
        def __init__(self,row):
            super().__init__(row)
            original_route=self.route
            self.physical=SimpleNamespace(ins=self.ins,model=self.model,route=original_route)

            @lru_cache(maxsize=30000)
            def route(sequence):
                result=original_route(sequence)
                if not result.feasible:
                    return result
                return replace(result,net_benefit=result.net_benefit+(1-weight)*result.quality_loss_value)
            self.route=route

        def evaluate(self,routes,*,audit=False):
            result=self._evaluate(self.physical,routes,audit=audit)
            change=(1-weight)*result["quality_loss_value_U"]
            return dict(result,net_benefit_U=result["net_benefit_U"]+change,
                        equivalent_loss_cost_U=result["equivalent_loss_cost_U"]-change,
                        quality_loss_value_U=result["quality_loss_value_U"]*weight)
    return Weighted


@lru_cache(maxsize=2)
def weighted_native(n):
    return ctypes.CDLL(str(HERE/f"objective{n}.so"))


def geometry(row,cell,cpu,env,weight=1.):
    budget=env.budget
    normal,fast=budget.kernel(row["N"])
    def evaluate(normal,fast):
        return budget.evaluate(row,cell["arm"],int(cell["seed"]),int(cell["budget_s"]),
                               normal,fast,env.combined,env.strong)
    if weight==1.:
        return terminal(row,evaluate(normal,fast),cell,cpu)
    trial,ref=env.trial,env.ref
    lib=weighted_native(row["N"])
    for target,source in ((lib.granular_reuse,fast),(lib.repair_exact_cached,normal.repair_exact_cached)):
        target.argtypes,target.restype=source.argtypes,source.restype

    def specialize_arg(fn):
        def call(nodes,distance,params,*args):
            return fn(nodes,distance,np.append(params,weight),*args)
        return call

    weighted=weighted_type(env.task_type,weight)
    cached=SimpleNamespace(repair_exact_cached=specialize_arg(lib.repair_exact_cached))
    with (patch.object(trial,"ProjectionTask",weighted),
          patch.dict(trial.solve.__globals__,{"ProjectionTask":weighted}),
          patch.object(ref,"ProjectionTask",weighted),
          patch.object(ref.external,"Task",weighted_type(ref.external.Task,weight))):
        raw=evaluate(cached,specialize_arg(lib.granular_reuse))
    out=terminal(row,raw,cell,cpu)
    if out["terminal"] is not None:
        m=out["terminal"]
        change=(1-weight)*m["quality_loss_value_U"]
        m["net_benefit_U"]+=change
        m["equivalent_loss_cost_U"]-=change
        m["quality_loss_value_U"]*=weight
        if abs(raw["terminal_U"]-m["net_benefit_U"])>1e-6:
            raise ValueError("Weighted ranking and strict endpoint disagree")
    return out


@lru_cache(maxsize=1)
def road_entry():
    sys.path.insert(0,str(PANEL))
    return module("frozen_directed_input",PANEL/"existing_road.py")


@lru_cache(maxsize=1)
def road_enhanced():
    return module("frozen_road_alns_plus",ROOT/"single_table_20261210/extend.py")


def operating(row,cell,cpu):
    road=road_entry()
    if cell["arm"]=="ALNS_plus":
        enhanced=road_enhanced()
        with patch.object(enhanced,"SEED",int(cell["seed"])):
            result=enhanced.run(row,"ALNS_plus",int(cell["budget_s"]))
    else:
        with patch.object(road,"SEED",int(cell["seed"])):
            result=road.measure(row,cell["arm"],int(cell["budget_s"]))
    return terminal(row,result,cell,cpu)


def evaluate(row,cell,cpu,env):
    return operating(row,cell,cpu) if row["case"].startswith("road_") else geometry(row,cell,cpu,env)


def qualification(rows,cpu):
    bind(cpu)
    env=environment()
    cases=[]
    for row in rows:
        for arm in ("MASKCO_V2","ALNS_cached"):
            case=dict(case_id=row["case"],arm=arm,seed=75161,budget_s=12,
                      scenario="BASE",experiment="qualification",cell_id=f"qualification/{row['case']}/{arm}")
            result=evaluate(row,case,cpu,env)
            if result["terminal"] is None:
                raise ValueError(f"Qualification returned no lawful incumbent: {row['case']}/{arm}")
            cases.append(dict(case=row["case"],arm=arm,U=result["terminal"]["net_benefit_U"]))
    return cases
