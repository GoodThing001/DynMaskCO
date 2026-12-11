"""Build an AIC-style method-by-dataset comparison from this campaign's receipts."""
import gzip
import json
import csv
from io import BytesIO
from pathlib import Path
from zipfile import ZipFile

import numpy as np

from run import ARMS
from legacy import METHODS


HERE = Path(__file__).resolve().parent
NAMES = dict(zip(ARMS, ("MASKCO V2（本文）", "严格缓存 ALNS", "增强 ALNS", "NDS-Econ",
                       "PyVRP-HGS 冷链适配", "经济 OR-Tools")))
ARCHIVE = ("ALNS（历史适配）", "VNS", "CaR", "DeepACO", "POMO", "AttentionModel", "RouteFinder", "CaDA",
           "MVMoE", "RRNCO", "PyVRP（历史适配）")
NAMES.update(zip(METHODS,ARCHIVE))
MAIN = [("XLTW", n, f"XLTW · {n} 客") for n in (100,500,1000)]
FIELD = [("Routific几何", n, f"Routific 几何 · {n} 客") for n in (100,500,1000)]
CONFIRM = [("XLTW独立500",500,"独立 XLTW · 500 客"), ("Solomon",100,"冷链 Solomon · 100 客")]
FAMILIES = [("Solomon",100,x) for x in ("C1","C2","R1","R2","RC1","RC2")]
ROUTES = [("Routific道路限车", n, f"Routific 道路限车 · {n} 客") for n in (100,500,1000)]
ROUTES += [("雅典四车",0,"雅典典型交通 · 四车")]
ROAD_ARMS = ("MASKCO_V2","ALNS_cached","OR_Tools_economic")
MEASURES = ("净效益 U ↑", "经济损失 U ↓", "严格 FR % ↑", "首次可行 s ↓", "墙钟 P95 s ↓", "完成 / 计划")


def mean(values):
    return float(np.mean(values)) if len(values) else None


def panel(rows, group, n, label):
    return [x for x in rows if x["group"] == group and (not n or x["N"] == n)
            and (label not in {x[2] for x in FAMILIES} or x.get("family") == label)]


def metrics(records, scheduled):
    feasible = [r for r in records if r["status"] == "FEASIBLE"]
    complete = len(records) == scheduled
    walls = [r["wall_s"] for r in records if r["status"] != "CERTIFIED_INFEASIBLE"]
    return [mean([r["terminal_U"] for r in feasible]),
            mean([r["terminal_score"]["equivalent_loss_cost_U"] for r in feasible]),
            100*len(feasible)/scheduled if complete else None,
            mean([r["history"][0]["elapsed_s"] for r in feasible]),
            float(np.quantile(walls,.95)) if walls else None, f"{len(records)}/{scheduled}"]


def upper_bounds():
    directory = HERE.parent/"round165/bounds"
    index = {}
    for name in ("fresh_gaps.csv","field_gaps.csv","fragments/gap100.csv"):
        with (directory/name).open(encoding="utf-8-sig",newline="") as stream:
            for r in csv.DictReader(stream):
                try:
                    value=float(r["benefit_upper_U"])
                except ValueError:
                    continue
                index[r["case"]]=min(value,index.get(r["case"],value))
    return index


