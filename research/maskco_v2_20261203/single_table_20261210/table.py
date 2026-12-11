"""Build one view of all registered 60-second external comparisons."""
from collections import Counter
import json
from pathlib import Path
from statistics import mean
import sys

from campaign import read


HERE=Path(__file__).resolve().parent
PANEL=HERE.parent/"all_panels_20261210"
OLD=HERE.parent/"final_external_20261210"
ALNS="Transportation Science, 2006"
ALNS_URL="https://doi.org/10.1287/trsc.1050.0135"
HGS="INFORMS Journal on Computing, 2024"
HGS_URL="https://doi.org/10.1287/ijoc.2023.0055"
TMLR="Transactions on Machine Learning Research, 2025"
METHODS=[
    ("MASKCO_V2","MASKCO V2（本文）","本文 · 待投稿","—","严格冷链经济搜索",""),
    ("ALNS_cached","严格缓存 ALNS",ALNS,"SJR Q1","冷链适配 · 缓存精确重插",ALNS_URL),
    ("ALNS_plus","ALNS+",ALNS,"SJR Q1","冷链适配 · 增强邻域",ALNS_URL),
    ("ALNS_legacy","ALNS（原配置）",ALNS,"SJR Q1","冷链适配 · 原始算子",ALNS_URL),
    ("VNS","VNS","Computers & Operations Research, 1997","SJR Q1","变邻域搜索 · 冷链适配","https://doi.org/10.1016/S0305-0548(97)00031-2"),
    ("OR_Tools_economic","经济 OR-Tools","Google OR-Tools Routing 官方文档","软件","经济目标适配 · 9.8.3296","https://developers.google.com/optimization/routing/vrptw"),
    ("NDS_Econ","NDS-Econ",TMLR,"SJR Q2","冻结破坏策略 · 严格经济重插","https://openreview.net/forum?id=bCmEP1Ltwq"),
    ("PyVRP_HGS","PyVRP-HGS",HGS,"CCF B · SJR Q1","HGS · 里程与制冷目标",HGS_URL),
    ("PyVRP_legacy","PyVRP（原配置）",HGS,"CCF B · SJR Q1","HGS 0.11.3 · 经济代理成本",HGS_URL),
    ("AttentionModel","Attention Model","ICLR 2019","CCF A","冷链解码 · 冻结权重","https://openreview.net/forum?id=ByxBFsRqYm"),
    ("POMO","POMO","NeurIPS 2020","CCF A","冷链多起点解码 · 冻结权重","https://proceedings.neurips.cc/paper_files/paper/2020/hash/f231f2107df69eab0a3862d50018a9b2-Abstract.html"),
    ("DeepACO","DeepACO","NeurIPS 2023","CCF A","冷链神经蚁群 · 冻结权重","https://proceedings.neurips.cc/paper_files/paper/2023/hash/883105b282fe15275991b411e6b200c5-Abstract-Conference.html"),
    ("MVMoE","MVMoE","ICML 2024","CCF A","多变体模型 · 冻结权重","https://proceedings.mlr.press/v235/zhou24c.html"),
    ("RouteFinder","RouteFinder",TMLR,"SJR Q2","多变体模型 · 冻结权重","https://openreview.net/forum?id=QzGLoaOPiY"),
    ("CaDA","CaDA","ICML 2025","CCF A","约束注意力模型 · 冻结权重","https://proceedings.mlr.press/v267/li25bi.html"),
    ("CaR","CaR","ICLR 2026","CCF A","构造与改进 · 冻结权重","https://openreview.net/forum?id=raDFGuQxvD"),
    ("RRNCO","RRNCO","ICLR 2026","CCF A","道路感知模型 · 冻结权重","https://openreview.net/forum?id=sKvo9ZZfpe"),
    ("VROOM","VROOM","ROADEF 2026（会议摘要）","CCF 未列","原生引擎 · pyvroom 1.15.2","https://roadef2026.sciencesconf.org/684732/document"),
    ("jsprit","jsprit","GraphHopper jsprit 官方项目","软件","原生引擎 · 2.0.0","https://github.com/graphhopper/jsprit"),
    ("VRP pragmatic","VRP pragmatic","Rosomaxa / VRP Solver 软件档案","软件","原生引擎 · vrp-cli 1.22.1","https://reinterpretcat.github.io/vrp/internals/development/structure.html"),
    ("PyVRP-ILS","PyVRP-ILS","PyVRP 0.13.1 官方发布","软件","原生迭代局部搜索 · 0.13.1","https://github.com/PyVRP/PyVRP/releases/tag/v0.13.1"),
    ("Timefold","Timefold","Timefold Solver 官方文档","软件","严格冷链约束与净效益 · 1.35.0","https://timefold.ai/blog/vrp-tw-quickstart"),
]


def panel(group,sizes,display):
    return [(group,n,None,f"{display} · {n} 客") for n in sizes]


GROUPS=[
    *panel("XLTW",(100,500,1000),"XLTW"),
    *panel("XLTW独立500",(500,),"XLTW 独立"),
    *(("Solomon",100,f,f"Solomon · {f}") for f in ("C1","C2","R1","R2","RC1","RC2")),
    *panel("Routific几何",(100,500,1000),"Routific 几何"),
    *panel("Routific道路限车",(100,500,1000),"Routific 道路限车"),
    ("雅典四车",None,None,"雅典 · 原四车"),
]


def avg(vals):
    nums=[v for v in vals if v is not None]
    return mean(nums) if nums else None


