"""P0-2: reoptimize both methods under registered economic settings."""
from copy import deepcopy
from dataclasses import replace

from methods import bind,environment,geometry

CONFIGURATIONS = {
    "BASE": (1., 1., 1., None),
    "CD_080": (.8, 1., 1., None), "CD_120": (1.2, 1., 1., None),
    "CR_080": (1., .8, 1., None), "CR_120": (1., 1.2, 1., None),
    "CS_080": (1., 1., .8, None), "CS_120": (1., 1., 1.2, None),
    "K_SLOW": (1., 1., 1., "slow_Product3"), "K_FAST": (1., 1., 1., "fast_Product2"),
}


def adapt(raw,scenario):
    cd,cr,cs,profile=CONFIGURATIONS[scenario]
    config=deepcopy(raw["config"])
    condition=dict(raw["condition"])
    if profile:
        condition["profile"]=profile
    config["money"]["distance_U_per_km"]*=cd
    cold=config["money"]["refrigeration"]
    cold["cost_U_per_vehicle_min"]*=cr
    cold["coefficient_U_per_W_min"]*=cr
    return dict(raw,config=config,condition=condition),cs


def rescore(task,series,weight=1.):
    routes=tuple(tuple(route) for route in series)
    if any(not task.route(r).feasible for r in routes):
        return None
    score=task.evaluate(routes,audit=True)
    shift=(1-weight)*score["quality_loss_value_U"]
    return dict(score,net_benefit_U=score["net_benefit_U"]+shift,
                equivalent_loss_cost_U=score["equivalent_loss_cost_U"]-shift,
                quality_loss_value_U=score["quality_loss_value_U"]*weight,
                transport_cost_U=score["distance_km"]*task.c["money"]["distance_U_per_km"])


def run(row,cells,cpu,env):
    for cell in cells:
        current,weight=adapt(row,cell["scenario"])
        result=geometry(current,cell,cpu,env,weight)
        if result["routes"]:
            original=env.task_type(row)
            result["baseline_revalue"]=rescore(original,result["routes"])
        yield result


def qualify(rows,cpu):
    bind(cpu)
    env=environment()
    checked=[]
    for row,scenario in zip(rows,("CS_080","CS_120")):
        current,weight=adapt(row,scenario)
        for arm in ("MASKCO_V2","ALNS_cached"):
            cell=dict(case_id=row["case"],seed=75111,arm=arm,scenario=scenario,
                      experiment="qualification",cell_id=f"qualification/{row['case']}/{arm}",budget_s=12)
            result=geometry(current,cell,cpu,env,weight)
            if not result["routes"]:
                raise ValueError(f"No weighted qualification route for {arm}")
            audited=rescore(env.task_type(current),result["routes"],weight)
            if abs(result["terminal"]["net_benefit_U"]-audited["net_benefit_U"])>1e-7:
                raise ValueError("Weight did not reach the full scoring path")
            checked.append(dict(case=row["case"],scenario=scenario,arm=arm,U=audited["net_benefit_U"]))
    return checked
