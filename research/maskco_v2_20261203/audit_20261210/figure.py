"""Plot feasible coverage and normalized loss relative to the 60-second route."""
from pathlib import Path

import matplotlib
matplotlib.use("Agg")
import matplotlib.pyplot as plt
from matplotlib.lines import Line2D
from matplotlib.ticker import FixedLocator, NullLocator
import pandas as pd


HERE=Path(__file__).resolve().parent
PANELS=[
    ("XLTW · 1000 客","XLTW · 1,000","#0072B2","o"),
    ("XLTW 独立 · 500 客","Independent XLTW · 500","#009E73","s"),
    ("Routific 几何 · 1000 客","Routific geometry · 1,000","#D55E00","^"),
    ("Routific 道路限车 · 1000 客","Routific road · 1,000","#9C5C94","D"),
]
TICKS=(0.1,0.5,1,5,10,30,60)


def main():
    data=pd.read_csv(HERE/"限时轨迹汇总.csv")
    plt.rcParams.update({"font.size":9,"axes.labelsize":9,"axes.titlesize":10,"pdf.fonttype":42,
                         "axes.spines.top":False,"axes.spines.right":False})
    fig,(coverage,quality)=plt.subplots(1,2,figsize=(9.0,3.5))
    for name,label,color,mark in PANELS:
        df=data[data["panel"]==name]
        time=df["time_s"]
        coverage.plot(time,100*df["v2_feasible"]/df["eligible"],color=color,marker=mark,lw=1.5,ms=4)
        coverage.plot(time,100*df["alns_feasible"]/df["eligible"],color=color,linestyle="--",lw=1.1)
        usable=df[df["time_s"]>=5]
        quality.plot(usable["time_s"],usable["v2_loss_premium_pct"],color=color,marker=mark,lw=1.5,ms=4,label=label)
    for ax,ticks in ((coverage,TICKS),(quality,TICKS[3:])):
        ax.set_xscale("log")
        ax.xaxis.set_major_locator(FixedLocator(ticks))
        ax.xaxis.set_minor_locator(NullLocator())
        ax.set_xticklabels([f"{t:g}" for t in ticks])
        ax.set_xlabel("Elapsed search budget (s)")
        ax.grid(axis="y",alpha=.22)
        ax.set_axisbelow(True)
    coverage.set_title("A   Strict feasible coverage",loc="left",weight="bold")
    coverage.set_ylabel("Known-feasible cases solved (%)")
    coverage.set_ylim(-3,106)
    coverage.legend(handles=[
        Line2D([],[],color="#253547",marker="o",lw=1.5,label="MASKCO V2"),
        Line2D([],[],color="#253547",ls="--",lw=1.2,label="Cached ALNS")],
        loc="lower right",fontsize=8,frameon=False)
    quality.set_title("B   MASKCO V2 economic loss",loc="left",weight="bold")
    quality.set_ylabel("Increase over own 60 s loss (%)")
    quality.set_ylim(-.8,26)
    quality.legend(loc="upper right",fontsize=8,frameon=False)
    fig.subplots_adjust(left=.095,right=.98,top=.89,bottom=.18,wspace=.32)
    fig.savefig(HERE/"时间质量曲线.pdf",bbox_inches="tight")
    fig.savefig(HERE/"时间质量曲线.png",dpi=180,bbox_inches="tight")


if __name__=="__main__":
    main()
