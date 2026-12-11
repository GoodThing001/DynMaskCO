"""Reconcile completed independent runs and report paired numerical effects."""
from collections import Counter
import gzip
import json
import math
from pathlib import Path

import numpy as np
import pandas as pd

import run as plan


HERE=Path(__file__).resolve().parent
ARMS=("MASKCO_V2","ALNS_cached","ALNS_plus")


def read(name, expected, allow_missing=False):
    with gzip.open(HERE/f"{name}_receipts.json.gz","rt",encoding="utf-8") as f:
        data=json.load(f)
    if (data["state"]["expected"]!=expected or
        (not allow_missing and (data["state"]["completed"]!=expected or any(data["state"]["returncodes"])))):
        raise ValueError(f"Incomplete batch {name}")
    rows=data["endpoints"]
    if (len(rows)!=data["state"]["completed"] or
        len({(r["case"],r["seed"],r["budget_s"],r["arm"]) for r in rows})!=len(rows)):
        raise ValueError(f"Missing or duplicated endpoints {name}")
    return rows


def paired(left,right):
    key=["case","seed"]
    a=left.set_index(key).terminal_U
    b=right.set_index(key).terminal_U
    x=(a-b).dropna()
    losses=right.set_index(key).loss_U
    saving=(100*x/losses).dropna()
    return dict(pairs=len(x),wins=int((x>.01).sum()),ties=int((x.abs()<=.01).sum()),losses=int((x<-.01).sum()),
                delta_U=x.mean(),median_U=x.median() if len(x) else np.nan,saving_pct=saving.mean())


def full_main(out):
    case_data=json.loads(plan.PANEL.read_text(encoding="utf-8"))
    expected={(row["case"],seed,cap,arm) for row,seed,cap,arms in plan.instance_blocks(case_data,"production60") for arm in arms}
    recovery=(HERE/"production_recovery_receipts.json.gz").exists()
    records=read("production60",816,allow_missing=recovery)
    if recovery:
        records+=read("production_recovery",2)
    if len(records)!=len(expected) or {(r["case"],r["seed"],r["budget_s"],r["arm"]) for r in records}!=expected:
        raise ValueError("Production experiment differs from the registered cells")
    for r in records:
        if r["status"]=="FEASIBLE":
            if not (0<r["first_s"]<=r["last_s"]<=r["budget_s"] and r["audit"]["states"]==len(r["history"])):
                raise ValueError("Out-of-budget or incomplete replay")
        r["loss_U"]=(r["terminal_score"] or {}).get("equivalent_loss_cost_U")
    data=pd.DataFrame(records)
    cpu=data.groupby(["case","seed","budget_s"]).cpu.nunique()
    if any(cpu!=1):
        raise ValueError("Paired methods ran on different cores")
    hard=data[data.seed==74701]
    panels=list(hard.groupby(["group","N"],sort=False))
    rows=[]
    for name,group in [("all",hard),*[(f"{g}/{n}",df) for (g,n),df in panels]]:
        for budget,block in group.groupby("budget_s"):
            v=block[block.arm=="MASKCO_V2"]
            for arm in ARMS[1:]:
                a=block[block.arm==arm]
                baseline60=group[(group.budget_s==60)&(group.arm==arm)]
                rows.append(dict(panel=name,budget_s=budget,baseline=arm,n=len(v),
                    v2_feasible=v.terminal_U.count(),baseline_feasible=a.terminal_U.count(),
                    v2_mean_return_s=v.wall_s.mean(),baseline_mean_return_s=a.wall_s.mean(),
                    v2_max_return_s=v.wall_s.max(),baseline_max_return_s=a.wall_s.max(),
                    **paired(v,a), **{f"{k}_vs_60":val for k,val in paired(v,baseline60).items()}))
    budgets=pd.DataFrame(rows).sort_values(["panel","budget_s","baseline"])
    budgets.to_csv(HERE/"独立截止配对.csv",index=False,encoding="utf-8-sig")
    sub=data[(data.budget_s==60)&((data.group=="XLTW独立500")|((data.group=="XLTW")&(data.N==1000)))]
    summaries=[]
    for group,part in sub.groupby("group"):
        for arm in ARMS[1:]:
            wide=part.pivot(index=["case","seed"],columns="arm",values="terminal_U")
            diff=wide.MASKCO_V2-wide[arm]
            rel=100*diff/part[part.arm==arm].set_index(["case","seed"]).loss_U
            means=diff.groupby("case").mean().dropna()
            rng=np.random.default_rng(74701)
            ci=np.quantile(rng.choice(means.to_numpy(),(20000,len(means))).mean(1),(.025,.975))
            summaries.append(dict(panel=group,baseline=arm,parents=len(means),seeds=3,pairs=diff.count(),
                seed_triplets=int((diff.groupby("case").count()==3).sum()),seed_win_counts={int(k):int(v) for k,v in (diff>.01).groupby("seed").sum().items()},
                wins=int((means>.01).sum()),ties=int((means.abs()<=.01).sum()),losses=int((means<-.01).sum()),
                mean_U=means.mean(),median_U=means.median(),lo_U=ci[0],hi_U=ci[1],mean_loss_saving_pct=rel.groupby("case").mean().mean()))
    pd.DataFrame(summaries).to_csv(HERE/"多种子母例配对.csv",index=False,encoding="utf-8-sig")
    out["hard"]=rows
    out["seeds"]=summaries
    out["production_status"]=dict(Counter(r["status"] for r in records))


