"""Join the same-host receipts into a dense, verified method-by-dataset workbook payload."""
import argparse
from collections import Counter
import gzip
import json
from pathlib import Path

import numpy as np


HERE=Path(__file__).resolve().parent
RETAIN={"MASKCO_V2":"MASKCO V2（本文）","ALNS_cached":"严格缓存 ALNS","OR_Tools_economic":"经济 OR-Tools"}
METHODS={**RETAIN,**{s:s for s in ("VROOM","jsprit","VRP pragmatic","PyVRP-ILS","Timefold")}}
NATIVE=set(METHODS)-set(RETAIN)
SOURCE=HERE.parent/"final_external_20261210/endpoints_compact.json.gz"
HEADERS=["净效益 U ↑","严格 FR % ↑","经济损失 U ↓","首解 s ↓","墙钟 P95 s ↓","完成 / 计划"]


def read(path):
    with gzip.open(path,"rt",encoding="utf-8") as f:
        return json.load(f)["endpoints"]


def average(x):
    xs=[v for v in x if v is not None]
    return float(np.mean(xs)) if xs else None


def series(n,group,name=None):
    return [(group,i,f"{name or group} · {i} 客") for i in n]


GROUPS=[series((100,500,1000),"XLTW"),
        series((100,500,1000),"Routific几何","Routific 几何")+[("XLTW独立500",500,"独立 XLTW · 500 客")],
        [("Solomon",100,"全56例"),*(("Solomon",100,f) for f in ("C1","C2","R1","R2","RC1","RC2"))],
        series((100,500,1000),"Routific道路限车","Routific 道路限车")+[("雅典四车",None,"雅典典型交通 · 四车")]]
GROUP_NAMES=("主流方法性能对比","跨数据集对比","Solomon六类","道路限车对比")


