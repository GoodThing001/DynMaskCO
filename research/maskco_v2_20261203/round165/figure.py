"""Draw paired mother-level effects and the preregistered bootstrap intervals."""
import json
from pathlib import Path
import matplotlib
matplotlib.use("Agg")
import matplotlib.pyplot as plt
from matplotlib.lines import Line2D
from matplotlib.ticker import MaxNLocator,StrMethodFormatter
import numpy as np
import pandas as pd

HERE=Path(__file__).resolve().parent
EXT=["ALNS+","cached_ALNS","NDS-Econ","PyVRP-HGS"]


def main():
    methods=json.loads((HERE/"fresh/methods.json").read_text())
    plt.rcParams.update({"font.family":"DejaVu Sans","font.size":8.5,"axes.labelsize":8.5,
                         "axes.titlesize":9,"axes.spines.top":False,"axes.spines.right":False,
                         "axes.linewidth":.65,"xtick.major.width":.65,"pdf.fonttype":42,"svg.fonttype":"none"})
    fig,axes=plt.subplots(2,2,figsize=(7.2,4.55))
    fig.subplots_adjust(left=.15,right=.985,top=.88,bottom=.215,wspace=.24,hspace=.61)
    color="#006972"
    for row,(label,folder) in enumerate((("XLTW",HERE/"fresh/verify01"),("Routific",HERE/"field/field01"))):
        data=pd.read_csv(folder/"endpoints.csv")
        effects=pd.read_csv(folder/"effects.csv")
        for col in range(2):
            ax=axes[row,col]
            ax.axvline(0,color="#65686A",lw=.85,ls=(0,(3,2)),zorder=0)
            labels=[]
            for y,n in enumerate((1000,500,100)):
                primary=methods[str(n)]["primary"]
                sample=data[data.N==n].groupby(["source","mother","arm"]).end_U.mean().unstack()
                avg=sample.groupby("source").mean().mean()
                ref="economic" if col==0 else avg[EXT].idxmax()
                diff=(sample[primary]-sample[ref])/1000
                stat=effects[(effects.N==n)&(effects.metric=="U60")&(effects.left==primary+"/fixed")&
                             (effects.right==ref+"/fixed")].iloc[0]
                offsets=np.resize(np.array([0.,.045,-.045,.08,-.08,.025,-.025,.06]),len(diff))
                ax.scatter(diff,np.full(len(diff),y+.105)+offsets,s=14,facecolors="white",
                           edgecolors="#707780",linewidths=.7,zorder=2,clip_on=False)
                mean,lo,hi=stat["mean"]/1000,stat.lo/1000,stat.hi/1000
                ax.hlines(y-.095,lo,hi,color=color,lw=1.7,zorder=3)
                ax.vlines([lo,hi],y-.14,y-.05,color=color,lw=.9,zorder=3)
                ax.plot(mean,y-.095,marker="s",ms=4.2,color=color,zorder=4)
                labels.append(f"{n:,}  ({len(diff)})")
            ax.set_ylim(-.47,2.45)
            ax.set_yticks(range(3),labels=labels if col==0 else [""]*3)
            ax.tick_params(axis="y",length=0,pad=4)
            ax.tick_params(axis="x",length=3,pad=3)
            ax.xaxis.set_major_locator(MaxNLocator(nbins=5,min_n_ticks=3))
            ax.xaxis.set_major_formatter(StrMethodFormatter("{x:g}"))
            ax.spines["left"].set_visible(False)
            ax.margins(x=.10)
            ax.set_title(("Previous economic solver","Best of four external methods")[col],loc="left",pad=7)
            if col==0:
                ax.set_ylabel("Customers (instances)",labelpad=5)
                ax.text(-.43,1.19,label,transform=ax.transAxes,fontsize=10,fontweight="bold",ha="left",va="bottom")
            if row==1:
                ax.set_xlabel("Net-benefit difference (1,000 U)",labelpad=5)
    handles=[Line2D([],[],ls="none",marker="o",mfc="white",mec="#707780",markersize=4,label="Source instance, two-seed mean"),
             Line2D([],[],color=color,marker="s",markersize=4,linewidth=1.6,label="Panel mean and 95% bootstrap interval")]
    fig.legend(handles=handles,loc="lower center",bbox_to_anchor=(.53,.028),ncol=2,frameon=False,
               columnspacing=1.4,handletextpad=.6,fontsize=8)
    fig.savefig(HERE/"paired_effects.pdf",bbox_inches="tight",pad_inches=.08)
    fig.savefig(HERE/"paired_effects.png",dpi=280,bbox_inches="tight",pad_inches=.08)
    plt.close(fig)


if __name__=="__main__":
    main()
