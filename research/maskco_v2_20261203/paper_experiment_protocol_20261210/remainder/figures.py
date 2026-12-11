"""Draw the factor estimates and the observed cumulative first deliveries."""
from random import Random

import matplotlib
matplotlib.use("Agg")
import matplotlib.pyplot as plt
from matplotlib.lines import Line2D
from matplotlib.ticker import MaxNLocator, PercentFormatter

from summarize import CACHED,PROTOCOL,V2,grouped,read

SUMMARY=PROTOCOL/"summary"
OUT=PROTOCOL/"figures"
COLORS=("#176675","#a34426")


def export(fig,name):
    fig.savefig(OUT/f"{name}.pdf",bbox_inches="tight",pad_inches=.04)
    fig.savefig(OUT/f"{name}.png",dpi=450,bbox_inches="tight",pad_inches=.04)
    plt.close(fig)


def clean(ax):
    ax.spines[["right","top"]].set_visible(False)
    ax.set_axisbelow(True)
    ax.tick_params(direction="out",length=2.7,width=.6)


def factor():
    detail=read(SUMMARY/"P0-3_逐实例配对.csv")
    effects=read(SUMMARY/"P0-3_factorial.csv")
    means=grouped(detail,lambda r:(r["N"],r["case"]))
    terms=("R","S","RS","full_vs_original")
    labels=("Pricing reuse","Spatial restart","Interaction","Combined")
    fig,axes=plt.subplots(1,2,figsize=(6.8,2.35),layout="constrained")
    for ax,n,color in zip(axes,("500","1000"),COLORS):
        rand=Random(75100)
        mothers=[rows for (size,_),rows in means.items() if size==n]
        for j,term in enumerate(terms):
            xs=[sum(float(r[term]) for r in rs)/len(rs) for rs in mothers]
            ax.scatter(xs,[j+rand.uniform(-.12,.12) for _ in xs],s=10,color=color,alpha=.35,linewidths=0)
            r=next(r for r in effects if r["N"]==n and r["effect"]==term)
            lo,hi=float(r["CI95_low_U"]),float(r["CI95_high_U"])
            center=float(r["mean_delta_U"])
            ax.errorbar(center,j,xerr=[[center-lo],[hi-center]],color="#222222",fmt="D",markersize=3,
                        linewidth=1,capsize=2,zorder=3)
        ax.axvline(0,linestyle=":",color=".4",linewidth=.8)
        ax.set_yticks(range(len(labels)),labels if n=="500" else [""]*len(labels))
        ax.set_ylim(len(labels)-.5,-.5)
        ax.set_title(f"{n} customers  ·  {len(mothers)} instances",loc="left")
        ax.set_xlabel("Net benefit effect (U)")
        ax.xaxis.set_major_locator(MaxNLocator(nbins=5))
        ax.grid(axis="x",color=".88",linewidth=.5)
        clean(ax)
    export(fig,"图_路线定价与空间重启")


def cutoff():
    source=SUMMARY/"P1-3_逐次交付.csv"
    if not source.is_file():
        return
    rows=[r for r in read(source) if float(r["budget_s"])==60]
    groups=grouped(rows,lambda r:(int(r["N"]),r["source"]))
    if len(rows)!=38 or len(groups)!=4:
        return
    panels={(100,"XLTW"):"XLTW, 100 customers",(500,"XLTW独立500"):"XLTW, 500 customers",
            (1000,"XLTW"):"XLTW, 1,000 customers",(1000,"Routific几何"):"Routific, 1,000 customers"}
    fig,axes=plt.subplots(2,2,figsize=(6.8,4.15),sharex=True,sharey=True,layout="constrained")
    styles=((V2,COLORS[0],"-"),(CACHED,COLORS[1],"--"))
    for ax,((n,source),items) in zip(axes.flat,sorted(groups.items())):
        for arm,color,style in styles:
            bag=[r for r in items if r["arm"]==arm]
            times=sorted(float(r["first_received_s"]) for r in bag if r["first_received_s"])
            rate=[j/len(bag) for j in range(len(times)+1)]
            ax.step([0,*times,60],[*rate,rate[-1]],where="post",color=color,linestyle=style,linewidth=1.3)
        ax.set_title(f"{panels[n,source]}  (n = {len(items)//2})",loc="left")
        ax.set_xlim(0,60)
        ax.set_ylim(0,1.07)
        ax.set_xticks([0,10,20,30,40,50,60])
        ax.set_yticks([0,.5,1])
        ax.yaxis.set_major_formatter(PercentFormatter(1,decimals=0))
        ax.grid(color=".90",linewidth=.55)
        clean(ax)
    handles=[Line2D([],[],color=color,linestyle=s,linewidth=1.3,label=label)
             for (_,color,s),label in zip(styles,("Frozen V2","Strict cached ALNS"))]
    fig.legend(handles=handles,loc="outside upper center",ncol=2,frameon=False)
    fig.supxlabel("Elapsed time from process launch (s)")
    fig.supylabel("Instances with a delivered feasible solution")
    export(fig,"图_硬截止首解交付")


if __name__=="__main__":
    OUT.mkdir(exist_ok=True)
    plt.rcParams.update({"font.family":"serif","font.serif":["Times New Roman","DejaVu Serif"],
                        "font.size":8.5,"axes.labelsize":9,"axes.titlesize":9,"pdf.fonttype":42,"axes.linewidth":.6})
    factor()
    cutoff()
