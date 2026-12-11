"""Describe delivered freshness, vehicle load and trip duration in the final feasible fleets."""
import argparse
import gzip
import json
from pathlib import Path
import sys
import numpy as np
import pandas as pd

HERE=Path(__file__).resolve().parent
V2=HERE.parent
sys.path[:0]=list(map(str,(V2/"round153",V2/"round142",
                            V2.parents[1]/"C-VRP_Cold-chainVehicleRoutingProblem/scripts/static_profit")))
from native_size import ProjectionTask


def main(which):
    study=HERE/which
    out=study/("verify01" if which=="fresh" else "field01")
    ends=pd.read_csv(out/"endpoints.csv")
    records=[]
    for row in json.loads((study/"panel.json").read_text()):
        task=ProjectionTask(row)
        demand=np.array(row["nodes"])[:,3]
        cap=task.c["routing"]["capacity_kg"]
        sample=ends[ends["case"]==row["case"]]
        for entry in sample.itertuples(index=False):
            with gzip.open(out/f"{entry.case}_{entry.seed}_{entry.arm}_fixed.json.gz","rt") as f:
                fleet=json.load(f)["history"][-1]["routes"]
            routes=[task.route(tuple(r)) for r in fleet]
            customers=np.array([s["customer"] for r in routes for s in r.stops])
            quality=np.array([s["quality"] for r in routes for s in r.stops])
            if sorted(customers.tolist())!=list(range(1,row["N"]+1)):
                raise ValueError("Service distribution is missing customers")
            weights=demand[customers]
            loss=float(np.dot(1.-quality,weights)*task.model.price)
            if abs(loss-entry.quality_loss)>1e-5:
                raise ValueError("Delivered retention does not reconcile to monetary quality loss")
            loads=[demand[r].sum()/cap for r in fleet]
            durations=[r.returned-r.departure for r in routes]
            records.append(dict(N=entry.N,case=entry.case,mother=entry.mother,source=entry.source,seed=entry.seed,
                                arm=entry.arm,weighted_quality=np.average(quality,weights=weights),
                                fifth_percentile_quality=np.quantile(quality,.05),minimum_quality=quality.min(),
                                near_floor_customer_percent=100*np.mean(quality<=task.model.minimum+.01),
                                mean_vehicle_load_percent=100*np.mean(loads),max_vehicle_load_percent=100*max(loads),
                                mean_trip_minutes=np.mean(durations),max_trip_minutes=max(durations)))
    a=pd.DataFrame(records)
    a.to_csv(out/"service_by_fleet.csv",index=False)
    measures=list(a.columns[6:])
    means=a.groupby(["N","arm","source","mother"])[measures].mean().groupby(["N","arm","source"]).mean().groupby(["N","arm"]).mean()
    means.to_csv(out/"service_summary.csv")


if __name__=="__main__":
    p=argparse.ArgumentParser()
    p.add_argument("panel",choices=("fresh","field"))
    main(p.parse_args().panel)