def detail(batch, pairs, expected, references):
    valid=[r for r in batch if r["status"]=="FEASIBLE"]
    score=[r["terminal_score"] for r in valid]
    costs=[s["equivalent_loss_cost_U"] for s in score]
    fridge=[s["refrigeration_cost_U"] for s in score]
    loss=[s["quality_loss_value_U"] for s in score]
    gaps=[(r["terminal_score"]["equivalent_loss_cost_U"]/references[r["case"]]-1)*100 for r in valid
          if references.get(r["case"],0)>0]
    def metric(label, values, unit=""):
        x=avg(values)
        return f"{label} {x:,.2f}{unit}" if x is not None else None
    fs=avg(r["history"][0]["elapsed_s"] for r in valid)
    markers=Counter(r["final_origin"] for r in valid if r.get("final_origin"))
    fields=[f"收据 {len(batch)}/{expected}，严格可行 {len(valid)}/{expected}，共同可行 {pairs}",
            f"已证不可行 {sum(r['status']=='CERTIFIED_INFEASIBLE' for r in batch)} 例",
            f"已识别仅保留公共初解 {markers['common_feasible_opening']} 例" if markers else None,
            f"首个可行解平均 {fs:.3f} s" if fs is not None else None,
            metric("相对该例60秒最佳实测经济损失",gaps,"%"),
            metric("经济损失",costs," U"),
            metric("里程费用",(c-h-f for c,h,f in zip(costs,loss,fridge))," U"),
            metric("制冷费用",fridge," U"),metric("货值折损",loss," U"),
            metric("路径长度",(s.get("distance_km") for s in score)," km"),
            metric("车数",(s.get("used_vehicles") for s in score)),
            metric("最低到货品质",((s.get("minimum_quality") or 0)*100 for s in score if s.get("minimum_quality") is not None),"%")]
    return "\n".join(field for field in fields if field)


def main(paths):
    cases=json.loads((PANEL/"panel.json").read_text(encoding="utf-8"))
    info={r["case"]:r for r in cases}
    sources=[OLD/"endpoints_compact.json.gz",PANEL/"main60_compact.json.gz",
             PANEL/"road60_compact.json.gz",PANEL/"vroom60_recovery_compact.json.gz",*paths]
    roster={m[0] for m in METHODS}
    results={}
    for source in sources:
        for r in read(source):
            k=(r["arm"],r["case"])
            if k in results or r["case"] not in info or r["arm"] not in roster or r["budget_s"]!=60 or r["seed"]!=74701:
                raise ValueError((source,k))
            if r["status"]=="FEASIBLE" and (not r["history"] or abs(r["history"][-1]["U"]-r["terminal_U"])>1e-7 or
                                          r["history"][-1]["elapsed_s"]>60+1e-8):
                raise ValueError(f"Invalid timed endpoint {k}")
            results[k]=r
    data, notes, columns, highlights=[],[],[],[]
    selected=0
    pools=[]
    for group,n,f,title in GROUPS:
        cases_for=[r["case"] for r in cases if r["group"]==group and (n is None or r["N"]==n)
                   and (f is None or r["family"]==f)]
        pools.append(cases_for)
        selected+=len(cases_for)
        columns.append(f"{title}（{len(cases_for)} 例）")
    if selected!=len(cases) or len(set(c for pool in pools for c in pool))!=len(cases):
        raise ValueError("Panel groups must partition the registered instances")
    references={}
    for c in info:
        benchmark=[results[m,c] for m in roster if (m,c) in results]
        losses=[r["terminal_score"]["equivalent_loss_cost_U"] for r in benchmark if r["status"]=="FEASIBLE"]
        if len(benchmark)==len(roster) and losses:
            references[c]=min(losses)
    for method,display,venue,grade,recipe,source in METHODS:
        row=[display,recipe,venue,grade]
        note=[]
        for i,pool in enumerate(pools):
            batch=[results[method,c] for c in pool if (method,c) in results]
            audit={r["case"]:r for r in batch if r["status"]=="FEASIBLE"}
            paired=[results["MASKCO_V2",c]["terminal_U"]-r["terminal_U"] for c,r in audit.items()
                    if ("MASKCO_V2",c) in results and results["MASKCO_V2",c]["status"]=="FEASIBLE"]
            wins=sum(x>.01 for x in paired)
            losses=sum(x<-.01 for x in paired)
            complete=len(batch)==len(pool)
            valid=len(audit)
            wall=avg(r["wall_s"] for r in batch if r["status"]!="CERTIFIED_INFEASIBLE")
            row.extend([avg(r["terminal_U"] for r in audit.values()) if complete and valid else
                        "—" if complete else f"{len(batch)}/{len(pool)}",
                        valid/len(pool) if complete else "待齐",
                        avg(paired) if complete and paired and method!="MASKCO_V2" else "—",
                        f"{wins}/{len(paired)-wins-losses}/{losses}" if complete and paired and method!="MASKCO_V2" else "—",
                        wall if complete and wall is not None else "—"])
            note.append(detail(batch,len(paired),len(pool),references if complete else {}))
        data.append(row)
        notes.append(dict(link=source,groups=note))
    for i,pool in enumerate(pools):
        col=4+5*i
        profit=[r[col] for r in data]
        fr=[r[col+1] for r in data]
        if all(isinstance(v,(float,int)) for v in profit+fr) and len(set(fr))==1:
            highlights.extend([j,col] for j,value in enumerate(profit) if abs(value-max(profit))<.005)
    counts=dict(Counter(r["status"] for r in results.values()))
    result=dict(completed=len(results),expected=len(cases)*len(METHODS),counts=counts,
                columns=columns,rows=data,notes=notes,highlights=highlights)
    (HERE/"table_data.json").write_text(json.dumps(result,ensure_ascii=False,allow_nan=False),encoding="utf-8")
    print(f"{len(results)}/{result['expected']}",counts)


if __name__=="__main__":
    main([Path(p) for p in sys.argv[1:]])
