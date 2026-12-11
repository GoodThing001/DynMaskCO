"""Plot paired net-benefit differences on the two search alignments."""
import csv
from pathlib import Path

import matplotlib
matplotlib.use("Agg")
import matplotlib.pyplot as plt
from matplotlib.ticker import StrMethodFormatter

HERE=Path(__file__).resolve().parent


def read(name):
    with (HERE/f"{name}.csv").open(encoding="utf-8-sig",newline="") as handle:
        return list(csv.DictReader(handle))


def main():
    plt.rcParams.update({"font.family":"serif","font.serif":["Times New Roman","DejaVu Serif"],
                         "font.size":9,"pdf.fonttype":42})
    fig,axes=plt.subplots(2,2,figsize=(8.7,4.65),sharex="col")
    source=(read("等墙钟对齐"),read("等迭代对齐"))
    for i,case in enumerate(("n2821","n8766")):
        for j,field in enumerate(("seconds","iteration")):
            ax=axes[i,j]
            for seed,color,style,marker in (("74821","#245875","-","o"),("74822","#a95c31","--","s")):
                sub=[r for r in source[j] if r["mother"].endswith(case) and r["seed"]==seed
                     and r["delta_U"] and (j or int(r[field])>=5)]
                ax.plot([int(r[field]) for r in sub],[float(r["delta_U"]) for r in sub],
                        color=color,ls=style,marker=marker if not j else None,ms=3,lw=1.35,label=f"Seed {seed}")
            ax.axhline(0,color=".56",lw=.7,zorder=0)
            ax.grid(axis="y",alpha=.16)
            ax.set_title(case,loc="left",fontsize=10,fontweight="bold")
            for edge in ("top","right"):
                ax.spines[edge].set_visible(False)
            if j:
                ax.set_ylim(-1,1)
                ax.set_yticks([-1,0,1])
                ax.xaxis.set_major_formatter(StrMethodFormatter("{x:,.0f}"))
            if not i and not j:
                ax.legend(frameon=False,ncol=2,fontsize=8,loc="upper right")
    axes[1,0].set_xlabel("Elapsed wall time (s)")
    axes[1,1].set_xlabel("Common search iteration")
    fig.supylabel("Accelerated minus frozen V2 (U)",fontsize=10)
    fig.tight_layout(w_pad=2,h_pad=1.0)
    for ext in ("pdf","png"):
        fig.savefig(HERE/f"搜索轨迹对齐.{ext}",dpi=300,bbox_inches="tight")


if __name__=="__main__":
    main()
