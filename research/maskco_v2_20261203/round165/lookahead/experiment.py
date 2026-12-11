"""Fit and evaluate eight-customer continuation value on open 500-customer mothers."""
import argparse
import gzip
import json
import os
from pathlib import Path
import sys
from time import perf_counter
from unittest.mock import patch

HERE=Path(__file__).resolve().parent
V2=HERE.parents[1]
ROOT=V2.parents[1]
os.environ.update(JAX_PLATFORMS="cpu",OMP_NUM_THREADS="1",OPENBLAS_NUM_THREADS="1",MKL_NUM_THREADS="1")
sys.path[:0]=list(map(str,(V2/"round163",V2/"round153",V2/"round142",HERE.parent/"insertion",
                            HERE.parent/"selection",ROOT/"C-VRP_Cold-chainVehicleRoutingProblem/scripts/static_profit",
                            ROOT/"MASKCO_code")))
import numpy as np
import pandas as pd
from native_size import ProjectionTask
from head import predict
from rollout import Constructor
from prior import load_model
from experiment_scope import Scope,restricted_scope


def panel():
    return [r for r in json.loads((V2/"external_scale01/panel.json").read_text()) if r["N"]==500]


def run_row(row,arm,model=None,params=None):
    task=ProjectionTask(row)
    case=row["case"]
    local=Scope("round165-construction-horizon",frozenset({(0,"development",case)}),frozenset({"initialize","infer"}))
    with restricted_scope(local):
        tick=perf_counter()
        solver=Constructor(task,np.asarray(task.ins["distance"]),arm,model,params)
        routes=solver.build()
        wall=perf_counter()-tick
    score=ProjectionTask(row).evaluate(routes,audit=True)
    rec=dict(case=case,mother=row["mother"],source=row["source"],arm=arm,U=score["net_benefit_U"],
             wall_s=wall,prices=solver.prices,counterfactual_prices=solver.counter_prices,
             decisions=solver.decisions,changed=solver.switched)
    return solver,routes,rec


def collect():
    folder=HERE/"labels"
    folder.mkdir(exist_ok=True)
    model=load_model()
    for row in panel():
        case=row["case"]
        solver,routes,rec=run_row(row,"collect",model)
        with gzip.open(HERE.parent/"insertion/construct01"/f"{case}_analytic.json.gz","rt") as f:
            prior=json.load(f)
        if prior["routes"]!=list(map(list,routes)) or abs(prior["U"]-rec["U"])>1e-6:
            raise ValueError(f"Teacher changed the greedy prefix on {case}")
        step,scale,gap,truth,x=zip(*solver.labels)
        np.savez_compressed(folder/f"{case}.npz",step=step,scale=scale,gap=gap,truth=truth,x=x)
        print(case,len(step),rec["counterfactual_prices"],flush=True)


def train(data,k,positive_value=False):
    from sklearn.neural_network import MLPRegressor
    rng=np.random.default_rng(74055)
    count=max(len(x["truth"]) for x in data)
    xs,ys=[],[]
    for d in data:
        idx=rng.choice(len(d["truth"]),count,replace=len(d["truth"])<count)
        xs.append(d["x"][idx,:k])
        targets=(d["truth"][idx] if positive_value else d["truth"][idx]-d["gap"][idx])/d["scale"][idx]
        ys.append(np.clip(targets,0 if positive_value else -10,10))
    x,y=np.concatenate(xs),np.concatenate(ys)
    mean,sd=x.mean(axis=0),x.std(axis=0)
    sd=np.where(sd<1e-7,1.,sd)
    z=np.clip((x-mean)/sd,-8,8)
    model=MLPRegressor(hidden_layer_sizes=(16,),activation="tanh",solver="adam",alpha=.01,
                       learning_rate_init=.002,batch_size=64,max_iter=60,n_iter_no_change=61,random_state=74055)
    model.fit(z,y)
    params=dict(mean=mean,scale=sd,W=model.coefs_[0],h=model.intercepts_[0],v=model.coefs_[1],b=model.intercepts_[1])
    if not np.allclose(predict(x,params),model.predict(z),atol=1e-8):
        raise ValueError("Exported continuation value differs from fit")
    return params


def fit():
    out=HERE/"models"
    out.mkdir(exist_ok=True)
    data={f.stem:dict(np.load(f)) for f in (HERE/"labels").glob("*.npz")}
    rows=[]
    for case in [*data,"full"]:
        train_cases=[d for c,d in data.items() if c!=case]
        for arm,k in (("economic",33),("heat",41)):
            params=train(train_cases,k)
            np.savez_compressed(out/f"{case}_{arm}.npz",**params)
            if case in data:
                d=data[case]
                second=d["gap"]+d["scale"]*predict(d["x"],params)>1e-7
                rows.append(dict(case=case,arm=arm,n=len(second),true_second=(d["truth"]>1e-7).mean(),
                                 selected_second=second.mean(),realized_U=(second*d["truth"]).mean(),
                                 oracle_U=np.maximum(0,d["truth"]).mean()))
    pd.DataFrame(rows).to_csv(out/"out_of_fold.csv",index=False)


def evaluate():
    out=HERE/"construct01"
    out.mkdir(exist_ok=True)
    model=load_model()
    records=[]
    for row in panel():
        case=row["case"]
        for arm in ("greedy","oracle","economic","heat"):
            params=dict(np.load(HERE/"models"/f"{case}_{arm}.npz")) if arm in ("economic","heat") else None
            solver,routes,rec=run_row(row,arm,model if arm=="heat" else None,params)
            records.append(rec)
            with gzip.open(out/f"{case}_{arm}.json.gz","wt") as f:
                json.dump(dict(**rec,routes=routes),f)
            print(case,arm,round(rec["U"],2),rec["changed"],flush=True)
    a=pd.DataFrame(records)
    a.to_csv(out/"endpoints.csv",index=False)
    old=pd.read_csv(HERE.parent/"insertion/construct01/endpoints.csv")
    base=old[old.arm=="distance"]
    tab=pd.concat([a,base],ignore_index=True).pivot(index=["source","mother"],columns="arm",values="U")
    selected=[]
    effects=[]
    for arm in ("oracle","economic","heat"):
        passed=True
        for ref in (("distance","greedy","economic") if arm=="heat" else ("distance","greedy")):
            diff=tab[arm]-tab[ref]
            strata=diff.groupby("source").mean().to_dict()
            wins=int((diff>.01).sum())
            effects.append(dict(arm=arm,ref=ref,delta=diff.mean(),wins=wins,**strata))
            passed &= min(strata.values())>0 and wins>=5
        if passed and arm!="oracle":
            selected.append(arm)
    (out/"decision.json").write_text(json.dumps(dict(selected=selected,effects=effects),indent=2))
    print("selected",selected)


if __name__=="__main__":
    import psutil
    import v1_native
    p=argparse.ArgumentParser()
    p.add_argument("mode",choices=("collect","fit","evaluate"))
    args=p.parse_args()
    process=psutil.Process()
    process.cpu_affinity([process.cpu_affinity()[0]])
    source=ROOT/"research/paper_preparation_20261023/bottleneck_plan/maskco_masked_reconstruction_20261118/inference_inputs"
    with patch.object(v1_native,"ASSETS",source):
        {"collect":collect,"fit":fit,"evaluate":evaluate}[args.mode]()
