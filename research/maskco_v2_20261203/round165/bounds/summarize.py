"""Check the full-graph dual prices and join certificate gaps to actual feasible fleets."""
import argparse
import gzip
import json
import math
import numpy as np
import pandas as pd
from calculate import HERE,V2,savings_problem
from capacity import min_routes


def verify(row, certificate):
    unit,w,base,nominal=savings_problem(row)
    n=len(w)
    if certificate["case"]!=row["case"] or certificate["unit"]!=unit:
        raise ValueError("Certificate identity mismatch")
    u=np.array(certificate["row_prices"],np.int64)
    v=np.array(certificate["col_prices"],np.int64)
    cover=u[:,None]+v
    total=int(u.sum()+v.sum())
    if min(u.min(),v.min())<0:
        raise ValueError("Negative degree multiplier")
    demand=np.asarray(row["nodes"])[1:,3]
    for cut in certificate["cuts"]:
        ids=np.array(cut["customers"])-1
        k=len(ids)-min_routes(ids,demand,row["config"]["routing"]["capacity_kg"])
        price=cut["price"]
        if k!=cut["max_internal"] or price<0 or len(np.unique(ids))!=len(ids):
            raise ValueError("Invalid capacity inequality")
        total+=k*price
        cover[np.ix_(ids,ids)]+=price
    if np.any(cover<w):
        raise ValueError("An omitted arc violates the full-graph certificate")
    return nominal-(math.floor(base*unit)-total)/unit+n*1e-7


def main(which):
    directory=HERE.parent/which
    panel=V2/"external_scale01/panel.json" if which=="open" else directory/"panel.json"
    data=pd.read_csv(HERE/f"{which}.csv").set_index("case")
    methods=None
    if which!="open":
        folder=directory/("verify01" if which=="fresh" else "field01")
        ends=pd.read_csv(folder/"endpoints.csv")
        methods=json.loads((HERE.parent/"fresh/methods.json").read_text())
    records=[]
    for row in json.loads(panel.read_text()):
        n,case=row["N"],row["case"]
        raw=data.loc[case]
        with gzip.open(HERE/"capacity"/f"{case}.json.gz","rt") as f:
            cut_upper=verify(row,json.load(f))
        upper=min(cut_upper,raw.benefit_upper_U)
        if methods is None:
            feasible=best=raw.prior_feasible_U
        else:
            sample=ends[ends["case"]==case]
            feasible=sample[sample.arm==methods[str(n)]["primary"]].end_U.mean()
            best=sample.end_U.max()
        if best>upper+1e-6:
            raise ValueError(f"Feasible fleet above certified limit: {case}")
        records.append(dict(case=case,mother=row["mother"],source=row["source"],N=n,
                            nominal_U=raw.nominal_U,assignment_upper_U=raw.benefit_upper_U,
                            capacity_upper_U=cut_upper,benefit_upper_U=upper,primary_U=feasible,
                            upper_tightening_U=raw.benefit_upper_U-upper,
                            absolute_gap_U=upper-feasible,
                            loss_gap_pct=100*(upper-feasible)/(raw.nominal_U-feasible)))
    a=pd.DataFrame(records)
    a.to_csv(HERE/f"{which}_gaps.csv",index=False)
    print(a.groupby("N")[["upper_tightening_U","absolute_gap_U","loss_gap_pct"]].mean().to_string())


if __name__=="__main__":
    p=argparse.ArgumentParser()
    p.add_argument("panel",choices=("open","fresh","field"))
    main(p.parse_args().panel)
