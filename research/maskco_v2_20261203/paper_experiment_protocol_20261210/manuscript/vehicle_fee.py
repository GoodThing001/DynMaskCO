"""Revalue the original 60-second paired fleets at illustrative activation fees."""
import csv
from itertools import groupby
from pathlib import Path
from statistics import fmean

HERE=Path(__file__).resolve().parent
SOURCE=HERE.parents[1]/"audit_20261210/逐实例对照_严格缓存ALNS.csv"
FEES=(0.,20.43,50.,100.,300.,600.,1000.)
TIE=.01


def write(path, rows):
    with path.open("w",encoding="utf-8-sig",newline="") as stream:
        w=csv.DictWriter(stream,fieldnames=list(rows[0]))
        w.writeheader()
        w.writerows(rows)


def main():
    with SOURCE.open(encoding="utf-8-sig",newline="") as stream:
        cases=[r for r in csv.DictReader(stream)
               if r["v2_status"]==r["baseline_status"]=="FEASIBLE"]
    if len(cases)!=131:
        raise ValueError("The registered common-feasibility set changed")
    cases.sort(key=lambda r:r["panel"])
    summaries=[]
    detail=[]
    for panel,records in groupby(cases,key=lambda r:r["panel"]):
        rows=list(records)
        base=[]
        cars=[]
        for r in rows:
            u=float(r["v2_U"])-float(r["baseline_U"])
            k=int(float(r["v2_vehicles"]))-int(float(r["baseline_vehicles"]))
            root=u/k if k else None
            detail.append(dict(panel=panel,case=r["case"],delta_U=u,delta_vehicles=k,
                nonnegative_crossover_U_per_vehicle=root if root is not None and root>=0 else None,
                slope_U_per_U=-k,
                **{f"delta_U_at_{f:g}":u-k*f for f in FEES}))
            base.append(u)
            cars.append(k)
        for fee in FEES:
            values=[u-k*fee for u,k in zip(base,cars)]
            summaries.append(dict(panel=panel,pairs=len(rows),fee_U_per_vehicle=fee,
                mean_delta_U=fmean(values),mean_delta_vehicles=fmean(cars),
                W=sum(x>TIE for x in values),T=sum(abs(x)<=TIE for x in values),L=sum(x<-TIE for x in values)))
    write(HERE/"固定路线启用费_逐例.csv",detail)
    write(HERE/"固定路线启用费_汇总.csv",summaries)
    case=next(r for r in detail if r["case"]=="fresh_xltw-test-n1888_p1000")
    print(case,flush=True)


if __name__=="__main__":
    main()
