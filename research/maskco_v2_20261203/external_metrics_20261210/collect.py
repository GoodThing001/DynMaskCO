"""Build the external-method metric tables from audited endpoints and route traces."""
import gzip
import json
from pathlib import Path
import sys

import numpy as np
import pandas as pd


HERE = Path(__file__).resolve().parent
PROJECT = HERE.parent
R165 = PROJECT / "round165"
ATHENS = PROJECT / "round166_athens"
ROOT = PROJECT.parents[1]
HISTORY = PROJECT.parent / "paper_preparation_20261023/bottleneck_plan"
sys.path.insert(0, str(PROJECT / "round168_journal_development"))
from exact_panel import ProjectionTask, load_config, load_original, solve


METHODS = {
    "ALNS+": "增强 ALNS", "cached_ALNS": "严格缓存 ALNS", "NDS-Econ": "NDS-Econ",
    "PyVRP-HGS": "PyVRP-HGS（冷链适配）", "economic_OR-Tools": "经济 OR-Tools", "OR-Tools": "经济 OR-Tools",
    "V2": "MASKCO V2", "K_V2": "MASKCO V2（道路限车）", "V1": None,
}
LEGACY = ("ALNS", "VNS", "NDS-Econ", "CaR", "DeepACO", "POMO", "AttentionModel", "RouteFinder",
          "CaDA", "MVMoE", "RRNCO", "PyVRP")
PRIMARY = {100: "reuse", 500: "reuse_spatial18", 1000: "reuse_spatial18"}
PATHS = {}


def file(path):
    return json.loads(path.read_text(encoding="utf-8"))


def trace(path):
    with gzip.open(path, "rt", encoding="utf-8") as f:
        return json.load(f)


def note(panel, src, protocol):
    PATHS[panel] = (src.relative_to(ROOT).as_posix(), protocol)


def endpoint(panel, scenario, n, case, seed, method, budget, valid, **metrics):
    return dict(panel=panel, scenario=scenario, n=n, case=str(case), seed=seed, method=method, budget=budget,
                feasible=int(valid), **metrics)


def service_fields(task, routes, expected):
    scores = [task.route(tuple(r)) for r in routes]
    if not all(x.feasible for x in scores):
        raise ValueError(f"Route replay disagrees on feasibility {task.row['case']}")
    observed = sum(x.net_benefit for x in scores)
    if abs(observed - expected) > 1e-5:
        raise ValueError(f"Route replay disagrees on U {task.row['case']}: {observed} {expected}")
    nodes = task.row["nodes"]
    loads = [sum(nodes[i][3] for i in route) for route in routes]
    stops = [s for x in scores for s in x.stops]
    qualities = [s["quality"] for s in stops]
    demand = sum(loads)
    if sorted(s["customer"] for s in stops) != list(range(1, task.row["N"] + 1)):
        raise ValueError(f"Route replay disagrees on coverage {task.row['case']}")
    return dict(wait=sum(s["wait"] for s in stops),
                drive=sum(x.distance for x in scores) / task.c["routing"]["speed_km_per_min"],
                duty=sum(x.returned-x.departure for x in scores),
                load=100 * np.mean(loads) / task.c["routing"]["capacity_kg"],
                weighted=100 * sum(nodes[s["customer"]][3]*s["quality"] for s in stops)/demand,
                min_quality=100 * min(qualities), q05=100 * np.quantile(qualities, .05))


