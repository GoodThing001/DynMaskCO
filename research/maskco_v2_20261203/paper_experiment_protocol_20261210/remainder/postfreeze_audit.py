"""Replay archived solutions and package the frozen evidence without running solvers."""
from collections import Counter
import csv
from functools import lru_cache
import json
from pathlib import Path
import sys
from types import SimpleNamespace
from zipfile import ZIP_DEFLATED, ZipFile

import numpy as np
from scipy.optimize import linear_sum_assignment

from summarize import HERE, PROTOCOL, ROOT, checks, json_gz, read

sys.path[:0]=[str(PROTOCOL/"p0_2_sensitivity"),str(ROOT/"round165/road")]
from qualify_inputs import runtime, scenario_row, scenario_score
from pricing import route_score
from pressure import variant

EPS=1e-6


def source_check(tasks, road, row, routes):
    fleet=tuple(tuple(r) for r in routes)
    if len(fleet)>row["K"] or any(not r for r in fleet) or (
            sorted(i for r in fleet for i in r)!=list(range(1,row["N"]+1))):
        raise ValueError(f"Fleet limit or customer coverage differs for {row['case']}")
    if not row["case"].startswith("road_"):
        return tasks.evaluate(fleet,audit=True)
    minutes,km=road[row["case"]]
    volume=row.get("volume")
    limit=row.get("volume_limit_m3")
    if limit is not None and any(sum(volume[i] for i in r)>limit+1e-7 for r in fleet):
        raise ValueError(f"Volume exceeded for {row['case']}")
    model=SimpleNamespace(**row["economy"])
    values=[route_score(row,model,minutes,km,route) for route in fleet]
    if any(v is None for v in values):
        raise ValueError(f"Directed route is infeasible for {row['case']}")
    return dict(net_benefit_U=sum(v[0] for v in values),distance_km=sum(v[1] for v in values),
                refrigeration_cost_U=sum(v[3] for v in values),quality_loss_value_U=sum(v[4] for v in values),
                minimum_quality=min(v[5] for v in values),used_vehicles=len(fleet))


def get_row(raw, record):
    if record["experiment"]=="P0-2":
        return scenario_row(raw,record["scenario"])
    if record["experiment"]=="P1-2":
        return variant(raw,record["scenario"])
    if record["experiment"]=="P1-1":
        n=record["N"]
        small=dict(raw,N=n,K=min(raw["K"],n),nodes=raw["nodes"][:n+1])
        if "volume" in raw:
            small["volume"]=raw["volume"][:n+1]
        return small
    return raw


def bound(row,task,roads):
    n,k=row["N"],row["K"]
    if task is None:
        minutes,km=(x[:n+1,:n+1] for x in roads[row["case"]])
        m=SimpleNamespace(**row["economy"])
    else:
        km=np.asarray(task.ins["distance"])
        minutes=km/row["config"]["routing"]["speed_km_per_min"]
        m=task.model
    cd=row["config"]["money"]["distance_U_per_km"]
    ids=np.r_[np.arange(1,n+1),np.zeros(k,dtype=int)]
    costs=(cd*km+m.cold*minutes)[np.ix_(ids,ids)]
    costs[np.arange(n),np.arange(n)]=np.inf
    i,j=linear_sum_assignment(costs)
    distance=minutes.copy()
    for mid in range(n+1):
        distance=np.minimum(distance,distance[:,mid,None]+distance[None,mid,:])
    nodes=np.asarray(row["nodes"])
    service=nodes[1:,6]
    direct_ages=distance[0,1:]+service
    nominal=m.price*nodes[1:,3].sum()
    return nominal-(costs[i,j].sum()+m.cold*service.sum()+m.price*m.rate*np.dot(nodes[1:,3],direct_ages))+EPS


def same(actual, stored, key):
    error=abs(float(actual)-float(stored))
    if error>EPS:
        raise ValueError(f"{key} differs by {error:g}")
    return error


