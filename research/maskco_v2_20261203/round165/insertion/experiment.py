"""Train a gap-value neural head by held-out mother and evaluate its own construction."""
import argparse
from contextlib import nullcontext
import csv
import gzip
import json
import os
from pathlib import Path
import sys
from time import perf_counter

HERE=Path(__file__).resolve().parent
V2=HERE.parents[1]
ROOT=V2.parents[1]
for name in ("OPENBLAS_NUM_THREADS","OMP_NUM_THREADS","MKL_NUM_THREADS"):
    os.environ[name]="1"
os.environ["JAX_PLATFORMS"]="cpu"
sys.path[:0]=list(map(str,(V2/"round163",V2/"round153",V2/"round142",HERE.parent/"selection",
                            ROOT/"C-VRP_Cold-chainVehicleRoutingProblem/scripts/static_profit",ROOT/"MASKCO_code")))
import numpy as np
import construct
from native_size import ProjectionTask
from head import Ranking, predict, schedule


def panel():
    return [r for r in json.loads((V2/"external_scale01/panel.json").read_text()) if r["N"]==500]


def scope(case):
    from experiment_scope import Scope,restricted_scope
    return restricted_scope(Scope("round165-gap-value",frozenset({(0,"development",case)}),frozenset({"initialize","infer"})))


def collect():
    from prior import load_model
    model=load_model()
    dest=HERE/"labels"
    dest.mkdir(exist_ok=True)
    for row in panel():
        task=ProjectionTask(row)
        rank=Ranking("collect")
        with scope(row["case"]):
            routes,stats=rank.constructor()(task,np.asarray(task.ins["distance"]),model)
        case=row["case"]
        with gzip.open(V2/"round163/candidate01"/f"{case}_73811_economic_candidate.json.gz","rt") as f:
            expected=json.load(f)["history"][0]["routes"]
        if list(map(list,routes))!=expected:
            raise ValueError("Teacher prefixes differ from the unmodified economic constructor")
        ins,x,gain,limit=zip(*rank.records)
        lengths=np.array([len(v) for v in gain])
        np.savez_compressed(dest/f"{case}.npz",step=np.repeat(ins,lengths),x=np.concatenate(x),
                            gain=np.concatenate(gain),limit=np.repeat(limit,lengths))
        print(case,len(ins),sum(lengths),stats["heatmap_calls"],flush=True)
        schedule.cache_clear()


def fit(x,target):
    from sklearn.neural_network import MLPRegressor
    model=MLPRegressor(hidden_layer_sizes=(24,),activation="tanh",solver="adam",alpha=.001,
                       learning_rate_init=.002,batch_size=512,max_iter=25,n_iter_no_change=26,
                       random_state=74051,shuffle=True)
    mean,scale=x.mean(axis=0,dtype=np.float64),x.std(axis=0,dtype=np.float64)
    scale=np.where(scale<1e-7,1.,scale)
    z=np.clip((x-mean)/scale,-8,8)
    model.fit(z,target)
    params=dict(mean=mean,scale=scale,W=model.coefs_[0],h=model.intercepts_[0],v=model.coefs_[1],b=model.intercepts_[1])
    if not np.allclose(predict(x[:1024],params),model.predict(z[:1024]),atol=1e-8):
        raise ValueError("Exported gap predictor differs from the fitted network")
    return params


def fit_all():
    folder=HERE/"models"
    folder.mkdir(exist_ok=True)
    all_data={}
    for row in panel():
        case=row["case"]
        with np.load(HERE/"labels"/f"{case}.npz") as data:
            starts=np.r_[0,np.flatnonzero(np.diff(data["step"]))+1]
            counts=np.diff(np.r_[starts,len(data["gain"])])
            maxima=np.maximum.reduceat(data["gain"],starts)
            target=data["gain"]/np.repeat(np.where(maxima>0,maxima,1.),counts)
            all_data[case]=(data["x"],target)
    for held in [*all_data,"full"]:
        x=np.concatenate([v[0] for k,v in all_data.items() if k!=held])
        y=np.concatenate([v[1] for k,v in all_data.items() if k!=held])
        for name,k in (("economic",16),("heat",20)):
            pars=fit(x[:,:k],y)
            np.savez_compressed(folder/f"{held}_{name}.npz",**pars)
        print(held,len(y),flush=True)