def round165(rows):
    main = {"XLTW主批": R165/"fresh/verify01", "Routific主批": R165/"field/field01",
            "XLTW独立500客": R165/"extended/extended01", "原始输入直计": R165/"deployment/service01",
            "XLTW自适应": R165/"fresh/adaptive01", "Routific自适应": R165/"field/fieldadaptive01"}
    panels = {name: file(R165/name/"panel.json") for name in ("fresh", "field", "extended")}
    indexes = {r["case"]:r for group in panels.values() for r in group}
    tasks = {}
    for label, folder in main.items():
        note(label, folder/"endpoints.csv", "按实例内种子平均再按实例等权。主批共用实例准备时间单列。"
             if "主批" in label else "原批次配对，独立运行身份见逐行预算。")
        for r in pd.read_csv(folder/"endpoints.csv").itertuples(index=False):
            base = METHODS.get(r.arm)
            if r.arm == PRIMARY[r.N]:
                base = "MASKCO V2"
            if base is None:
                continue
            scenario = "XLTW" if r.source.startswith("XLTW") else r.source
            h = trace(folder/f"{r.case}_{r.seed}_{r.arm}_{r.kind}.json.gz").get("history", [])
            h = [e for e in h if e["elapsed_s"] <= r.stop_s]
            budget = 180 if r.kind in ("long", "adaptive") else 60
            data = dict(U=r.end_U, U45=r.U45, U60=r.U60, total=r.loss_cost, transport=r.distance_cost,
                        cold=r.cold, quality=r.quality_loss, km=r.distance, vehicles=r.vehicles,
                        wall=r.wall_s, setup=r.shared_setup_s, stop=r.stop_s,
                        first=h[0]["elapsed_s"] if h else None, first_U=h[0]["U"] if h else None,
                        best=r.selected_s, improvements=max(0,len(h)-1), plateau=int(r.reason=="plateau"))
            for seconds in (5, 15, 30):
                data[f"U{seconds}"] = next((e["U"] for e in reversed(h) if e["elapsed_s"]<=seconds),None)
            if h:
                if r.case not in tasks:
                    tasks[r.case]=ProjectionTask(indexes[r.case])
                data.update(service_fields(tasks[r.case], h[-1]["routes"], r.end_U))
            rows.append(endpoint(label, scenario if r.kind=="fixed" else f"{scenario} / {r.kind}", r.N,
                                 r.case,r.seed,base,budget,bool(h),**data))
    for batch in ("main01","xltw500","xltw1000"):
        folder=R165/"or_economic"/batch
        label=f"经济OR同核-{batch}"
        note(label,folder/"endpoints.csv","目标对齐 OR-Tools 与 V2 同核复跑。60 秒，单种子。")
        for r in pd.read_csv(folder/"endpoints.csv").itertuples(index=False):
            raw=trace(folder/f"{r.case}_{r.arm}.json.gz")
            h=raw["history"]
            n=indexes[r.case]["N"]
            if r.case not in tasks:
                tasks[r.case]=ProjectionTask(indexes[r.case])
            rows.append(endpoint(label,"XLTW" if r.source.startswith("XLTW") else r.source,n,r.case,r.seed,
                METHODS[r.arm],60,bool(h),U=r.end_U,U60=r.end_U,U45=r.U45,U15=r.U15,U30=r.U30,
                total=r.quality_U+r.distance_U+r.cold_U,quality=r.quality_U,transport=r.distance_U,cold=r.cold_U,
                km=r.distance_U/indexes[r.case]["config"]["money"]["distance_U_per_km"],
                vehicles=r.vehicles,wall=r.wall_s,setup=r.setup_s if r.arm=="V2" else None,
                first=h[0]["elapsed_s"] if h else None, first_U=h[0]["U"] if h else None, best=r.best_s,
                improvements=r.strict_improvements, or_callback=r.or_accepted,
                **(service_fields(tasks[r.case],h[-1]["routes"],r.end_U) if h else {})))
    for batch,label in [("main01","Routific道路原版"),("cap_main01","Routific道路限车")]:
        folder=R165/"road"/batch
        note(label,folder/"endpoints.csv","实际道路分钟，几何计费公里。限车版借同区组缓存 ALNS；千客独立样本另见原报告。")
        df=pd.read_csv(folder/"endpoints.csv")
        if batch=="cap_main01":
            refs=pd.read_csv(R165/"road/main01/endpoints.csv")
            df=pd.concat([df,refs[refs.arm=="cached_ALNS"]])
        for r in df.itertuples(index=False):
            rows.append(endpoint(label,"原车数上限",r.N,r.case,r.seed,METHODS[r.arm],60,r.eligible,
                U=r.end_U,U60=r.U60,U45=r.U45,U15=r.U15,U30=r.U30,
                total=r.km+r.quality_loss_U+r.cold_U,km=r.km,drive=r.drive_min,quality=r.quality_loss_U,
                transport=r.km,cold=r.cold_U,vehicles=r.end_vehicles,wall=r.wall_s,first=r.first_feasible_s,
                improvements=max(0,r.accepted-1), limit=r.source_vehicle_limit))