def quick(out):
    rows=read("quick01",36)
    for r in rows:
        r["loss_U"]=(r["terminal_score"] or {}).get("equivalent_loss_cost_U")
    data=pd.DataFrame(rows)
    fast="V2_quick_first"
    reference="MASKCO_V2"
    summaries=[]
    for t,g in data.groupby("budget_s"):
        left,right=g[g.arm==fast],g[g.arm==reference]
        summaries.append(dict(budget_s=t,n=len(left),fast_feasible=left.terminal_U.count(),
            reference_feasible=right.terminal_U.count(),fast_first_mean_s=left.first_s.mean(),
            reference_first_mean_s=right.first_s.mean(),fast_first_max_s=left.first_s.max(),
            reference_first_max_s=right.first_s.max(),**paired(left,right)))
    pd.DataFrame(summaries).to_csv(HERE/"几何千客快首解配对.csv",index=False,encoding="utf-8-sig")
    out["quick"]=summaries


def learning(out):
    records=read("learning01",144)
    trials={}
    for r in records:
        k=(r["case"],r["seed"])
        signature=(r["parent_U"],r["parent_routes"],r["cpu"])
        if trials.setdefault(k,signature)!=signature or not 45<=r["last_s"]<=60:
            raise ValueError("Parent or deadline disagrees within a matched block")
        r["heatmap_calls"]=r["search"].get("heatmap_calls",0)
        r["heatmap_s"]=r["search"].get("heatmap_s",0.)
        if (r["arm"]=="economic")!=(r["heatmap_calls"]==0):
            raise ValueError("Portfolio did not execute its registered search arm")
    data=pd.DataFrame(records)
    summary=[]
    for n,part in data.groupby("N"):
        r=part.pivot(index=["case","seed"],columns="arm",values="terminal_U")
        for base in ("economic","permuted"):
            delta=(r.learned-r[base]).groupby("case").mean()
            rng=np.random.default_rng(74701)
            ci=np.quantile(rng.choice(delta.to_numpy(),(20000,len(delta))).mean(1),(.025,.975))
            prior=part[part.arm=="learned"]
            summary.append(dict(N=n,baseline=base,parents=len(delta),mean_U=delta.mean(),median_U=delta.median(),
                lo_U=ci[0],hi_U=ci[1],wins=int((delta>.01).sum()),ties=int((delta.abs()<=.01).sum()),
                losses=int((delta<-.01).sum()),true_mean_calls=prior.heatmap_calls.mean(),true_mean_inference_s=prior.heatmap_s.mean()))
    pd.DataFrame(summary).to_csv(HERE/"共同父解学习消融.csv",index=False,encoding="utf-8-sig")
    out["learning"]=summary


def main():
    result={}
    for name,fun in (("production60",full_main),("quick01",quick),("learning01",learning)):
        if (HERE/f"{name}_receipts.json.gz").is_file():
            fun(result)
    def normalized(value):
        if isinstance(value,dict):
            return {k:normalized(v) for k,v in value.items()}
        if isinstance(value,list):
            return [normalized(v) for v in value]
        if isinstance(value,np.generic):
            value=value.item()
        return None if isinstance(value,float) and not math.isfinite(value) else value
    (HERE/"summary.json").write_text(json.dumps(normalized(result),ensure_ascii=False,indent=2,allow_nan=False),encoding="utf-8")


if __name__=="__main__":
    main()