def run():
    runs,index=checks()
    manifest={r["cell_id"]:r for r in index}
    panels={r["case"]:r for r in json.loads((ROOT/"all_panels_20261210/panel.json").read_text(encoding="utf-8"))}
    road={}
    with np.load(ROOT/"all_panels_20261210/roads.npz") as data:
        directed={manifest[r["cell_id"]]["source_case_id"] for part in runs.values() for r in part
                  if r["case"].startswith("road_")}
        for case in directed:
            xy=np.array([r[1:3] for r in panels[case]["nodes"]])
            km=(data[f"{case}_km"] if panels[case]["group"]=="雅典四车"
                else np.hypot(xy[:,0,None]-xy[:,0],xy[:,1,None]-xy[:,1]))
            road[case]=(data[f"{case}_minutes"],km)
    _,_,task_type,_=runtime()

    @lru_cache(maxsize=3)
    def evaluate_case(case,n,experiment,scenario):
        row=get_row(panels[case],dict(N=n,experiment=experiment,scenario=scenario))
        return row,None if case.startswith("road_") else task_type(row)

    ordered=sorted((r for part in runs.values() for r in part),key=lambda r:(
        r["experiment"],manifest[r["cell_id"]]["source_case_id"],r["N"],manifest[r["cell_id"]]["scenario"]))
    counts=Counter()
    largest=0.
    by_cell=[]
    for file in sorted((PROTOCOL/"p0_1_objective/run02/parents").glob("*.gz")):
        parent=json_gz(file)
        row,task=evaluate_case(parent["case"],parent["N"],"P0-1","BASE")
        score=source_check(task,road,row,parent["routes"])
        same(score["net_benefit_U"],parent["full"]["net_benefit_U"],parent["case"])
        counts["common_parents_replayed"]+=1
    if counts["common_parents_replayed"]!=38:
        raise ValueError("Common-parent evidence is incomplete")
    for r in ordered:
        key=r["cell_id"]
        case=manifest[key]["source_case_id"]
        row,task=evaluate_case(case,r["N"],r["experiment"],manifest[key]["scenario"])
        if r.get("routes"):
            if r["experiment"]=="P0-2":
                actual=scenario_score(task,tuple(map(tuple,r["routes"])),r["scenario"])
            else:
                actual=source_check(task,road,row,r["routes"])
            delta=same(actual["net_benefit_U"],r["terminal"]["net_benefit_U"],key)
            largest=max(largest,delta)
            for field in ("distance_km","refrigeration_cost_U","quality_loss_value_U","minimum_quality","used_vehicles"):
                if field in r["terminal"]:
                    same(actual[field],r["terminal"][field],f"{key}/{field}")
            counts["fleet_endpoints"]+=1
        else:
            delta=None
        if r["status"]=="PROVED_OPTIMAL":
            same(actual["net_benefit_U"],r["upper_U"],key)
            same(actual["net_benefit_U"],r["lower_U"],key)
            counts["optimal_witnesses_replayed"]+=1
        if r["status"]=="TIME_LIMIT_BOUNDED":
            same(bound(row,task,road),r["upper_U"],key)
            counts["timeout_upper_bounds_recomputed"]+=1
        if r["status"]=="PROVED_INFEASIBLE" and r["experiment"]=="P1-2":
            invalid={i:task.route((i,)).reason for i in range(1,row["N"]+1) if not task.route((i,)).feasible}
            if not invalid or invalid!={x["customer"]:x["reason"] for x in r["admission"]["customers"]}:
                raise ValueError(key)
            counts["infeasible_endpoints_confirmed"]+=1
        if r.get("events"):
            events=[e for e in r["events"] if e["kind"]=="incumbent"]
            for e in events:
                if not 0<=e["verified_s"]<=e["received_s"]<=r["budget_s"]:
                    raise ValueError(key)
                v=source_check(task,road,row,e["routes"])["net_benefit_U"]
                same(v,e["score"]["net_benefit_U"],key)
            counts["hard_deadline_incumbents_replayed"]+=len(events)
        counts[f'{r["experiment"]}/{r["status"]}']+=1
        by_cell.append(dict(cell_id=key,status=r["status"],absolute_delta_U=delta))
    table=PROTOCOL/"summary/投稿前原始证据复算.csv"
    with table.open("w",encoding="utf-8-sig",newline="") as f:
        w=csv.DictWriter(f,fieldnames=list(by_cell[0]))
        w.writeheader()
        w.writerows(by_cell)
    report=dict(registered=len(index),largest_endpoint_delta_U=largest,counts=dict(counts))
    (PROTOCOL/"summary/投稿前原始证据复算.json").write_text(json.dumps(report,indent=2),encoding="utf-8")
    print(json.dumps(report,ensure_ascii=False),flush=True)


