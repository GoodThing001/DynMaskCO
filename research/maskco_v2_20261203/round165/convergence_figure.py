"""Plot the actual 180-second solution trajectories using a common per-mother reference."""
from bisect import bisect_right
import gzip
import json
from pathlib import Path
import matplotlib
matplotlib.use("Agg")
import matplotlib.pyplot as plt
from matplotlib.lines import Line2D
from matplotlib.ticker import MaxNLocator
import numpy as np
import pandas as pd

HERE=Path(__file__).resolve().parent
ARMS={"reuse_spatial18":("V2, spatial restart","#006972","-"),
      "reuse":("V2, original restart","#61666B","--"),
      "cached_ALNS":("Cached ALNS","#A35A27","-.")}


def collect():
    records=[]
    for panel,folder in (("XLTW",HERE/"fresh/adaptive01"),("Routific",HERE/"field/fieldadaptive01")):
        data=pd.read_csv(folder/"endpoints.csv")
        for n,sub in data[data.kind=="long"].groupby("N"):
            series={}
            scale_refs={}
            for e in sub.itertuples(index=False):
                file=folder/f"{e.case}_{e.seed}_{e.arm}_long.json.gz"
                with gzip.open(file,"rt") as stream:
                    h=json.load(stream)["history"]
                series[e.source,e.mother,e.arm]=([v["elapsed_s"] for v in h],[v["U"] for v in h])
                scale_refs[e.mother]=max(scale_refs.get(e.mother,-np.inf),e.end_U)
            start=max(5,5*int(np.ceil(max(t[0] for t,v in series.values())/5.)))
            for (source,mother,arm),(times,utilities) in series.items():
                for t in range(start,181,5):
                    u=utilities[bisect_right(times,t)-1]
                    records.append(dict(panel=panel,N=n,source=source,mother=mother,arm=arm,time_s=t,
                                        gap_U_per_customer=(scale_refs[mother]-u)/n))
    empirical=pd.DataFrame(records)
    empirical.to_csv(HERE/"convergence_by_mother.csv",index=False)
    return empirical.groupby(["panel","N","arm","time_s","source"]).gap_U_per_customer.mean().groupby(
           ["panel","N","arm","time_s"]).mean().reset_index()


def main():
    data=collect()
    stops=pd.read_csv(HERE/"adaptive_summary.csv").set_index(["panel","N","arm"])
    plt.rcParams.update({"font.family":"DejaVu Sans","font.size":8,"pdf.fonttype":42,
                         "axes.spines.right":False,"axes.spines.top":False,"axes.linewidth":.65})
    fig,axs=plt.subplots(2,2,figsize=(7.1,4.95))
    fig.subplots_adjust(left=.10,right=.98,top=.92,bottom=.20,hspace=.57,wspace=.24)
    for ys,panel in enumerate(("XLTW","Routific")):
        for xs,n in enumerate((500,1000)):
            ax=axs[ys,xs]
            g=data[(data.panel==panel)&(data.N==n)]
            for arm,(label,color,style) in ARMS.items():
                m=g[g.arm==arm].sort_values("time_s")
                ax.plot(m.time_s,m.gap_U_per_customer,color=color,ls=style,lw=1.65,label=label)
            stopping=stops.loc[(panel,n,"reuse_spatial18"),"adaptive_median_stop_s"]
            ax.axvline(stopping,color="#A5AAAC",linestyle=(0,(2,2)),lw=.8,zorder=0)
            ax.text(stopping/180,.95,f"{stopping:g} s",transform=ax.transAxes,ha="center",va="top",
                    color="#53585B",fontsize=7,bbox=dict(facecolor="white",edgecolor="none",pad=.6))
            ax.set_title(f"{panel}   ·   {n:,} customers",loc="left",fontsize=9.5,fontweight="bold",pad=6)
            ax.set_xlim(0,180)
            ax.set_xticks([0,30,60,90,120,150,180])
            ax.set_ylim(bottom=0)
            ax.yaxis.set_major_locator(MaxNLocator(5))
            ax.tick_params(length=3,width=.65)
            if xs==0:
                ax.set_ylabel("Gap (U/customer)")
            if ys==1:
                ax.set_xlabel("Search time (s)")
    handles=[Line2D([],[],color=c,ls=s,lw=1.65,label=l) for l,c,s in ARMS.values()]
    handles.append(Line2D([],[],color="#94989A",ls=":",lw=.9,label="Median V2 adaptive stop"))
    fig.legend(handles=handles,ncol=2,loc="lower center",bbox_to_anchor=(.52,.012),frameon=False,fontsize=8)
    for ext in ("pdf","png"):
        fig.savefig(HERE/f"convergence.{ext}",dpi=265,bbox_inches="tight",pad_inches=.08)
    plt.close(fig)


if __name__=="__main__":
    main()
