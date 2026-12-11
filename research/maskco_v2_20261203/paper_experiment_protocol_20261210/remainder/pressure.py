"""P1-2: one-factor constraints with source-feasibility certificates."""
from copy import deepcopy
from functools import lru_cache

from methods import bind,environment,geometry


def variant(row,scenario):
    if scenario=="BASE":
        return row
    factor,tier=scenario.split("_")
    ratio=1.10 if tier=="WIDE" else .90
    if factor=="TW":
        nodes=[row["nodes"][0]]+[[*v[:5],v[4]+ratio*(v[5]-v[4]),v[6]] for v in row["nodes"][1:]]
        return dict(row,nodes=nodes)
    if factor=="CAP":
        config=deepcopy(row["config"])
        config["routing"]["capacity_kg"]*=ratio
        return dict(row,config=config)
    return dict(row,condition=dict(row["condition"],minimum_quality=.75 if tier=="WIDE" else .85))


def certificate(row, env):
    if row["K"] < row["N"]:
        raise ValueError("Singleton witnesses require the registered unlimited geometric fleet")
    task=env.task_type(row)
    invalid=[]
    for i in range(1,row["N"]+1):
        route=task.route((i,))
        if not route.feasible:
            invalid.append(dict(customer=i,reason=route.reason))
    return invalid


def run(row,cells,cpu,env):
    records={}
    for cell in cells:
        name=cell["scenario"]
        if name not in records:
            fitted=variant(row,name)
            records[name]=fitted,certificate(fitted,env)
        fitted,invalid=records[name]
        if invalid:
            # A direct singleton under the Euclidean metric has the minimum
            # required capacity, travel and transport age for this customer.
            yield dict(cell_id=cell["cell_id"],case=row["case"],case_id=cell["case_id"],N=row["N"],
                       mother=row["mother"],group=row["group"],seed=int(cell["seed"]),arm=cell["arm"],
                       scenario=name,experiment=cell["experiment"],budget_s=60,cpu=cpu,
                       status="PROVED_INFEASIBLE",terminal=None,routes=None,
                       admission=dict(witness="INVALID_MANDATORY_SINGLETON",customers=invalid))
        else:
            yield dict(geometry(fitted,cell,cpu,env), admission=dict(witness="STRICT_SINGLETON_COVER"))


def qualify(rows,cpu):
    bind(cpu)
    env=environment()
    verified=[]
    for raw,name in zip(rows,("CAP_TIGHT","Q_TIGHT")):
        row=variant(raw,name)
        missing=certificate(row,env)
        if missing:
            verified.append(dict(case=row["case"],scenario=name,certificate=missing))
            continue
        for arm in ("MASKCO_V2","ALNS_cached"):
            cell=dict(case_id=row["case"],arm=arm,seed=75151,budget_s=12,scenario=name,
                      experiment="qualification",cell_id=f"qualification/{row['case']}/{arm}")
            r=geometry(row,cell,cpu,env)
            if r["terminal"] is None:
                raise ValueError("Pressure qualification failed to return a lawful endpoint")
            verified.append(dict(case=row["case"],scenario=name,arm=arm,U=r["terminal"]["net_benefit_U"]))
    return verified