def read_params(case,arm):
    with np.load(HERE/"models"/f"{case}_{arm}.npz") as f:
        return dict(f)


def evaluate():
    from prior import load_model
    model=load_model()
    out=HERE/"construct01"
    out.mkdir(exist_ok=True)
    results=[]
    for row in panel():
        case=row["case"]
        labels=np.load(HERE/"labels"/f"{case}.npz")
        starts=np.r_[0,np.flatnonzero(np.diff(labels["step"]))+1]
        slices=[slice(a,b) for a,b in zip(starts,np.r_[starts[1:],len(labels["gain"])])]
        labels_x,gains,limit=labels["x"],labels["gain"],labels["limit"]
        labels.close()
        for arm in ("distance","analytic","economic","heat"):
            params=read_params(case,arm) if arm in ("economic","heat") else None
            if params:
                score=predict(labels_x,params)
            elif arm=="analytic":
                score=-labels_x[:,15]
            regrets=[]
            for sl in slices:
                ga=gains[sl]
                k=limit[sl][0]
                if arm=="distance" or k<=6:
                    picked=ga[:k]
                else:
                    order=np.argsort(-score[sl][6:],kind="stable")[:k-6]+6
                    picked=np.r_[ga[:6],ga[order]]
                regrets.append(float(ga.max()-picked.max()))
            task=ProjectionTask(row)
            dist=np.asarray(task.ins["distance"])
            constructor=construct.economic if arm=="distance" else Ranking(arm,params).constructor()
            with scope(case) if arm=="heat" else nullcontext():
                t=perf_counter()
                routes,stats=constructor(task,dist,model if arm=="heat" else None)
                wall=perf_counter()-t
            independent=ProjectionTask(row).evaluate(routes,audit=True)
            rec=dict(case=case,mother=row["mother"],source=row["source"],arm=arm,
                     U=independent["net_benefit_U"],regret_U=np.mean(regrets),prices=stats["candidates"],
                     vehicles=len(routes),wall_s=wall,heat_s=stats["heatmap_s"])
            results.append(rec)
            with gzip.open(out/f"{case}_{arm}.json.gz","wt") as f:
                json.dump(dict(**rec,routes=routes),f)
            print(case,arm,round(rec["U"],1),round(wall,2),flush=True)
            schedule.cache_clear()
    import pandas as pd
    a=pd.DataFrame(results)
    a.to_csv(out/"endpoints.csv",index=False)
    if a.groupby("case").prices.nunique().max()!=1:
        raise ValueError("Constructors did not price the same number of slots")
    comparisons=[]
    selected=[]
    for arm in ("economic","heat"):
        accepted=True
        for ref in (("distance","analytic") if arm=="economic" else ("distance","analytic","economic")):
            tab=a.pivot(index=["source","mother"],columns="arm",values="U")
            difference=tab[arm]-tab[ref]
            by=difference.groupby(level="source").mean().to_dict()
            wins=int((difference>.01).sum())
            comparisons.append(dict(arm=arm,reference=ref,delta_U=difference.mean(),wins=wins,**by))
            accepted &= wins>=5 and min(by.values())>0
        if accepted:
            selected.append(arm)
    (out/"decision.json").write_text(json.dumps(dict(selected=selected,comparisons=comparisons),indent=2))
    print("selected",selected,flush=True)


if __name__=="__main__":
    import psutil
    import v1_native
    from unittest.mock import patch
    p=argparse.ArgumentParser()
    p.add_argument("mode",choices=("collect","fit","evaluate"))
    opt=p.parse_args()
    process=psutil.Process()
    process.cpu_affinity([process.cpu_affinity()[0]])
    source=ROOT/"research/paper_preparation_20261023/bottleneck_plan/maskco_masked_reconstruction_20261118/inference_inputs"
    with patch.object(v1_native,"ASSETS",source):
        {"collect":collect,"fit":fit_all,"evaluate":evaluate}[opt.mode]()
