"""Compare the recoverable economic value of completed development route sets."""
from collections import defaultdict
from functools import lru_cache
import json
import math
from pathlib import Path
import sys

import numpy as np
from scipy.optimize import Bounds,LinearConstraint,milp

HERE=Path(__file__).resolve().parent
OLD=HERE.parent/"maskco_cross_dataset_20261119"
ROOT=HERE.parents[3]
sys.path.insert(0,str(ROOT/"C-VRP_Cold-chainVehicleRoutingProblem/scripts/static_profit"))
import profit_core as core
from assess import describe,read

def cover(bundles,price):
    by_set={}
    for bundle in bundles:
        for r in bundle:
            r=tuple(r);k=frozenset(r);v=price(r)
            if k not in by_set or by_set[k][0]<v:by_set[k]=(v,r)
    columns=list(by_set.values());a=np.zeros((100,len(columns)))
    for j,(_,r) in enumerate(columns):a[np.asarray(r)-1,j]=1
    # The row total of the nominal delivered value is identical for all covers.
    c=np.array([sum(price((i,)) for i in r)-v for v,r in columns])
    result=milp(c,integrality=np.ones(len(c)),bounds=Bounds(0,1),constraints=LinearConstraint(a,1,1),
                options={"time_limit":4.,"mip_rel_gap":0.})
    if not result.success:raise ValueError(result.message)
    chosen=[columns[j] for j,v in enumerate(result.x) if v>.5]
    if sorted(i for _,r in chosen for i in r)!=list(range(1,101)):raise ValueError("Invalid cover")
    return math.fsum(v for v,r in chosen)

def main():
    meta=read(OLD/"matrix.json")
    phases=["screen01","screen02"];samples=defaultdict(dict)
    for phase in phases:
        cfg=read(HERE/(phase+".json"))
        for i,b in enumerate(cfg["blocks"]):
            row=read(HERE/"results"/phase/"out"/f"{i}.json")
            samples[b["case"],b["seed"]].update(row["arms"])
    data=defaultdict(dict)
    for (c,s),arms in samples.items():
        conf=core.load_config()
        if c in meta["derived_instances"]:
            rows=read(OLD/meta["derived_instances"][c]["file"])["nodes"]
            ins=dict(nodes=rows,distance=[[math.dist(a[1:3],b[1:3]) for b in rows] for a in rows])
        else:ins=core.load_original(c,conf)
        model=core.PublicationModel(ins,conf,"main_Product1",.8)
        @lru_cache(None)
        def value(route):
            r=model.route(route)
            if not r.feasible:raise ValueError(c)
            return r.net_benefit
        common=[arms[k]["routes"] for k in ("DIST","DIST_SLOT")]
        for m in ("POOL","RELATED","FOCUS"):
            n,d=arms[m],arms[m+"_D"]
            heat_value=cover(common+[n["routes"]],value)
            spatial_value=cover(common+[d["routes"]],value)
            joint=cover(common+[n["routes"],d["routes"]],value)
            data[m][c,s]=dict(raw=n["U"]-d["U"],pool=heat_value-spatial_value,
                               extra=joint-spatial_value,reserve=joint-max(n["U"],d["U"],arms["DIST"]["U"],arms["DIST_SLOT"]["U"]))
    out={}
    for m,rows in data.items():
        out[m]={}
        for name in sorted({v["dataset"] for v in meta["cases"].values()}):
            subset={p:v for p,v in rows.items() if meta["cases"][p[0]]["dataset"]==name}
            out[m][name]={k:describe({p:v[k] for p,v in subset.items()},meta["cases"])["mean"] for k in ("raw","pool","extra","reserve")}
    (HERE/"route_pool_diagnosis.json").write_text(json.dumps(out,indent=2),encoding="utf8")
    print(json.dumps(out,indent=2))
if __name__=="__main__":main()
