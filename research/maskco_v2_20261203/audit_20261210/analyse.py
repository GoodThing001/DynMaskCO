"""Reconcile the 60-second comparison and generate paper-ready audit tables."""
from collections import Counter
import json
from pathlib import Path
import sys

import numpy as np
import pandas as pd
from scipy.stats import binomtest, rankdata, shapiro, wilcoxon


HERE = Path(__file__).resolve().parent
ROOT = HERE.parent
TABLE = ROOT / "single_table_20261210"
sys.path.insert(0, str(TABLE))
from table import GROUPS, METHODS, OLD, PANEL, read

V2 = "MASKCO_V2"
CACHED = "ALNS_cached"
TIMES = (0.1,0.5,1,5,10,30,60)
NAMES = {r[0]:r[1] for r in METHODS}


def combine():
    sources = [OLD/"endpoints_compact.json.gz", PANEL/"road60_compact.json.gz",
               PANEL/"main60_compact.json.gz", PANEL/"vroom60_recovery_compact.json.gz",
               *(TABLE/f"{batch}_compact.json.gz" for batch in ("batch60","legacy60","recovery60"))]
    receipts = {}
    cases = json.loads((PANEL/"panel.json").read_text(encoding="utf-8"))
    panels={}
    for group,n,family,title in GROUPS:
        for row in cases:
            if row["group"]==group and (n is None or n==row["N"]) and (family is None or row["family"]==family):
                if row["case"] in panels:
                    raise ValueError("Duplicated panel membership")
                panels[row["case"]]=title
    for source in sources:
        for row in read(source):
            key=(row["case"],row["arm"])
            if key in receipts or row["budget_s"]!=60 or row["seed"]!=74701:
                raise ValueError((source,key))
            if row["status"]=="FEASIBLE":
                if (not row["history"] or row["history"][-1]["elapsed_s"]>60 or
                    not np.isclose(row["terminal_score"]["net_benefit_U"],row["terminal_U"],rtol=0,atol=1e-6)):
                    raise ValueError(("Unreconciled feasible receipt",key))
            if row["status"]=="CERTIFIED_INFEASIBLE" and row["history"]:
                raise ValueError(("Certificate has a feasible trajectory",key))
            receipts[key]=row
    if receipts.keys()!={(r["case"],k) for r in cases for k in NAMES} or len(panels)!=len(cases):
        raise ValueError("Incomplete 22 × 141 comparison")
    geom={}
    for row in cases:
        group=row["group"]
        label=row["mother"]
        if group=="Solomon":
            xy=tuple(sorted((x[1],x[2]) for x in row["nodes"]))
            label=geom.setdefault(xy,row["case"])
        elif group.startswith("Routific"):
            group="Routific"
        elif group=="雅典四车":
            label="同一运营商"
        row.update(stratum=group,cluster=f"{group}/{label}",panel=panels[row["case"]])
    return cases,receipts


