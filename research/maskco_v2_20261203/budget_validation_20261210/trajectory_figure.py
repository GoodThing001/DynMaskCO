"""Four-panel budget audit from the frozen comparison's full trajectories."""
from pathlib import Path
import json

import matplotlib
matplotlib.use("Agg")
import matplotlib.pyplot as plt
import numpy as np
import pandas as pd


HERE=Path(__file__).resolve().parent
AUDIT=HERE.parent/"audit_20261210"
T=(.1,.5,1,5,10,30,60)
PANEL=("Routific 几何 · 1000 客","XLTW 独立 · 500 客")
V2,ALNS="#0072B2","#D55E00"


def prep():
    all_cases=pd.read_csv(AUDIT/"逐实例对照_严格缓存ALNS.csv")
    cases=all_cases[all_cases.v2_status=="FEASIBLE"]
    raw=json.loads((AUDIT/"timing_checkpoints.json").read_text(encoding="utf-8"))
    time={(r["case"],r["arm"]):r for r in raw}
    arms=("MASKCO_V2","ALNS_cached")
    result=[]
    for title,group in [("All",cases),*[(p,cases[cases.panel==p]) for p in PANEL]]:
        for i,t in enumerate(T):
            v=group.case.map(lambda c:time[c,arms[0]]["points"][i])
            a=group.case.map(lambda c:time[c,arms[1]]["points"][i])
            a60=group.case.map(lambda c:time[c,arms[1]]["points"][-1])
            v_gap=(group.v2_U-v)/group.v2_loss_U*100
            a_gap=(group.baseline_U-a)/group.baseline_loss_U*100
            mutual=v.notna() & a.notna()
            diff=v-a
            diff60=v-a60
            base_t=group.baseline_loss_U+group.baseline_U-a
            wins,ties,losses=(int(x.sum()) for x in ((diff>.01),(diff.abs()<=.01),(diff<-.01)))
            win60,tie60,loss60=(int(x.sum()) for x in ((diff60>.01),(diff60.abs()<=.01),(diff60<-.01)))
            result.append(dict(panel=title,time_s=t,n=len(group),v2_feasible=int(v.notna().sum()),
                alns_feasible=int(a.notna().sum()),within_1pct=int((v_gap<=1).sum()),within_5pct=int((v_gap<=5).sum()),
                gap_v2_mean=v_gap.mean(),gap_v2_median=v_gap.dropna().median(),gap_v2_p95=v_gap.quantile(.95),
                common_v2_loss_premium=v_gap[mutual].mean(),common_alns_loss_premium=a_gap[mutual].mean(),
                wins=wins,ties=ties,losses=losses,common=int(mutual.sum()),delta_U=diff.mean(),
                saving_pct=(100*diff/base_t).mean(),wins_vs_alns60=win60,ties_vs_alns60=tie60,losses_vs_alns60=loss60,
                delta_U_vs_alns60=diff60.mean(),saving_pct_vs_alns60=(100*diff60/group.baseline_loss_U).mean()))
    data=pd.DataFrame(result)
    data.to_csv(HERE/"冻结轨迹_质量达标与预算对照.csv",index=False,encoding="utf-8-sig")
    return data


def draw(data):
    pooled=data[data.panel=="All"]
    routific=data[data.panel==PANEL[0]]
    x=np.arange(len(T))
    labels=[f"{t:g}" for t in T]
    plt.rcParams.update({"font.size":9,"axes.labelsize":9,"axes.titlesize":10,
                         "pdf.fonttype":42,"axes.spines.right":False,"axes.spines.top":False})
    fig,axes=plt.subplots(2,2,figsize=(10,6.8),layout="constrained")
    coverage,loss,targets,paired=axes.flat

    for suffix,color,name in (("v2",V2,"MASKCO V2"),("alns",ALNS,"Cached ALNS")):
        coverage.plot(x,100*pooled[f"{suffix}_feasible"]/pooled.n,color=color,marker="o",lw=1.8,label=f"{name} · all (n=132)")
        coverage.plot(x,100*routific[f"{suffix}_feasible"]/routific.n,color=color,linestyle="--",
                      marker="s",lw=1.0,label=f"{name} · Routific geometry (n=3)")
    coverage.text(.04,.93,"Solid · full panel (n=132)\nDashed · Routific geometry (n=3)",
                  transform=coverage.transAxes,va="top",fontsize=7.5,color="#485465")
    coverage.set_title("A   Strict feasible coverage",loc="left",weight="bold")
    coverage.set_ylabel("Known-feasible cases solved (%)")
    coverage.set_ylim(-3,109)

    loss.plot(x,pooled.common_v2_loss_premium,color=V2,marker="o",lw=1.8,label="MASKCO V2")
    loss.plot(x,pooled.common_alns_loss_premium,color=ALNS,marker="s",lw=1.5,label="Cached ALNS")
    loss.set_title("B   Economic loss on jointly feasible cases",loc="left",weight="bold")
    loss.set_ylabel("Increase over own 60 s loss (%)")
    loss.legend(loc="upper right",fontsize=8,frameon=False)

    for col,label,color,mark in [("v2_feasible","Strict feasible",V2,"o"),("within_5pct","Within 5% of own 60 s loss","#1B806A","s"),
                                 ("within_1pct","Within 1% of own 60 s loss","#794E90","^")]:
        targets.plot(x,100*pooled[col]/pooled.n,marker=mark,lw=1.6,color=color,label=label)
    targets.set_title("C   MASKCO V2 quality targets (n=132)",loc="left",weight="bold")
    targets.set_ylabel("Cases meeting target (%)")
    targets.set_ylim(-3,109)
    targets.legend(loc="lower right",fontsize=7.5,frameon=False)

    left=np.zeros(len(x))
    series=[(pooled.wins,"V2 wins","#027C7A"),(pooled.ties,"Ties","#A1AEBB"),
            (pooled.losses,"V2 losses","#CD6C47"),(pooled.n-pooled.common,"Missing a feasible pair","#E6E9EC")]
    for h,label,color in series:
        paired.bar(x,h,bottom=left,color=color,label=label,width=.68)
        left+=h.to_numpy()
    paired.set_title("D   Paired results at equal budgets (n=132)",loc="left",weight="bold")
    paired.set_ylabel("Cases")
    paired.set_ylim(0,151)
    paired.legend(loc="upper left",fontsize=7,ncol=4,frameon=False,handlelength=.7,columnspacing=.8)
    for ax in axes.flat:
        ax.set_xticks(x,labels)
        ax.set_xlabel("Recorded time (s)")
        ax.grid(axis="y",alpha=.2)
        ax.set_axisbelow(True)
    loss.set_xticks(x,[f"{label}\n({n})" for label,n in zip(labels,pooled.common)])
    loss.set_xlabel("Recorded time (s) and paired cases")
    fig.savefig(HERE/"论文图_预算效率.pdf",bbox_inches="tight")
    fig.savefig(HERE/"论文图_预算效率.png",dpi=180,bbox_inches="tight")


if __name__=="__main__":
    draw(prep())
