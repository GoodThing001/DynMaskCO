"""Plot all independent benchmark mothers with the two paired seed outcomes."""
from pathlib import Path
import re
import matplotlib
matplotlib.use("Agg")
import matplotlib.pyplot as plt
from matplotlib.lines import Line2D
from matplotlib.ticker import MaxNLocator,StrMethodFormatter
import numpy as np
import pandas as pd

HERE=Path(__file__).resolve().parent


def main():
    a=pd.read_csv(HERE/"extended01/endpoints.csv")
    values=a.pivot(index=["source","mother","seed"],columns="arm",values="end_U")
    mothers=sorted(a.mother.unique(),key=lambda s:int(re.search(r"n(\d+)",s)[1]))
    plt.rcParams.update({"font.family":"DejaVu Sans","font.size":8,"axes.spines.top":False,
                         "axes.spines.right":False,"axes.linewidth":.6,"pdf.fonttype":42})
    fig,axes=plt.subplots(1,2,figsize=(7.15,6.7),sharey=True)
    fig.subplots_adjust(left=.13,right=.98,top=.88,bottom=.15,wspace=.22)
    sides=[("reuse_spatial18","cached_ALNS","a   V2 vs. cached ALNS","#006972"),
           ("heatmap_start","permuted_heat","b   Real vs. permuted heatmap","#79452E")]
    for ax,(l,r,label,color) in zip(axes,sides):
        diff=(values[l]-values[r]).unstack("seed").droplevel("source").loc[mothers]
        mean=diff.mean(axis=1)
        y=np.arange(len(mothers))
        for lo in (0,20):
            ax.axhspan(lo-.45,lo+9.45,color="#F2F4F4",zorder=0)
        ax.axvline(0,color="#515151",lw=.8,ls=(0,(3,2)),zorder=1)
        ax.hlines(y,diff.min(axis=1),diff.max(axis=1),colors="#878D92",lw=.85,zorder=2)
        for seed in diff:
            ax.scatter(diff[seed],y,s=8,facecolors="white",edgecolors="#878D92",lw=.65,zorder=3)
        ax.scatter(mean,y,s=17,color=color,linewidths=0,zorder=4)
        ax.set_title(label,loc="left",fontsize=10,fontweight="bold",pad=24)
        ax.text(0,1.016,f"Mean {mean.mean():+,.0f} U   ·   {(mean>.01).sum()}/{len(mean)} wins",
                transform=ax.transAxes,color=color,fontsize=8.2,va="bottom")
        ax.set_xlabel("Paired 60-second net-benefit difference (U)",labelpad=5)
        ax.xaxis.set_major_locator(MaxNLocator(4))
        ax.xaxis.set_major_formatter(StrMethodFormatter("{x:,.0f}"))
        ax.set_ylim(len(mothers)-.45,-.55)
        ax.set_yticks(y,labels=[s.split("-")[-1] for s in mothers],fontsize=7)
        ax.tick_params(axis="y",length=0,pad=3)
        ax.tick_params(axis="x",width=.6,length=3)
        ax.spines["left"].set_visible(False)
    axes[0].set_ylabel("Original XLTW instance",labelpad=7)
    fig.legend(handles=[Line2D([],[],ls="none",marker="o",mfc=color,mec=color,markersize=4,label=lab)
                        for color,lab in (("#006972","V2 contrast, two-seed mean"),
                                          ("#79452E","Heatmap contrast, two-seed mean"))]+[
                        Line2D([],[],marker="o",mfc="white",mec="#878D92",color="#878D92",lw=.8,
                               markersize=3,label="Individual seed range")],
               loc="lower center",bbox_to_anchor=(.53,.045),ncol=3,frameon=False,fontsize=7.2,
               handlelength=1.4,columnspacing=1.4)
    for suffix in ("pdf","png"):
        fig.savefig(HERE/f"paired_mothers.{suffix}",dpi=250,bbox_inches="tight",pad_inches=.08)
    plt.close(fig)


if __name__=="__main__":
    main()