def pair(row, records, method):
    case=row["case"]
    a,b=(records[case,arm] for arm in (V2,method))
    result={k:row.get(k) for k in ("case","group","panel","family","mother","cluster","stratum","N","K")}
    result.update(baseline=method,v2_status=a["status"],baseline_status=b["status"],seed=a["seed"])
    for prefix,r in (("v2",a),("baseline",b)):
        source=r["terminal_score"] or {}
        cost=source.get("equivalent_loss_cost_U")
        chill=source.get("refrigeration_cost_U")
        spoil=source.get("quality_loss_value_U")
        field=dict(U=r["terminal_U"], loss_U=cost,
                   km=source.get("distance_km"), vehicles=source.get("used_vehicles"),
                   refrigeration_U=chill, spoilage_U=spoil,
                   transport_U=cost-chill-spoil if None not in (cost,chill,spoil) else None,
                   minimum_quality=source.get("minimum_quality"),
                   first_s=r["history"][0]["elapsed_s"] if r["history"] else None,
                   wall_s=r["wall_s"] if r["status"]!="CERTIFIED_INFEASIBLE" else None)
        result.update({f"{prefix}_{k}":v for k,v in field.items()})
    if a["status"]==b["status"]=="FEASIBLE":
        delta=a["terminal_U"]-b["terminal_U"]
        result["delta_U"]=delta
        result["relative_loss_saving_pct"]=100*delta/result["baseline_loss_U"]
        result["verdict"]="胜" if delta>.01 else "负" if delta<-.01 else "平"
        cols=("spoilage_U","refrigeration_U","transport_U")
        for key in cols:
            result[f"saved_{key}"]=result[f"baseline_{key}"]-result[f"v2_{key}"]
        result["vehicles_diff"]=result["v2_vehicles"]-result["baseline_vehicles"]
        if not np.isclose(delta,sum(result[f"saved_{k}"] for k in cols),rtol=0,atol=1e-6):
            raise ValueError(("Unreconciled cost components",case,method))
    elif a["status"]=="CERTIFIED_INFEASIBLE":
        result["verdict"]="已证不可行"
    else:
        result["verdict"]="仅 V2 可行" if a["status"]=="FEASIBLE" else "共同可行值缺失"
    return result


def cluster_ci(df, column, draws=20000):
    rng=np.random.default_rng(74701)
    num=np.zeros(draws)
    den=np.zeros(draws)
    for _,part in df.groupby("stratum"):
        clusters=part.groupby("cluster")[column].agg(["sum","size"]).to_numpy()
        pick=rng.integers(0,len(clusters),(draws,len(clusters)))
        aggregates=clusters[pick].sum(axis=1)
        num+=aggregates[:,0]
        den+=aggregates[:,1]
    return np.quantile(num/den,[.025,.975]).tolist()


def paired_stats(df):
    part=df.dropna(subset=["delta_U"])
    x=part["delta_U"]
    d=part.groupby("cluster")["delta_U"].mean().to_numpy()
    effect=d[np.abs(d)>.01]
    ranks=rankdata(np.abs(effect))
    signs=np.sign(effect)
    w,p=wilcoxon(effect,alternative="two-sided") if len(effect) else (0,1)
    result=dict(registered=len(df),n=len(x),clusters=len(d),wins=int((x>.01).sum()),ties=int((x.abs()<=.01).sum()),
                losses=int((x<-.01).sum()),mean_U=x.mean(),median_U=x.median(),sd_U=x.std(),
                mean_saving_pct=part["relative_loss_saving_pct"].mean(),median_saving_pct=part["relative_loss_saving_pct"].median(),
                ci_U=cluster_ci(part,"delta_U"),saving_ci_pct=cluster_ci(part,"relative_loss_saving_pct"),
                cluster_wins=int((effect>0).sum()),cluster_losses=int((effect<0).sum()),
                signed_rank_W=w, signed_rank_p=p, rank_biserial=float(sum(ranks*signs)/sum(ranks)) if len(effect) else 0,
                sign_p=binomtest(int((effect>0).sum()),len(effect),.5).pvalue if len(effect) else 1,
                cluster_skew=float(pd.Series(d).skew()) if len(d)>2 else None,
                cluster_shapiro_p=float(shapiro(d).pvalue) if len(d)>2 else None)
    return result


def signed(value):
    return f"{value:+,.2f}"


def markdown_table(header,rows):
    lines=["| "+" | ".join(header)+" |","|"+"|".join("---" for _ in header)+"|"]
    lines.extend("| "+" | ".join(map(str,row))+" |" for row in rows)
    return "\n".join(lines)


