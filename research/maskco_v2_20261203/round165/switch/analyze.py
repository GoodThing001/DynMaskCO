"""Evaluate restart-type choices with complete leave-one-mother-out predictions."""
import gzip
import json
import os
from pathlib import Path
import sys
os.environ.setdefault("OMP_NUM_THREADS","1")
import numpy as np
import pandas as pd
from sklearn.ensemble import HistGradientBoostingRegressor

HERE = Path(__file__).resolve().parent
sys.path.insert(0,str(HERE.parent / "policy"))
from rank import Parent, ProjectionTask, V2, geo_ranks, ECON, NEURAL, normalized

ARMS = ("small","spatial18","route18")


def pools():
    panel = {r["case"]:r for r in json.loads((V2 / "external_scale01/panel.json").read_text())}
    result = []
    counts = dict(endpoints=0, max_error_U=0.)
    for path in sorted((HERE / "switch01").glob("*.json.gz")):
        with gzip.open(path,"rt") as f:
            b = json.load(f)
        case, seed = b["case"],b["seed"]
        with gzip.open(HERE.parent / "policy/sample01" / path.name,"rt") as f:
            parent_log = json.load(f)["parents"]
        task = ProjectionTask(panel[case])
        d = np.asarray(task.ins["distance"])
        with np.load(HERE.parent / "selection/cache01" / (case+".npz")) as cache:
            arrays = (cache["discrepancy"],cache["known"],geo_ranks(d),d)
        if len(b["pools"])!=3*len(parent_log):
            raise ValueError("Missing timed action pool")
        for pool in b["pools"]:
            p = parent_log[pool["parent"]]
            parent = Parent(task,p["routes"],arrays)
            output = {g["arm"]:g for g in pool["results"]}
            values, desc = [],[]
            for arm in ARMS:
                g = output[arm]
                u = task.evaluate(g["routes"],audit=True)["net_benefit_U"]
                err = abs(u-g["U"])
                if err>1e-6 or u < p["U"]-1e-6 or g["ids"][0]!=pool["anchor"]:
                    raise ValueError("Timed action or parent identity differs")
                counts["endpoints"]+=1
                counts["max_error_U"]=max(counts["max_error_U"],err)
                values.append(max(0.,u-p["U"]))
                desc.append(parent.describe(g["ids"]))
            context = [p["observed_s"],p["observed_s"]-p["accepted_s"],500/len(p["routes"])]
            base = np.c_[np.eye(3), np.tile(context,(3,1)), normalized(np.array(desc))]
            result.append(((case,panel[case]["source"],seed,pool["parent"],pool["rep"]),base,np.array(values)))
    if len(result)!=351:
        raise ValueError("Expected three random anchors at each of 117 distinct restart states")
    return result,counts


def main():
    group, audit = pools()
    records = []
    for (case,source,seed,p,j),x,y in group:
        records.append(dict(case=case,source=source,seed=seed,parent=p,rep=j,**dict(zip(ARMS,y)),
                            mixed=.75*y[0]+.25*y[2],oracle=y.max()))
    for case in sorted({k[0] for k,x,y in group}):
        train = [(k,x,y) for k,x,y in group if k[0]!=case]
        xx = np.concatenate([x for k,x,y in train])
        yy = np.concatenate([y/(1+y.mean()) for k,x,y in train])
        counts = {c:sum(len(y) for k,x,y in train if k[0]==c) for c in {k[0] for k,x,y in train}}
        weights = np.concatenate([np.full(len(y),len(yy)/(len(counts)*counts[k[0]])) for k,x,y in train])
        for model, width in (("economic",6+len(ECON)),("maskco",6+len(NEURAL))):
            reg = HistGradientBoostingRegressor(max_iter=64,learning_rate=.05,max_leaf_nodes=7,min_samples_leaf=24,
                      l2_regularization=1.,early_stopping=False,random_state=73960)
            reg.fit(xx[:,:width],yy,sample_weight=weights)
            for record,(k,x,y) in zip(records,group):
                if k[0]==case:
                    i = reg.predict(x[:,:width]).argmax()
                    record[model] = y[i]
                    record[model+"_action"] = ARMS[i]
    a=pd.DataFrame(records)
    a.to_csv(HERE / "predictions.csv",index=False)
    cols=[*ARMS,"mixed","oracle","economic","maskco"]
    mothers=a.groupby(["source","case","seed"])[cols].mean().groupby(["source","case"]).mean()
    mothers.to_csv(HERE / "mothers.csv")
    means=mothers.groupby("source").mean()
    decisions={}
    for model in ("economic","maskco"):
        controls = (*ARMS,"mixed") if model=="economic" else (*ARMS,"mixed","economic")
        decisions[model]=all(bool((means[model]>means[c]).all()) and (mothers[model]-mothers[c]>.01).sum()>=5 for c in controls)
    summary=dict(pools=len(group),audit=audit,online={k:bool(v) for k,v in decisions.items()},
                 means=means.to_dict(orient="index"),all=mothers.mean().to_dict())
    (HERE / "result.json").write_text(json.dumps(summary,indent=2))
    print(json.dumps(summary))


if __name__=="__main__":
    main()
