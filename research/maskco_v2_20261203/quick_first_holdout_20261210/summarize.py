"""Verify all paired endpoints and report the untouched thousand-customer panel."""
from collections import Counter
import gzip
import json
from pathlib import Path
from statistics import mean, median

import numpy as np
import pandas as pd


HERE=Path(__file__).resolve().parent
PAPER=HERE.parent.parent/"paper_preparation_20261023/bottleneck_plan"
QUICK,FROZEN,ALNS="V2_quick_first","MASKCO_V2","ALNS_cached"
METHODS=(QUICK,FROZEN,ALNS)
SEEDS=(74821,74822)
CAPS=(5,10,30,60)
SOURCES=("全部外测","XLTW-Test","Routific derived return bound")
LABELS={QUICK:"快首解",FROZEN:"冻结 V2",ALNS:"严格缓存 ALNS",
        "Routific derived return bound":"Routific 衍生回仓界"}


def registry_gh():
    path=PAPER/"unified_external_20261120/new_panel/selection.json"
    data=json.loads(path.read_text(encoding="utf-8"))["gh"]
    def prior(node):
        if isinstance(node,dict):
            if node.get("prior_mother") is True and node.get("raw"):
                yield node["raw"]
            for item in node.values():
                yield from prior(item)
        elif isinstance(node,list):
            for item in node:
                yield from prior(item)
    return set(prior(data))


def read():
    panel=json.loads((HERE/"holdout_panel.json").read_text(encoding="utf-8"))
    with gzip.open(HERE/"receipts.json.gz","rt",encoding="utf-8") as stream:
        result=json.load(stream)
    all_rows=result["endpoints"]
    indexed={(r["case"],r["seed"],r["budget_s"],r["arm"]):r for r in all_rows}
    keys={(r["case"],s,t,m) for r in panel for s in SEEDS for t in CAPS for m in METHODS}
    state=result["state"]
    if indexed.keys()!=keys or len(all_rows)!=len(keys) or state["completed"]!=len(keys) or any(state["returncodes"]):
        raise ValueError("The raw method×case×seed×budget panel is incomplete")
    for case,seed,t,_ in keys:
        if len({indexed[case,seed,t,m]["cpu"] for m in METHODS})!=1:
            raise ValueError("Cross-core method comparison")
    geometry=registry_gh()
    rejected=[r for r in panel if r["source"]=="Homberger" and r["mother"].upper() in geometry]
    included={r["case"]:r for r in panel if r not in rejected}
    result=[]
    for raw in all_rows:
        if raw["status"]=="FEASIBLE":
            if (not 0<raw["first_s"]<=raw["last_s"]<=raw["budget_s"] or
                raw["audit"]["states"]!=len(raw["history"]) or raw["terminal_U"]!=raw["terminal_score"]["net_benefit_U"] and
                abs(raw["terminal_U"]-raw["terminal_score"]["net_benefit_U"])>1e-6):
                raise ValueError(("Invalid replay",raw["case"],raw["arm"]))
        elif raw["terminal_U"] is not None or raw["history"]:
            raise ValueError("No-feasible cell has a terminal solution")
        if raw["case"] not in included:
            continue
        result.append({k:v for k,v in raw.items() if k not in ("terminal_score","terminal_routes","history","construct_stats","audit")}
                      |dict(loss_U=(raw["terminal_score"] or {}).get("equivalent_loss_cost_U")))
    (HERE/"analysis_membership.json").write_text(json.dumps(dict(
        eligible=list(included),excluded=[dict(case=r["case"],mother=r["mother"],reason="Historical geometry registry") for r in rejected],
        raw_endpoints=len(keys),included_endpoints=len(result)),ensure_ascii=False,indent=2),encoding="utf-8")
    return pd.DataFrame(result),included,rejected


def bootstrap(df):
    rng=np.random.default_rng(74821)
    draws=np.zeros(20000)
    for _,s in df.groupby("source"):
        v=s["loss_increase_pct"].to_numpy()
        draws+=rng.choice(v,(len(draws),len(v)),replace=True).sum(axis=1)
    return np.quantile(draws/len(df),[.025,.975]).tolist()