def anytime(cases, receipts):
    locations={r["case"]:r["panel"] for r in cases}
    analysis=json.loads((HERE/"timing_checkpoints.json").read_text(encoding="utf-8"))
    full={}
    for row in analysis:
        key=(row["case"],row["arm"])
        base=receipts[key]
        if (key in full or row["status"]!=base["status"] or row["seed"]!=base["seed"] or
            row["budget_s"]!=base["budget_s"] or row["last_U"]!=base["terminal_U"] or
            (base["history"] and row["first_s"]!=base["history"][0]["elapsed_s"])):
            raise ValueError(("Timeline disagrees with endpoint",key))
        full[key]=row
    if full.keys()!={(r["case"],m) for r in cases for m in (V2,CACHED)}:
        raise ValueError("Incomplete timing results")
    summaries=[]
    groups=[(title,[c for c,g in locations.items() if g==title]) for *_,title in GROUPS]
    for title, ids in [("全部",list(locations)),*groups]:
        eligible=[c for c in ids if full[c,V2]["status"]!="CERTIFIED_INFEASIBLE"]
        for i,t in enumerate(TIMES):
            v={c:full[c,V2]["points"][i] for c in eligible}
            a={c:full[c,CACHED]["points"][i] for c in eligible}
            v_ok={c:u for c,u in v.items() if u is not None}
            a_ok={c:u for c,u in a.items() if u is not None}
            common=[v_ok[c]-a_ok[c] for c in v_ok.keys() & a_ok.keys()]
            reg=[100*(full[c,V2]["last_U"]-u)/receipts[c,V2]["terminal_score"]["equivalent_loss_cost_U"]
                 for c,u in v_ok.items()]
            summaries.append(dict(panel=title,time_s=t,n=len(ids),eligible=len(eligible),v2_feasible=len(v_ok),
                alns_feasible=len(a_ok),pairs=len(common),delta_U=np.mean(common) if common else None,
                v2_mean_U=np.mean(list(v_ok.values())) if v_ok else None,
                alns_mean_U=np.mean(list(a_ok.values())) if a_ok else None,
                v2_loss_premium_pct=np.mean(reg) if reg else None))
    pd.DataFrame(summaries).to_csv(HERE/"限时轨迹汇总.csv",index=False,encoding="utf-8-sig")
    return full,summaries


