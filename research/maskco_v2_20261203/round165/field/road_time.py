"""Replay frozen field routes under the source's directed OSRM travel times."""
from collections import Counter
import gzip
import json
from pathlib import Path
import sys
import numpy as np
import pandas as pd

HERE=Path(__file__).resolve().parent
V2=HERE.parents[1]
sys.path[:0]=list(map(str,(V2/"round153",V2/"round142",V2.parents[1]/"C-VRP_Cold-chainVehicleRoutingProblem/scripts/static_profit")))
from native_size import ProjectionTask,sized_evaluator


def matrices(row):
    with gzip.open(HERE.parent/"data_scope/original"/f"{row['mother']}.json.gz","rt") as stream:
        source=json.load(stream)
    travel=np.asarray(source["distances"],dtype=float)/60
    positions=[v["location"] for v in source["visits"][:row["N"]]]
    v=source["vehicles"][0]
    starts=[v["start_location"],*positions]
    ends=[v["end_location"],*positions]
    if any(not np.array_equal(travel[starts[0],ends],travel[q["start_location"],ends])
           or not np.array_equal(travel[starts,ends[0]],travel[starts,q["end_location"]])
           for q in source["vehicles"]):
        raise ValueError("Source fleet has vehicle-dependent depot travel times")
    times=travel[np.ix_(starts,ends)]
    np.fill_diagonal(times,0)
    return times,len(source["vehicles"])


def road_model(row,travel):
    cls,_=sized_evaluator(row["N"])
    speed=row["config"]["routing"]["speed_km_per_min"]
    return cls(dict(nodes=row["nodes"],distance=travel*speed,name=row["case"]),row["config"],
               row["condition"]["profile"],row["condition"]["minimum_quality"])


def score_fleet(routes,road,task):
    scores=[road.route(tuple(r)) for r in routes]
    failures=Counter(s.reason for s in scores if not s.feasible)
    valid=not failures
    length=sum(task.ins["distance"][i][j] for r in routes for i,j in zip([0,*r],[*r,0]))
    net=(sum(s.revenue-s.refrigeration_cost for s in scores)-length*task.c["money"]["distance_U_per_km"]
         if valid else None)
    return dict(routes=len(routes),valid_routes=sum(s.feasible for s in scores),
                fleet_feasible=valid,road_time_with_geometric_distance_U=net,
                customers_on_invalid_routes=sum(len(r) for r,s in zip(routes,scores) if not s.feasible),
                failures=json.dumps(failures,sort_keys=True),geom_km=length,
                moving_minutes=sum(road.ins["distance"][i][j]/task.c["routing"]["speed_km_per_min"]
                                   for r in routes for i,j in zip([0,*r],[*r,0])))


def main():
    panels=json.loads((HERE/"panel.json").read_text())
    locks=json.loads((HERE.parent/"fresh/methods.json").read_text())
    groups=[("direct",HERE.parent/"deployment/service01"),("main",HERE/"field01")]
    rows=[]
    for row in panels:
        times,cap=matrices(row)
        road=road_model(row,times)
        task=ProjectionTask(row)
        impossible=sum(not road.route((i,)).feasible for i in range(1,row["N"]+1))
        for design,folder in groups:
            if not (folder/"endpoints.csv").exists():
                continue
            ends=pd.read_csv(folder/"endpoints.csv")
            arms=[locks[str(row["N"])]["primary"],"cached_ALNS"]
            for e in ends[(ends["case"]==row["case"])&ends.arm.isin(arms)].itertuples():
                path=folder/f"{e.case}_{e.seed}_{e.arm}_fixed.json.gz"
                with gzip.open(path,"rt") as stream:
                    routes=json.load(stream)["history"][-1]["routes"]
                scores=score_fleet(routes,road,task)
                scores.update(design=design,mother=e.mother,N=e.N,seed=e.seed,
                              arm="V2" if e.arm==arms[0] else "cached_ALNS",geometric_U=e.end_U,
                              source_fleet=cap,within_source_fleet=len(routes)<=cap,impossible_singletons=impossible)
                rows.append(scores)
    frame=pd.DataFrame(rows)
    frame.to_csv(HERE/"road_time_by_fleet.csv",index=False)
    summary=frame.groupby(["design","arm","N"]).agg(fleets=("seed","size"),feasible_fleets=("fleet_feasible","sum"),
                 feasible_routes=("valid_routes","sum"),routes=("routes","sum"),
                 customers_on_failed_routes=("customers_on_invalid_routes","sum"),within_fleet=("within_source_fleet","sum"))
    summary.to_csv(HERE/"road_time_summary.csv")
    lines=["# 用作者发布的道路时长复核车队","",
           "固定车队的客户顺序，用 Routific 公布的有向 OSRM 行驶秒数替换直线距离除以固定速度，并重新计算每辆车的可行离仓时刻、客户时窗、品质和回仓。原行驶矩阵包含仓库和访问点的独立索引，按各自原始位置映射；共享仓库车辆的出发及返仓弧时长相同。费用数据中没有道路公里数，可行车队的附表净效益沿用原几何公里费用。道路时长属于路网估计。","",
           "| 批次 | 方法 | 客数 | 整份车队可行/总数 | 路线可行/总数 | 超出原车队数量的运行 |",
           "|---|---|---:|---:|---:|---:|"]
    for (design,arm,n),v in summary.iterrows():
        label="原始输入直接计时" if design=="direct" else "两种子主批"
        lines.append(f"| {label} | {arm} | {n} | {v.feasible_fleets}/{v.fleets} | {v.feasible_routes}/{v.routes} | "
                     f"{v.fleets-v.within_fleet}/{v.fleets} |")
    lines+=["","路线不可行会使该次完整配送失效。涉及的客户数表示它们属于某条失效路线，不能解释为每位客户均超出自己的时窗。该表衡量固定路线序列对行驶时长模型的迁移。","",
            "[逐车队原因及道路时间](road_time_by_fleet.csv) · [公开原始实例](https://github.com/routific/route-quality-benchmark/tree/ab0f89e0b24c00d5888379c8bdf81e4626b3bf6c/datasets/public-benchmark)"]
    (HERE/"道路时长复核.md").write_text("\n".join(lines)+"\n",encoding="utf-8")
    print(summary.to_string())


if __name__=="__main__":
    main()