def groups(df):
    return [(SOURCES[0],df),*((g,df[df.source==g]) for g in SOURCES[1:])]


def paired(df,left,right):
    c=["case","seed","source"]
    a=df[df.arm==left].set_index(c)
    b=df[df.arm==right].set_index(c)
    out=pd.DataFrame(dict(delta_U=a.terminal_U-b.terminal_U,delta_first_s=a.first_s-b.first_s,
                         loss_increase_pct=100*(a.loss_U-b.loss_U)/b.loss_U,
                         first_gain_pct=100*(b.first_s-a.first_s)/b.first_s))
    return out.reset_index()


def head_cell(row):
    first=f'{row["first_mean_s"]:.3f} / {row["first_median_s"]:.3f}' if row["first_mean_s"] is not None else "—"
    value=f'{row["mean_U"]:,.2f}' if row["mean_U"] is not None else "—"
    return f'{row["feasible"]}/{row["n"]} · {first} · {value}'


def stat_lines(data):
    summary=[]
    paired_rows=[]
    for source,g in groups(data):
        for t,d in g.groupby("budget_s"):
            for arm,q in d.groupby("arm"):
                f=q[q.status=="FEASIBLE"]
                med=median(f.first_s) if len(f) else None
                summary.append(dict(source=source,budget_s=int(t),method=arm,n=len(q),feasible=len(f),
                       first_mean_s=mean(f.first_s) if len(f) else None,first_median_s=med,
                       first_max_s=max(f.first_s) if len(f) else None,mean_U=mean(f.terminal_U) if len(f) else None,
                       mean_measured_wall_s=mean(q.wall_s),max_measured_wall_s=max(q.wall_s)))
            for arm in (FROZEN,ALNS):
                frame=paired(d,QUICK,arm)
                v=frame.delta_U.dropna()
                first=frame.delta_first_s.dropna()
                paired_rows.append(dict(source=source,budget_s=int(t),baseline=arm,pairs=len(v),
                    win=int((v>.01).sum()),tie=int((v.abs()<=.01).sum()),loss=int((v<-.01).sum()),
                    median_first_change_s=median(first) if len(first) else None,mean_delta_U=mean(v) if len(v) else None,
                    mean_loss_increase_pct=mean(frame.loss_increase_pct.dropna()) if len(v) else None))
    return summary,paired_rows