def main(paths):
    cases=json.loads((HERE/"panel.json").read_text(encoding="utf-8"))
    ids={r["case"] for r in cases}
    old=[r for r in read(SOURCE) if r["arm"] in RETAIN and not r["case"].startswith("road_")]
    files=dict.fromkeys(p.resolve() for p in [*paths,*sorted(HERE.glob("vroom60_recovery*_compact.json.gz"))])
    other=[r for path in files for r in read(path)]
    records={}
    for r in old+other:
        k=(r["case"],r["arm"])
        if r["case"] not in ids or r["arm"] not in METHODS or k in records or r["budget_s"]!=60:
            raise ValueError(f"Invalid method-case receipt: {k}")
        records[k]=r
    assert len(old)==363
    expected=len(cases)*len(METHODS)
    pairs=[]
    costs=[]
    cover=[]
    result=[]

    def rows_for(group,n,label):
        return [r for r in cases if r["group"]==group and (n is None or r["N"]==n) and
                (label not in {f for _,_,f in GROUPS[2][1:]} or r.get("family")==label)]

    def feasible(rows):
        return {r["case"]:r for r in rows if r["status"]=="FEASIBLE"}

    for title,groups in zip(GROUP_NAMES,GROUPS):
        display={arm:[METHODS[arm],"本文" if arm=="MASKCO_V2" else "外部"] for arm in METHODS}
        for group,n,label in groups:
            pool=rows_for(group,n,label)
            scores={arm:[records[r["case"],arm] for r in pool if (r["case"],arm) in records] for arm in METHODS}
            reference=feasible(scores["MASKCO_V2"])
            for arm in METHODS:
                batch=scores[arm]
                legal=feasible(batch)
                values=list(legal.values())
                walls=[r["wall_s"] for r in batch if r["status"]!="CERTIFIED_INFEASIBLE"]
                denom=len(pool)
                display[arm].extend([average(r["terminal_U"] for r in values),100*len(values)/denom if len(batch)==denom else None,
                    average(r["terminal_score"]["equivalent_loss_cost_U"] for r in values),
                    average(r["history"][0]["elapsed_s"] for r in values),float(np.quantile(walls,.95)) if walls else None,
                    f"{len(batch)}/{denom}"])
                if arm!="MASKCO_V2":
                    x=np.asarray([reference[c]["terminal_U"]-legal[c]["terminal_U"] for c in sorted(reference.keys() & legal.keys())])
                    ci=np.quantile(np.random.default_rng(74701).choice(x,(10000,len(x))).mean(axis=1),[.025,.975]).tolist() if len(x)>=3 else [None,None]
                    pairs.append([label,METHODS[arm],denom,len(legal),len(reference),len(x),average(x),*ci,
                                  int(sum(x>.01)),int(sum(abs(x)<=.01)),int(sum(x<-.01))])
                if arm in NATIVE:
                    constructor=sum(r["final_origin"]=="common_feasible_opening" for r in values)
                    native_valid=sum(any(k.endswith("_strict") and not k.startswith("common_") and v>0
                                         for k,v in (r["solver_candidates"] or {}).items()) for r in values)
                    deadline=sum((r["solver_candidates"] or {}).get("VROOM_deadline_without_candidate",0)>0 for r in values)
                    cover.append([label,METHODS[arm],denom,len(batch),len(values),native_valid,len(values)-constructor,constructor,deadline])
                components=[r["terminal_score"] for r in values]
                losses=[s["equivalent_loss_cost_U"] for s in components]
                quality=[s["quality_loss_value_U"] for s in components]
                fridge=[s["refrigeration_cost_U"] for s in components]
                scoresets=[r.get("route_metrics") or {} for r in values]
                costs.append([label,METHODS[arm],len(values),average(losses),average(l-q-c for l,q,c in zip(losses,quality,fridge)),
                              average(fridge),average(quality),average(r.get("km") for r in scoresets),
                              average(r.get("vehicles") for r in scoresets),average(r.get("drive_min") for r in scoresets),
                              average(r.get("waiting_min") for r in scoresets),average(r.get("mean_load") for r in scoresets),
                              average(r.get("weighted_quality") for r in scoresets),average(r.get("min_quality") for r in scoresets)])
        result.append(dict(name=title,groups=[g[2] for g in groups],rows=list(display.values()),headers=HEADERS))

    raw=[]
    previous_ids={(r["case"],r["arm"]) for r in old}
    for case,a in sorted(records):
        r=records[case,a]; h=r["history"]; s=r["terminal_score"] or {}
        raw.append([case,r["group"],r["N"],METHODS[a],r["seed"],r["status"],r["terminal_U"],s.get("equivalent_loss_cost_U"),
                    h[0]["elapsed_s"] if h else None,r["wall_s"] if r["status"]!="CERTIFIED_INFEASIBLE" else None,
                    r.get("final_origin"), *(next((e["U"] for e in reversed(h) if e["elapsed_s"]<=t),None) for t in (5,15,30,45,60)),
                    "复用同机60秒审计收据" if (case,a) in previous_ids else "本轮重跑",r.get("receipt")])
    result.extend([
        dict(name="V2对外配对",headers=["面板","外部方法","总例数","外部合法","V2合法","共同可行","平均 ΔU","95%区间下界",
             "95%区间上界","胜","平","负"],rows=pairs),
        dict(name="路线和成本",headers=["面板","方法","合法例数","经济损失 U","运输费 U","制冷费 U","品质折损 U","距离 km",
             "车辆数","行驶 min","等待 min","平均载重率","货量加权品质","最低品质"],rows=costs),
        dict(name="原生求解贡献",headers=["面板","新增方法","计划例数","完成例数","最终有合法解","原生返回合法例","原生改善开局例",
             "仅保留公共开局例","VROOM截止无原生候选"],rows=cover),
        dict(name="逐次运行",headers=["实例","面板","客数","方法","种子","状态","净效益 U","经济损失 U","首次可行 s","返回墙钟 s",
             "终值来源",*(f"{t}秒净效益 U" for t in (5,15,30,45,60)),"运行来源","收据"],rows=raw),
        dict(name="指标说明",headers=["条目","口径"],rows=[
            ["规模和约束","141个实例情景。Solomon六类、XLTW三档与独立500客、Routific几何及原道路限车、雅典四车。"],
            ["比较范围","全部8种配置覆盖每个面板。三项已有方法复用363条同一服务器、同一原始输入、相同种子和60秒预算的合法审计收据。"],
            ["时间规则","单核CPU，固定60秒。各新增方法从原始输入独立构造公共可行开局，计入时限。"],
            ["冷链约束","统一复核完整覆盖、时窗、最低品质、载重、体积、原车数及回仓。原生代理目标的候选可以沿原路径拆分，拆分后仍需符合原车数。"],
            ["完整性","已证不可行的Solomon原例按方法计入严格可行率分母，不消耗数值求解预算。"],
            ["净效益","每组各实例等权。同例双方均可行才记配对差。0.01 U内算平。"],
            ["开局与原生结果","表明仅保留公共开局以及外部引擎实际返回、改善的例数；共同开局每次独立付费重算。"]])
    ])
    output=dict(completed=len(records),expected=expected,sheets=result)
    (HERE/"table_data.json").write_text(json.dumps(output,ensure_ascii=False,allow_nan=False),encoding="utf-8")
    print(f"{len(records)}/{expected}",dict(Counter(r["status"] for r in records.values())))


if __name__=="__main__":
    p=argparse.ArgumentParser(description=__doc__)
    p.add_argument("receipts",type=Path,nargs="+")
    main(p.parse_args().receipts)
