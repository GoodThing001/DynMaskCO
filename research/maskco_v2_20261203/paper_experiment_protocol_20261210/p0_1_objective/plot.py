"""Plot the matched full-objective returns and the corresponding cost changes."""
from argparse import ArgumentParser
import csv
from pathlib import Path

import matplotlib
matplotlib.use("Agg")
import matplotlib.pyplot as plt
from matplotlib.ticker import StrMethodFormatter
import numpy as np

HERE = Path(__file__).resolve().parent
COMPONENTS = (
    ("saved_quality_loss_value_U", "Spoilage", "#24657C"),
    ("saved_refrigeration_cost_U", "Refrigeration", "#BC8046"),
    ("saved_transport_cost_U", "Travel", "#4E7A62"),
)
LABELS = ("Without spoilage cost", "Without refrigeration cost", "Distance only")


def main():
    parser = ArgumentParser(description=__doc__)
    parser.add_argument("attempt", nargs="?", default="run02")
    args = parser.parse_args()
    folder = HERE/f"{args.attempt}_summary"
    with (folder/"配对差与统计.csv").open(encoding="utf-8-sig", newline="") as file:
        data = list(csv.DictReader(file))
    plt.rcParams.update({"font.family":"serif","font.serif":["Times New Roman","DejaVu Serif"],
                         "font.size":10,"pdf.fonttype":42,"axes.unicode_minus":False})
    fig, axes = plt.subplots(2,2,figsize=(9.4,5.35),gridspec_kw={"width_ratios":[1.,1.13]})
    y = np.arange(3)
    for i,n in enumerate(("500","1000")):
        rows = [r for r in data if r["N"] == n]
        benefit, cost = axes[i]
        for j,r in enumerate(rows):
            x, lo, hi = (float(r[k]) for k in ("delta_U","low95","high95"))
            benefit.hlines(j, lo, hi, lw=1.1, color="#24657C")
            benefit.vlines([lo,hi], j-.09, j+.09, lw=1., color="#24657C")
            benefit.plot(x,j,"o",ms=4.7,color="#24657C")
        benefit.set_yticks(y, LABELS)
        benefit.set_title(f"{int(n):,} customers", loc="left", fontweight="bold",fontsize=11)
        for j,(field,title,color) in enumerate(COMPONENTS):
            cost.barh(y+(j-1)*.23,[float(r[field]) for r in rows],height=.21,color=color,label=title)
        cost.set_yticks(y, [])
        for ax in (benefit,cost):
            ax.set_ylim(2.5,-.5)
            ax.axvline(0,color=".4",lw=.85)
            ax.grid(axis="x",alpha=.18)
            ax.tick_params(axis="y",length=0)
            ax.xaxis.set_major_formatter(StrMethodFormatter("{x:,.0f}"))
            for border in ("top","right","left"):
                ax.spines[border].set_visible(False)
        if i == 0:
            cost.legend(frameon=False,ncol=3,loc="lower left",bbox_to_anchor=(0,1.01),fontsize=9)
    axes[1,0].set_xlabel("Net-benefit gain with the full objective (U)")
    axes[1,1].set_xlabel("Cost saving with the full objective (U)")
    fig.tight_layout(w_pad=2.4,h_pad=1.2)
    for extension in ("pdf","png"):
        fig.savefig(folder/f"冷链经济目标消融.{extension}",dpi=300,bbox_inches="tight",pad_inches=.1)


if __name__ == "__main__":
    main()