def solomon(rows):
    src=PROJECT/"round169_solomon_full"
    note("冷链Solomon",src/"endpoints.csv","包含全部56例，9例有不可行证据。四法原批次仅抽取当前外部比较。")
    tasks={}
    for r in pd.read_csv(src/"endpoints.csv").itertuples(index=False):
        arm=METHODS[r.arm]
        if arm is None:
            continue
        h=trace(src/"full01"/f"{r.case}_{r.arm}.json.gz")["history"]
        data={}
        if h:
            if r.case not in tasks:
                c=load_config()
                tasks[r.case]=ProjectionTask(dict(case=r.case,N=100,nodes=load_original(r.case,c)["nodes"],
                    config=c,condition=dict(profile="main_Product1",minimum_quality=.8)))
            data=service_fields(tasks[r.case],h[-1]["routes"],r.U)
        for t in (5,15,30,45):
            data[f"U{t}"]=next((e["U"] for e in reversed(h) if e["elapsed_s"]<=t),None)
        rows.append(endpoint("冷链Solomon",r.family,100,r.case,r.seed,arm,60,bool(h),U=r.U,U60=r.U,
            total=r.distance_cost_U+r.quality_loss_U+r.refrigeration_cost_U,transport=r.distance_cost_U,
            cold=r.refrigeration_cost_U,quality=r.quality_loss_U,vehicles=r.vehicles,km=r.distance_km,
            wall=r.wall_s if r.status!="CERTIFIED_INFEASIBLE" else None,first=r.first_feasible_s,
            first_U=h[0]["U"] if h else None,best=r.selected_s,improvements=r.n_improving,
            or_callback=r.or_n_accepted,certified=int(r.status=="CERTIFIED_INFEASIBLE"),**data))