def main():
    data,members,excluded=read()
    data.to_csv(HERE/"逐运行结果.csv",index=False,encoding="utf-8-sig")
    summary,paired_rows=stat_lines(data)
    pd.DataFrame(summary).to_csv(HERE/"三法四预算汇总.csv",index=False,encoding="utf-8-sig")
    pd.DataFrame(paired_rows).to_csv(HERE/"同步预算配对.csv",index=False,encoding="utf-8-sig")
    sixty=data[data.budget_s==60]
    comparisons=paired(sixty,QUICK,FROZEN)
    comparisons=comparisons.groupby(["case","source"],as_index=False).agg(
        paired_seeds=("delta_U","count"),delta_U=("delta_U","mean"),
        first_change_s=("delta_first_s","mean"),loss_increase_pct=("loss_increase_pct","mean"),
        first_gain_pct=("first_gain_pct","mean"))
    comparisons.to_csv(HERE/"60秒逐母例配对.csv",index=False,encoding="utf-8-sig")
    complete=comparisons[comparisons.paired_seeds==2]
    ci=bootstrap(complete)
    coverage_at05={k:sum(r["feasible"] for r in summary if r["source"]=="全部外测" and r["budget_s"]==5 and r["method"]==k)
                   for k in METHODS}
    origin=sixty[sixty.arm==QUICK].first_origin.value_counts().to_dict()
    sources={}
    for name,g in groups(complete):
        u=g.delta_U
        sources[name]=dict(mothers=len(g),delta_U=float(u.mean()),wins=int((u>.01).sum()),
            ties=int((u.abs()<=.01).sum()),losses=int((u<-.01).sum()),loss_pct=float(g.loss_increase_pct.mean()),
            first_median_s=float(g.first_change_s.median()),first_gain_pct=float(g.first_gain_pct.mean()),
            faster=int((g.first_change_s<0).sum()))
    overall=sources["全部外测"]
    integrity=len(complete)==len(members)
    broad=all(sources[g]["first_median_s"]<0 for g in SOURCES[1:])
    gate=integrity and ci[1]<=.25 and coverage_at05[QUICK]>=coverage_at05[FROZEN] and broad
    names=list(members)
    outcomes=dict(pooled_60=overall,by_source_60=sources,ci_loss_pct=ci,coverage_5=coverage_at05,
                  first_origins=origin,status_counts=dict(Counter(data.status)),
                  full_scope=len(names),baselines=paired_rows,metrics=summary,select_global=gate)
    (HERE/"decision.json").write_text(json.dumps(outcomes,ensure_ascii=False,indent=2,allow_nan=False),encoding="utf-8")
    index={(r["source"],r["budget_s"],r["method"]):r for r in summary}
    main_lines=[
        "# Routific 快首解方案的千客外测",
        "",
        f"新外测使用 {len(members)} 个未参与开发的千客母例，两种子。正式分析归并为 {len(data)} 个端点。",
        f"另有 {len(excluded)} 个 Homberger 母例属于此前登记的几何，排除在外测效应之外。",
        "",
        "每格依次为严格可行数、成功例首解均值／中位数（秒）及可行例平均净效益（U）。分母含预算内未找到可行解的运行。",
        "",
        "| 数据来源 | 预算 s | 快首解 | 冻结 V2 | 严格缓存 ALNS |",
        "|---|---:|---:|---:|---:|",
    ]
    for source in SOURCES:
        for b in CAPS:
            cells=" | ".join(head_cell(index[source,b,m]) for m in METHODS)
            main_lines.append(f"| {LABELS.get(source,source)} | {b} | {cells} |")
    main_lines.extend(["","## 配对的 60 秒结果","",
        "| 数据来源 | 母例数 | 快首解相对 V2 的首解变化中位数 s | 净效益差 U | 母例胜/平/负 | 损失增幅 % |",
        "|---|---:|---:|---:|---:|---:|"])
    for source in SOURCES:
        d=sources[source]
        main_lines.append(f'| {LABELS.get(source,source)} | {d["mothers"]} | {d["first_median_s"]:+.3f} | '
                          f'{d["delta_U"]:+,.2f} | {d["wins"]}/{d["ties"]}/{d["losses"]} | {d["loss_pct"]:+.3f} |')
    main_lines.extend(["",f"两种子先在母例内平均。全外测 60 秒经济损失增幅的分来源整簇重采样 95% 描述区间为 "
        f"**[{ci[0]:+.3f}%, {ci[1]:+.3f}%]**，预设保留门槛为 +0.25%。"
        f"快首解提交率在 5 秒为 {coverage_at05[QUICK]}，冻结 V2 为 {coverage_at05[FROZEN]}，严格缓存 ALNS 为 {coverage_at05[ALNS]}。"
        "不同来源可行例平均净效益受到原始规模、货值与路线结构影响，版本判断以同例配对为准。","",
        "[三法四预算汇总](三法四预算汇总.csv) · [所有预算配对](同步预算配对.csv) · [逐运行结果](逐运行结果.csv) · [60 秒逐母例](60秒逐母例配对.csv)"])
    (HERE/"外测结果.md").write_text("\n".join(main_lines)+"\n",encoding="utf-8")
    print(json.dumps(dict(cells=len(data),excluded=[r["mother"] for r in excluded],
                          pooled_60=overall,by_source_60=sources,ci_loss_pct=ci,coverage_5=coverage_at05,
                          select_global=gate),ensure_ascii=False))


if __name__=="__main__":
    main()