def main():
    cases,receipts=combine()
    timing,summary=anytime(cases,receipts)
    rows=pd.DataFrame([pair(c,receipts,m) for m in NAMES if m!=V2 for c in cases])
    cached=rows.loc[rows["baseline"]==CACHED].copy()
    for key in ("first_s","first_U","last_s","last_origin","events","raw_receipt"):
        for prefix,arm in (("v2",V2),("baseline",CACHED)):
            cached[f"{prefix}_{key}"]=[timing[c,arm][key] for c in cached["case"]]
    cached.to_csv(HERE/"逐实例对照_严格缓存ALNS.csv",index=False,encoding="utf-8-sig")
    by_method={}
    for method, group in rows.groupby("baseline"):
        by_method[method]=paired_stats(group)
    pools={title:[r["case"] for r in cases if r["panel"]==title] for *_,title in GROUPS}
    headline=[]
    for title,ids in pools.items():
        outcomes={m:[receipts[c,m] for c in ids] for m in NAMES}
        feasible={m:[r for r in values if r["status"]=="FEASIBLE"] for m,values in outcomes.items()}
        u={m:np.mean([r["terminal_U"] for r in values]) if values else -np.inf for m,values in feasible.items()}
        best=max((m for m in NAMES if m!=V2),key=lambda m:(len(feasible[m]),u[m]))
        panel=rows[(rows["panel"]==title) & (rows["baseline"]==best)]
        actual=panel.dropna(subset=["delta_U"])
        v=feasible[V2]
        headline.append(dict(panel=title,size=len(ids),v2_feasible=len(v),baseline_feasible=len(feasible[best]),
            best=best,v2_mean_U=float(u[V2]),best_mean_U=float(u[best]),delta_U=actual["delta_U"].mean(),
            losses_pct=actual["relative_loss_saving_pct"].mean(),wins=int((actual["delta_U"]>.01).sum()),
            ties=int((actual["delta_U"].abs()<=.01).sum()),losses=int((actual["delta_U"]<-.01).sum()),
            first_s=float(np.mean([timing[r["case"],V2]["first_s"] for r in v])),
            loss_U=float(np.mean([r["terminal_score"]["equivalent_loss_cost_U"] for r in v]))))
    paper=[[r["panel"],f'{r["v2_feasible"]}/{r["size"]}',f'{r["v2_mean_U"]:,.2f}',NAMES[r["best"]],
            f'{r["baseline_feasible"]}/{r["size"]}',f'{r["best_mean_U"]:,.2f}',signed(r["delta_U"]),
            f'{r["wins"]}/{r["ties"]}/{r["losses"]}',signed(r["losses_pct"]),f'{r["first_s"]:.3f}'] for r in headline]
    (HERE/"论文主结果表.md").write_text("# 严格冷链静态经济搜索的 60 秒外部对照\n\n"+
        markdown_table(["面板","V2 可行","V2 净效益 U","最强外部配置","外部可行","外部净效益 U",
                        "配对 ΔU","V2 胜/平/负","损失降低 %","V2 首解 s"],paper)+
        "\n\n外部代表按严格可行数优先、可行例平均净效益次序确定。净效益以各方法的可行例为分母。"
        "配对差、胜平负及损失降低仅使用共同可行例，逐例等权。损失降低以外部方法的同例经济损失为分母。"
        "平局阈值为 ±0.01 U。Solomon 的 9 个不可行证书计入可行率分母。XLTW 三档共享母例，独立 500 客为另 30 个母例。\n",
        encoding="utf-8")
    for field in ("signed_rank_p","sign_p"):
        ranks=sorted(by_method,key=lambda m:by_method[m][field])
        running=0
        for i,method in enumerate(ranks):
            running=max(running,min(1.,by_method[method][field]*(len(ranks)-i)))
            by_method[method][field+"_holm"]=running
    pd.DataFrame.from_dict(by_method,orient="index").rename_axis("baseline").to_csv(
        HERE/"全外部方法配对统计.csv",encoding="utf-8-sig")
    selected=cached.dropna(subset=["delta_U"])
    components={}
    for label,part in [("全部",selected),*selected.groupby("panel",sort=False)]:
        components[label]={key:float(part[key].mean()) for key in ("delta_U","saved_spoilage_U",
            "saved_refrigeration_U","saved_transport_U","vehicles_diff")}
    first=[r["first_s"] for (_,m),r in timing.items() if m==V2 and r["first_s"] is not None]
    first_cached=[r["first_s"] for (_,m),r in timing.items() if m==CACHED and r["first_s"] is not None]
    wall_by={
        m:dict(wall_over_60=sum(r["wall_s"]>60 for r in receipts.values() if r["arm"]==m and r["status"]!="CERTIFIED_INFEASIBLE"),
               p95_s=float(np.quantile([r["wall_s"] for r in receipts.values() if r["arm"]==m and r["status"]!="CERTIFIED_INFEASIBLE"],.95)))
        for m in (V2,CACHED)}
    loss_panels={}
    for panel,part in selected.groupby("panel",sort=False):
        loss_panels[panel]=dict(n=len(part),win=int((part.delta_U>.01).sum()),tie=int((part.delta_U.abs()<=.01).sum()),
                             loss=int((part.delta_U<-.01).sum()),components=components[panel])
    result=dict(counts=Counter(r["status"] for r in receipts.values()), methods=by_method, main=headline,
                independent500=paired_stats(cached[cached["panel"]=="XLTW 独立 · 500 客"]),
                first=dict(v2_mean=float(np.mean(first)),v2_median=float(np.median(first)),v2_p95=float(np.quantile(first,.95)),
                           cached_mean=float(np.mean(first_cached)),cached_p95=float(np.quantile(first_cached,.95))),
                timing=summary, components=components, outcomes_by_panel=loss_panels,
                static_wall=wall_by)
    (HERE/"audit_summary.json").write_text(json.dumps(result,ensure_ascii=False,allow_nan=False,indent=2),encoding="utf-8")
    print(json.dumps(dict(status=result["counts"],cached=by_method[CACHED],first=result["first"]),ensure_ascii=False))


if __name__=="__main__":
    main()