def athens(rows):
    label="雅典运营"
    note(label,ATHENS/"endpoints.csv","九个原始配送日，真实公斤与体积。有向道路估计与研究情景经济参数。OR组使用单独种子。")
    for r in pd.read_csv(ATHENS/"endpoints.csv").itertuples(index=False):
        h=trace(ATHENS/r.batch/f"d{r.day}_{r.traffic}_k{r.K}_{r.seed}_{r.arm}.json.gz")["history"]
        group=f"{r.traffic} / K={r.K}"+(" / OR复跑" if r.batch=="or01" else "")
        rows.append(endpoint(label,group,"63–84",r.day,r.seed,METHODS[r.arm],60,r.complete,
            U=r.U,U60=r.U,U45=r.U45,U15=next((e["U"] for e in reversed(h) if e["elapsed_s"]<=15),None),
            U30=next((e["U"] for e in reversed(h) if e["elapsed_s"]<=30),None),
            first=r.first_legal_s,first_U=r.first_legal_U,best=r.last_gain_s,wall=r.wall_s,
            quality=r.quality_loss,cold=r.cold,transport=r.km,total=r.quality_loss+r.cold+r.km,
            km=r.km,vehicles=r.vehicles,duty=r.route_minutes,min_quality=100*r.min_quality,
            max_kg=r.max_kg,max_m3=r.max_m3,limit=r.K,improvements=max(0,len(h)-1),or_callback=r.or_accepts))
    old=pd.read_csv(ATHENS/"endpoints.csv")
    fixed=PROJECT/"round167_fleet_repair"
    label="雅典四车恢复及原ALNS"
    note(label,fixed/"endpoints.csv","当前V2恢复版。只有种子74201可与第166轮4车缓存ALNS描述性匹配，批次及运行日期不同。")
    for r in pd.read_csv(fixed/"endpoints.csv").query("version=='after' and seed==74201").itertuples(index=False):
        h=trace(fixed/"paired_final"/f"d{r.day}_{r.seed}_after.json.gz")["history"]
        end=h[-1] if h else {}
        q=end.get("quality_loss_value_U"); cold=end.get("refrigeration_cost_U")
        rows.append(endpoint(label,"典型交通 / K=4 / 74201","63–84",r.day,r.seed,"MASKCO V2（四车恢复）",60,
            r.feasible,U=r.terminal_U,U60=r.terminal_U,first=r.first_s,first_U=r.first_U,wall=r.wall_s,
            km=r.km,transport=r.km,cold=cold,quality=q,total=r.km+cold+q if h else None,
            vehicles=r.vehicles,recovery=int(r.recovery_attempts>0),limit=4))
    for r in old.query("batch=='paired01' and K==4 and traffic=='mostlikely' and arm=='cached_ALNS'").itertuples(index=False):
        rows.append(endpoint(label,"典型交通 / K=4 / 74201","63–84",r.day,r.seed,"严格缓存 ALNS",60,r.complete,
            U=r.U,U60=r.U,U45=r.U45,km=r.km,transport=r.km,cold=r.cold,quality=r.quality_loss,
            total=r.km+r.cold+r.quality_loss,vehicles=r.vehicles,wall=r.wall_s,first=r.first_legal_s,
            first_U=r.first_legal_U,duty=r.route_minutes,min_quality=100*r.min_quality,limit=4))


def legacy(rows):
    source=HISTORY/"unified_external_20261120/results"
    for batch in ("benchmark01","prospective01","retail01"):
        src=source/batch/"endpoints.csv"
        label=f"历史外部档案-{batch}"
        note(label,src,"历史外部算法的同批结果。当前MASKCO V2没有在该批共跑。保留外部行，供方法覆盖与数据对照。")
        for r in pd.read_csv(src).itertuples(index=False):
            if r.method not in LEGACY:
                continue
            rows.append(endpoint(label,r.dataset,100,r.case,r.seed,r.method,60,pd.notna(r.U),
                U=r.U,U60=r.U,first_U=r.initial_U,best=r.selected_s,wall=r.wall_s,setup=r.setup_s,
                vehicles=r.vehicles,km=r.distance_km,transport=r.distance_km,quality=r.quality_loss_U,
                cold=r.refrigeration_U,total=r.distance_km+r.quality_loss_U+r.refrigeration_U,
                min_quality=r.minimum_quality*100))