def main():
    rows = json.loads((HERE/"panel.json").read_text(encoding="utf-8"))
    operating=HERE/"operating_road60"
    road_planned=operating.is_dir()
    dwell = {}
    if road_planned:
        for r in json.loads((HERE.parent/"round165/road/panel.json").read_text(encoding="utf-8")):
            name="road_"+r["case"]
            rows.append(dict(case=name,N=r["N"],group="Routific道路限车"))
            dwell[name]=sum(order[6] for order in r["nodes"][1:])
        with (HERE.parent/"round166_athens/source_days.csv").open(encoding="utf-8-sig",newline="") as f:
            for row in csv.DictReader(f):
                rows.append(dict(case="road_athens_day_"+row["day"],N=int(row["orders"]),group="雅典四车"))
        from openpyxl import load_workbook
        path=HERE.parent/"round165/data_scope/original/athens_15310106.zip"
        with ZipFile(path) as z:
            source=load_workbook(BytesIO(z.read("orders/orders.xlsx")),data_only=True,read_only=True)
            for day in range(1,10):
                items=iter(source[f"Day {day}"].values)
                header=next(items)
                mass,time=header.index("NODE_ID"),header.index("SERVICE_TIME")
                dwell[f"road_athens_day_{day}"]=sum(row[time] for row in items if isinstance(row[mass],(int,float)))
            source.close()
    available = {}
    raw = []
    compact = HERE/"endpoints_compact.json.gz"
    if compact.exists():
        with gzip.open(compact,"rt",encoding="utf-8") as f:
            endpoints = json.load(f)["endpoints"]
    else:
        endpoints = []
        for path in sorted([*(HERE/"run01").glob("*.json.gz"),*(HERE/"legacy60").glob("*.json.gz")]):
            with gzip.open(path, "rt", encoding="utf-8") as stream:
                endpoints.append(json.load(stream))
    for path in sorted(operating.glob("*.json.gz")):
        try:
            with gzip.open(path,"rt",encoding="utf-8") as stream:
                endpoints.append(json.load(stream))
        except (EOFError,gzip.BadGzipFile,json.JSONDecodeError):
            if (operating/"receipt.json").is_file():
                raise
    for r in endpoints:
        assert r["budget_s"] == 60
        score = r.get("terminal_score") or {}
        route = r.get("route_metrics") or {}
        if r["case"] in dwell and score:
            nominal=r["terminal_U"]+score["equivalent_loss_cost_U"]
            route["weighted_quality"]=1-score["quality_loss_value_U"]/nominal
            route["waiting_min"]=max(0,route["route_min"]-route["drive_min"]-dwell[r["case"]])
            r["route_metrics"]=route
        h = r["history"]
        w = r["wall_s"] if r["status"] != "CERTIFIED_INFEASIBLE" else None
        k = (r["case"],r["arm"])
        if k in available:
            raise ValueError(f"Duplicate comparison endpoint: {k}")
        available[k] = r
        raw.append([r["case"], r["group"], r["family"], r["N"], NAMES[r["arm"]], r["seed"],r.get("cpu"),r["status"],
                    r["terminal_U"], score.get("equivalent_loss_cost_U"), score.get("quality_loss_value_U"),
                    score.get("refrigeration_cost_U"), (score["equivalent_loss_cost_U"]-score["quality_loss_value_U"]-
                                                       score["refrigeration_cost_U"]) if score else None,
                    route.get("km"),route.get("vehicles"),route.get("waiting_min"),route.get("drive_min"),
                    route.get("route_min"),route.get("mean_load"),route.get("weighted_quality"),route.get("min_quality"),
                    h[0]["elapsed_s"] if h else None, h[-1]["elapsed_s"] if h else None, w,
                    *[next((e["U"] for e in reversed(h) if e["elapsed_s"] <= t),None) for t in (5,15,30,45,60)]])

    def group_table(title, groups):
        names = [x[2] for x in groups]
        stats = []
        for arm in (ROAD_ARMS if groups==ROUTES else (*ARMS,*METHODS)):
            family = "本文方法" if arm=="MASKCO_V2" else "百客外部" if arm in METHODS else "三档外部"
            line = [NAMES[arm],family]
            for group in groups:
                if arm in METHODS and group[1]!=100:
                    line.extend([None]*(len(MEASURES)-1)+["百客适配"])
                    continue
                pool = panel(rows,*group)
                records = [available[r["case"],arm] for r in pool if (r["case"],arm) in available]
                line.extend(metrics(records,len(pool)))
            stats.append(line)
        return dict(name=title, groups=names, rows=stats, headers=list(MEASURES))

    pair, operations, proofs, convergence = [], [], [], []
    upper=upper_bounds()
    for group in MAIN+FIELD+CONFIRM+FAMILIES+(ROUTES if road_planned else []):
        pool = panel(rows,*group)
        arms=ROAD_ARMS if group in ROUTES else (*ARMS,*(METHODS if group[1]==100 else ()))
        for arm in arms:
            sample=[available[r["case"],arm] for r in pool if (r["case"],arm) in available and
                    available[r["case"],arm]["status"]=="FEASIBLE"]
            losses=[r['terminal_score']['equivalent_loss_cost_U'] for r in sample]
            quality=[r['terminal_score']['quality_loss_value_U'] for r in sample]
            cold=[r['terminal_score']['refrigeration_cost_U'] for r in sample]
            transport=[l-q-c for l,q,c in zip(losses,quality,cold)]
            values=[r['terminal_U'] for r in sample]
            rr=[r.get('route_metrics',{}) for r in sample]
            kpi=[mean([r[k] for r in rr if k in r]) for k in ('vehicles','km','drive_min','waiting_min','route_min',
                                                             'mean_load','weighted_quality','min_quality')]
            references={}
            gaps=[]
            for r in sample:
                refs=[available[r['case'],m]['terminal_score']['equivalent_loss_cost_U'] for m in arms[1:]
                      if (r['case'],m) in available and available[r['case'],m]['status']=='FEASIBLE']
                if refs and min(refs)>0:
                    references[r['case']] = min(refs)
                    u=r['terminal_score']['equivalent_loss_cost_U']
                    gaps.append(100*(u-min(refs))/min(refs))
            operations.append([group[2],NAMES[arm],len(sample),mean(losses),mean(transport),mean(cold),mean(quality),
                               mean([100*q/(v+l) for q,v,l in zip(quality,values,losses) if v+l>0]),
                               mean([loss/r['N'] for loss,r in zip(losses,sample)]),
                               *kpi,mean(gaps),len(references),float(np.std(values,ddof=1)) if len(values)>1 else None,
                               float(np.std(losses,ddof=1)) if len(losses)>1 else None,min(values) if values else None])
            traces=[r['history'] for r in sample]
            curve=[]
            for when in (5,15,30,45,60):
                scores=[next((e['U'] for e in reversed(trace) if e['elapsed_s']<=when),None) for trace in traces]
                scores=[u for u in scores if u is not None]
                curve.extend((mean(scores),len(scores)))
            first=[trace[0]['elapsed_s'] for trace in traces]
            convergence.append([group[2],NAMES[arm],len(traces),mean(first),
                                float(np.quantile(first,.95)) if first else None,
                                mean([trace[0]['U'] for trace in traces]), mean([r['wall_s'] for r in sample]),*curve])
            comparable=[(r['terminal_U'],upper[r['case']],loss) for r,loss in zip(sample,losses) if r['case'] in upper]
            if comparable:
                gaps_U=[bound-feasible for feasible,bound,_ in comparable]
                if min(gaps_U)<-1e-6:
                    raise ValueError(f"Feasible value exceeds its certified upper bound: {group[2]} {arm}")
                proofs.append([group[2],NAMES[arm],len(comparable),mean([u for u,_,_ in comparable]),
                               mean([ub for _,ub,_ in comparable]),mean(gaps_U),
                               mean([100*gap/loss for gap,(_,_,loss) in zip(gaps_U,comparable) if loss>0])])
        for arm in arms[1:]:
            v2 = {r["case"]:available[r["case"],ARMS[0]] for r in pool if (r["case"],ARMS[0]) in available}
            ref = {r["case"]:available[r["case"],arm] for r in pool if (r["case"],arm) in available}
            comparable = [(v2[k],ref[k]) for k in sorted(set(v2) & set(ref))
                          if v2[k]["status"]==ref[k]["status"]=="FEASIBLE"]
            d = np.asarray([a["terminal_U"]-b["terminal_U"] for a,b in comparable])
            if len(d) >= 3:
                ci = np.quantile(np.random.default_rng(74701).choice(d,(10000,len(d))).mean(axis=1),[.025,.975]).tolist()
            else:
                ci=[None,None]
            pair.append([group[2],NAMES[arm],len(v2),len(ref),len(d),mean(d),*ci,
                         int(sum(d>.01)) if len(d) else None,int(sum(abs(d)<=.01)) if len(d) else None,
                         int(sum(d<-.01)) if len(d) else None,min(d).item() if len(d) else None])
    remote=[r for r in rows if not r["case"].startswith("road_")]
    metrics_60 = lambda arm: sum(method==arm and not case.startswith("road_") for case,method in available)
    identity = [[NAMES[arm], "服务器三档", "100/500/1000", "固定 60 秒", f"{metrics_60(arm)}/{len(remote)}"] for arm in ARMS]
    n100=sum(r["N"]==100 for r in remote)
    identity.extend([[NAMES[arm], "恢复原适配", "100", "固定 60 秒", f"{metrics_60(arm)}/{n100}"] for arm in METHODS])
    if road_planned:
        for arm in ROAD_ARMS:
            actual=sum(method==arm and case.startswith("road_") for case,method in available)
            identity.append([NAMES[arm], "道路限车 · 本机", "63–1000", "固定 60 秒", f"{actual}/{len(rows)-len(remote)}"])
    def matrix(name, labels, data):
        return dict(name=name, headers=labels, rows=data)
    result = dict(completed=len(available), expected=len(remote)*len(ARMS)+n100*len(METHODS)+(len(rows)-len(remote))*len(ROAD_ARMS),
        sheets=[group_table("主流方法性能对比",MAIN),group_table("跨来源和确认",FIELD+CONFIRM),
                group_table("Solomon六类",FAMILIES),
                *([group_table("道路限车对比",ROUTES)] if road_planned else []),
                matrix("V2对外配对",["面板","外部方法","V2完成","外部完成","共同可行","平均 ΔU","95%区间下界","95%区间上界","胜","平","负","最差 ΔU"],pair),
                matrix("路线和成本",["面板","方法","合法例数","经济损失 U","运输费 U","制冷费 U","品质折损 U",
                                     "货值折损 %","每客经济损失 U","车辆数","距离 km","行驶 min","等待 min","路线 min","平均载重率",
                                     "货量加权品质","最低品质","当批外部参考 RPD %","参考样本数","净效益标准差 U","损失标准差 U","最低净效益 U"],operations),
                matrix("可证界差距",["面板","方法","有界合法例数","平均净效益 U","平均可证上界 U",
                                       "平均最多可再提高 U","原损失最多可降 %"],proofs),
                matrix("质量与用时",["面板","方法","合法例数","平均首次可行 s","首可行 P95 s","平均首解 U","平均实际返回 s",
                                      *[label for t in (5,15,30,45,60) for label in (f"{t}秒净效益 U",f"{t}秒例数")]],convergence),
                matrix("逐次运行",["实例","面板","类别","客数","方法","种子","物理核","状态","净效益 U","经济损失 U",
                                 "品质折损 U","制冷费 U","运输费 U","总距离 km","车辆数","等待 min","行驶 min","路线 min",
                                 "平均载重率","货量加权品质","最低品质","首次可行 s","终值达成 s","返回墙钟 s",
                                 "5秒净效益 U","15秒净效益 U","30秒净效益 U","45秒净效益 U","60秒净效益 U"],raw),
                matrix("方法覆盖",["方法","范围","规模","预算口径","完成 / 计划"],identity),
                matrix("指标说明",["指标或面板","解释"],[
                    ["净效益与经济损失","净效益越高越好。经济损失等于运输费、制冷费及品质折损。"],
                    ["严格可行率","从全部计划案例计算，包含在原冷链约束下有不可行证书的9个Solomon时窗情景。"],
                    ["固定60秒","从传入原始客户后开始，记录60秒内已有的合法终点。通用准备时间及提交后复算单列。"],
                    ["完成 / 计划","终点收据数除以计划运行数。部分完成时，净效益等统计只涵盖已返回的可行实例。"],
                    ["墙钟P95","静态求解实际返回用时的95%分位数。已证无解实例不进入求解用时。"],
                    ["胜／平／负","同例合法终点差。净效益差在±0.01 U内计为平。区间为可比案例重采样的描述性范围。"],
                    ["样本范围","XLTW各档使用8母例的既定前缀。500客确认使用额外30母例。Routific几何投影是不同来源。"],
                    ["适配边界","11项历史对照冻结为百客适配；主批三档保留五项已验证可变规模的外部对照。"],
                    ["道路限车","保留Routific有向分钟和原始车数。雅典用典型交通、四车压力情景、原始里程、载重和体积。该批同机Windows CPU，时延与服务器批次分面报告。"],
                    ["求解器版本","服务器 Xeon 8455C CPU，OR-Tools 9.8.3296，PyVRP 0.11.3。Windows 道路批 OR-Tools 9.11.4210。"],
                    ["Solomon几何","六类56个时窗情景共4种坐标布局。按类报已测成绩。"],
                    ["近期工作簿来源","版式借鉴给定的模型数据表，研究数据来自本项目运行收据。"],
                ])])
    (HERE/"table_data.json").write_text(json.dumps(result,ensure_ascii=False,allow_nan=False),encoding="utf-8")
    print(f"{len(available)}/{result['expected']} registered 60-second endpoints")


if __name__=="__main__":
    main()