def package():
    index=read(PROTOCOL/"summary/运行收据索引.csv")
    local={r["receipt"] for r in index if r["role"]!="HISTORICAL"}
    old=json_gz(ROOT/"budget_validation_20261210/production60_receipts.json.gz")["endpoints"]
    historical={r["receipt"]:old[int(r["receipt"].split("[")[-1][:-1])] for r in index if r["role"]=="HISTORICAL"}
    excluded={"sensitivity_run02","seeds_run02","pressure_run01"}
    eligible=[]
    for path in HERE.glob("*_run[0-9][0-9]"):
        if path.name not in excluded:
            eligible.extend(x for x in path.iterdir() if x.is_file() and x.suffix==".json")
    extra_paths=[*eligible,*HERE.glob("*_resources.json"),*HERE.glob("*_retained.json"),
                 *HERE.glob("*.py"),*PROTOCOL.glob("*.csv"),*PROTOCOL.glob("*.md"),
                 *PROTOCOL.glob("*.json"),*PROTOCOL.joinpath("summary").glob("*"),
                 *PROTOCOL.joinpath("figures").glob("*.pdf"),
                 *PROTOCOL.joinpath("p0_1_objective/run02/parents").glob("*.gz"),
                 *PROTOCOL.joinpath("p0_1_objective/run02_summary").glob("*.csv"),
                 *PROTOCOL.joinpath("p0_1_objective/run02_summary").glob("*.md"),
                 *PROTOCOL.joinpath("p0_1_objective").glob("*.py"),
                 *PROTOCOL.joinpath("p0_2_sensitivity").glob("*.py")]
    sources=[*(PROTOCOL/r for r in sorted(local)),*extra_paths]
    external=[ROOT/"all_panels_20261210/panel.json",ROOT/"all_panels_20261210/roads.npz",
              ROOT/"round165/fresh/methods.json",ROOT/"round165/road/pricing.py",
              ROOT/"round168_journal_development/exact.cpp",ROOT/"round165/combined/recipe.py",
              ROOT/"round165/kernel/reuse.cpp",ROOT/"round165/solve.py",ROOT/"round163/trial.py",
              ROOT/"round153/native_size.py",ROOT/"final_external_20261210/PROTOCOL.md",
              ROOT/"single_table_20261210/table.py",ROOT/"budget_validation_20261210/run.py"]
    model_root=ROOT.parents[1]/"C-VRP_Cold-chainVehicleRoutingProblem"
    model_sources=["comparisons/static_coldchain/adapters/publication_model_v1.py",
                   "comparisons/static_coldchain/adapters/publication_model_v1_strict.py",
                   "configs/static_delivery/publication_model_v1.json",
                   "docs/static_delivery_research_20261021/组合模型与数据尺度_v1.md"]
    with ZipFile(PROTOCOL/"七项冻结实验原始证据.zip","w",compression=ZIP_DEFLATED,compresslevel=3) as output:
        for file in sorted(set(sources)):
            output.write(file,file.relative_to(PROTOCOL).as_posix())
        for file in external:
            output.write(file,f"source/{file.relative_to(ROOT).as_posix()}")
        for relative in model_sources:
            output.write(model_root/relative,f"source/model/{relative}")
        output.writestr("历史引用_342端点.json",json.dumps(historical,ensure_ascii=False,allow_nan=False,separators=(",",":")))
    print(len(local),len(historical),flush=True)


if __name__=="__main__":
    if sys.argv[1:]==["--package"]:
        package()
    else:
        run()