def summarize(data):
    cols=["U","total","transport","cold","quality","km","vehicles","drive","duty","wait","load",
          "weighted","min_quality","q05","max_kg","max_m3","wall","setup","first","first_U","best",
          "improvements","or_callback","U5","U15","U30","U45","U60","stop","recovery","plateau"]
    for c in cols:
        if c not in data:
            data[c]=np.nan
    keys=["panel","scenario","n"]
    data["nominal"] = data.U + data.total
    data["cost_order"] = data.total/pd.to_numeric(data.n,errors="coerce")
    mask=data.n.eq("63–84")
    orders=pd.read_csv(ATHENS/"source_days.csv").set_index("day").orders
    data.loc[mask,"cost_order"]=data.loc[mask,"total"]/data.loc[mask,"case"].astype(int).map(orders)
    data["quality_value_pct"] = data.quality/data.nominal.where(data.nominal>0)*100
    data["wall_over_budget"]=(data.wall>data.budget).where(data.wall.notna() & (~data.scenario.str.endswith("/ adaptive")))
    data["service"] = data.feasible.eq(1).map({True:100.,False:np.nan})
    data["compliance"] = data["service"]
    data["on_time"] = data["service"]
    data["tardiness"] = data.feasible.eq(1).map({True:0.,False:np.nan})
    case_keys=keys+["case"]
    fields=cols+["quality_value_pct","service","compliance","on_time","tardiness","cost_order"]
    bycase=data.groupby(case_keys+["method"],as_index=False,sort=False)[fields].mean(numeric_only=True)
    means=bycase.groupby(keys+["method"],sort=False,dropna=False)[fields].mean(numeric_only=True).reset_index()
    counts=data.groupby(keys+["method"],sort=False).agg(runs=("case","size"),instances=("case","nunique"),
        eligible=("feasible","sum"),wall_n=("wall","count"),wall_p95=("wall",lambda x:x.quantile(.95)),
        wall_max=("wall","max"),wall_over_pct=("wall_over_budget",lambda x:100*x.mean()),
        first_p95=("first",lambda x:x.quantile(.95))).reset_index()
    count_extra=bycase.groupby(keys+["method"],sort=False).agg(
        std_U=("U","std"),worst_U=("U","min"),U_sample=("U","count")).reset_index()
    means=means.merge(counts,on=keys+["method"]).merge(count_extra,on=keys+["method"])
    means["FR"]=means.eligible/means.runs*100
    ext=bycase[~bycase.method.str.startswith("MASKCO")]
    best=ext.groupby(case_keys).total.min().rename("best_external").reset_index()
    scored=bycase.merge(best,on=case_keys,how="left")
    scored["reference_gap"]=(scored.total-scored.best_external)/scored.best_external.where(scored.best_external>0)*100
    means=means.merge(scored.groupby(keys+["method"]).reference_gap.agg(["mean","count"]).rename(
        columns={"mean":"reference_gap","count":"ref_gap_n"}).reset_index(),on=keys+["method"])
    pairs=[]
    for identity, block in bycase.groupby(keys,sort=False):
        target=block[block.method.str.startswith("MASKCO")]
        refs=block[~block.method.str.startswith("MASKCO")]
        for target_name,left in target.groupby("method"):
            for ref,right in refs.groupby("method"):
                pair=left.merge(right,on="case",suffixes=("_v2","_ext")).dropna(subset=["U_v2","U_ext"])
                diff=(pair.U_v2-pair.U_ext).to_numpy()
                improvement=(pair.total_ext-pair.total_v2)/pair.total_ext.where(pair.total_ext>0)*100
                rng=np.random.default_rng(20261210)
                ci=np.quantile(rng.choice(diff,(10000,len(diff))).mean(axis=1),[.025,.975]) if len(diff)>=3 else [None,None]
                pairs.append(dict(zip(keys,identity),method=target_name,ref=ref,n_pairs=len(diff),
                    delta=diff.mean() if len(diff) else None, median=np.median(diff) if len(diff) else None,
                    lower=ci[0],upper=ci[1],wins=sum(diff>.01),ties=sum(abs(diff)<=.01),losses=sum(diff<-.01),
                    improvement=improvement.mean(),worst=min(diff) if len(diff) else None))
    return means, pd.DataFrame(pairs), bycase


def main():
    rows=[]
    for add in (round165, solomon, athens, legacy):
        add(rows)
    data=pd.DataFrame(rows)
    if data.duplicated(["panel","scenario","n","case","seed","method"]).any():
        raise ValueError("Repeated endpoint identity")
    means,pairs,case=summarize(data)
    for name,table in (("methods",means),("pairs",pairs),("normalized",data),("instance_means",case)):
        table.to_csv(HERE/f"{name}.csv",index=False,encoding="utf-8-sig")
    (HERE/"sources.json").write_text(json.dumps(PATHS,ensure_ascii=False,indent=2),encoding="utf-8")
    print(len(data),len(means),len(pairs),flush=True)


if __name__ == "__main__":
    main()
