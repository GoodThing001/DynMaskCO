"""Draw vector evidence and mechanism figures from the packaged study data."""
import argparse
import json
from pathlib import Path

import matplotlib
matplotlib.use("Agg")
import matplotlib.pyplot as plt
from matplotlib.lines import Line2D
from matplotlib.patches import Rectangle
import numpy as np

HERE = Path(__file__).resolve().parent
OUT = HERE.parent / "overleaf/figures"
DATA = json.loads((HERE / "data/figure_values.json").read_text(encoding="utf8"))
BLUE, ORANGE = "#2166ac", "#b35806"
SOURCES = ("VRPPDL-p100", "XTW-p100", "RWVRP-p100")
plt.rcParams.update({"font.family": "DejaVu Serif", "font.size": 9, "axes.titlesize": 10,
                     "pdf.fonttype": 42, "svg.fonttype": "none", "axes.linewidth": .7})


def finish(fig, name):
    fig.savefig(OUT / (name + ".pdf"), bbox_inches="tight")
    fig.savefig(HERE.parent / "review" / (name + ".png"), dpi=160, bbox_inches="tight")
    plt.close(fig)


def axis(ax):
    ax.spines[["top", "right"]].set_visible(False)
    ax.grid(axis="x", lw=.4, color=".9")


def mechanism():
    fig, axes = plt.subplots(1, 3, figsize=(7.1, 2.7), gridspec_kw={"width_ratios": [1, 1, 1.15]})
    for ax in axes:
        ax.set_xlim(0, 4); ax.set_ylim(0, 4); ax.axis("off")
    axes[0].set_title("(a) Masked fleet", loc="left")
    axes[1].set_title("(b) Candidate order", loc="left")
    axes[2].set_title("(c) Economic partition", loc="left")
    for y, labels, color, shape in [(2.8, "ABC", BLUE, "o"), (1.5, "DEF", ORANGE, "s")]:
        for i, label in enumerate(labels):
            x = .7 + i * 1.25
            axes[0].scatter(x, y, marker=shape, s=165, facecolors="white", edgecolors=color, zorder=3)
            axes[0].text(x, y, label, ha="center", va="center", fontsize=8)
        axes[0].plot([.7,1.95],[y,y], color=color, lw=1.2)
        axes[0].plot([1.95,3.2],[y,y], color=".6", lw=1, ls="--")
    axes[0].text(2, .5, "Solid: observed adjacency\nDashed: masked adjacency", ha="center", fontsize=7.2)
    sequence = "ADBECF"
    for i, label in enumerate(sequence):
        x = .25 + i * .67
        color, shape = (BLUE,"o") if label in "ABC" else (ORANGE,"s")
        if i: axes[1].plot([x-.67,x],[2.45,2.45],color=".55",lw=.9,zorder=1)
        axes[1].scatter(x,2.45,marker=shape,s=130,facecolors="white",edgecolors=color,zorder=2)
        axes[1].text(x,2.45,label,ha="center",va="center",fontsize=7)
    axes[1].text(2,1.25,"Scores guide complete orders\nacross incumbent routes",ha="center",fontsize=7.8)
    axes[1].text(2,.5,r"$\pi=(A,D,B,E,C,F)$",ha="center",fontsize=10)
    axes[2].text(2,3.2,r"$V_j=\max_{i<j}\{V_i+w_{ij}\}$",ha="center",fontsize=11)
    axes[2].text(2,2.55,"Feasible segment value",ha="center",fontsize=8)
    for y, route in [(1.7,"0  →  A  →  D  →  B  →  0"),(1.0,"0  →  E  →  C  →  F  →  0")]:
        axes[2].text(2,y,route,ha="center",fontsize=7.6)
    axes[2].text(2,.3,"Illustrative cut; 0 denotes depot",ha="center",fontsize=7.2)
    fig.subplots_adjust(wspace=.28,top=.82,bottom=.04)
    finish(fig,"mechanism")


def effects():
    fig, axes = plt.subplots(1,2,figsize=(7.1,3.3),sharey=True)
    for col, ax in enumerate(axes):
        axis(ax); ax.axvline(0,color=".5",ls="--",lw=.8)
        ax.set_title(["(a) Best external method","(b) Matched distance"][col],loc="left")
        for i,s in enumerate(SOURCES):
            panel=DATA["panels"][s]
            stat=panel["contrasts"][panel["strongest_external"] if col==0 else "ORDER_SPLIT_D"]
            vals=np.array(list(stat["by_geometry"].values()))
            offsets=np.linspace(-.12,.12,len(vals))
            ax.scatter(vals,i+.20+offsets,s=15,facecolors="none",edgecolors=".5",linewidths=.7)
            value=stat["mean"];lo,hi=stat["ci95"]
            ax.errorbar(value,i-.14,xerr=[[value-lo],[hi-value]],fmt="D",ms=4,capsize=2,color=BLUE if col==0 else ORANGE)
        ax.set_xlabel("Paired net-benefit difference (U)")
    axes[0].set_yticks(range(3),["VRPPDL (10)","XTW (8)","RWVRP (8)"])
    axes[0].set_ylim(2.65,-.6)
    fig.legend(handles=[Line2D([],[],marker="o",mfc="none",mec=".5",ls="",label="Case mean"),
                        Line2D([],[],marker="D",color=BLUE,label="Source mean and 95% interval")],
               loc="lower center",ncol=2,frameon=False,fontsize=8)
    fig.subplots_adjust(left=.17,right=.98,wspace=.2,bottom=.26,top=.83)
    finish(fig,"paired_effects")


def ranks():
    cross=DATA["equal_source"]
    rankdata=[DATA["panels"][s]["external_plus_candidate_ranks"] for s in SOURCES]
    names=["ORDER_SPLIT"]+[n for n in sorted(cross,key=lambda n:cross[n]["mean_U"]) if n in rankdata[0]]
    matrix=np.array([[r[n] for r in rankdata] for n in names])
    fig,(ax,bx)=plt.subplots(1,2,figsize=(7.1,4.3),gridspec_kw={"width_ratios":[.8,1.1]})
    ax.imshow(matrix,cmap="Greys_r",vmin=0,vmax=15,aspect="auto")
    for i,row in enumerate(matrix):
        for j,v in enumerate(row): ax.text(j,i,str(v),ha="center",va="center",color="white" if v<=5 else "black",fontsize=8)
    ax.set_xticks(range(3),["VRPPDL","XTW","RWVRP"])
    ax.xaxis.tick_top(); ax.tick_params(length=0)
    ax.set_yticks(range(len(names)),["MaskCO--OrderSplit" if n=="ORDER_SPLIT" else n for n in names])
    ax.set_title("(a) Source rank",loc="left",pad=25)
    bx.set_title("(b) Advantage over comparator",loc="left",pad=25)
    axis(bx);bx.set_xscale("log");bx.set_ylim(len(names)-.5,-.5);bx.set_yticks([])
    bx.text(40,0,"Reference",va="center",fontsize=8,color=".4")
    for i,n in enumerate(names[1:],1):
        r=cross[n];value=r["mean_U"];lo,hi=r["interval_U"]
        bx.errorbar(value,i,xerr=[[value-lo],[hi-value]],fmt="o",ms=3.5,capsize=2,color=BLUE)
    bx.set_xlim(30, 6500)
    bx.set_xticks([50, 200, 1000, 4000], ["50", "200", "1,000", "4,000"])
    bx.set_xlabel("Net-benefit difference (U; log scale)")
    fig.subplots_adjust(left=.24,right=.98,bottom=.13,top=.83,wspace=.20)
    finish(fig,"benchmark_ranks")


def retail():
    rows=sorted(DATA["cities"],key=lambda r:-float(r["delta_panel_best"]))
    fig,axes=plt.subplots(1,2,figsize=(7.1,3.5),sharey=True)
    for ax,key,color,title in zip(axes,["delta_panel_best","delta_matched"],[BLUE,ORANGE],["(a) Original ALNS","(b) Matched distance"]):
        axis(ax);ax.axvline(0,lw=.8,color=".5");ax.set_title(title,loc="left")
        values=[float(r[key]) for r in rows]
        ax.scatter(values,range(len(rows)),s=22,color=color)
        ax.hlines(range(len(rows)),0,values,lw=.8,color=color)
        ax.set_xlabel("Net-benefit difference (U)")
    axes[0].set_yticks(range(len(rows)),[r["city"] for r in rows]);axes[0].invert_yaxis()
    fig.subplots_adjust(left=.24,right=.98,bottom=.18,top=.86,wspace=.25)
    finish(fig,"retail_heterogeneity")


def routes(instance):
    record=json.loads((HERE/"data/route_example.json").read_text())
    from load_route_instance import locations
    xy, focus = locations(instance)
    if focus != record["selected_customer"]:
        raise ValueError("Route example customer identity differs")
    fleets=record["fleets"];methods=["ALNS","ORDER_SPLIT"]
    sets=[set(map(tuple,fleets[m]["routes"])) for m in methods]
    shared=sets[0]&sets[1]
    focusroute=next(r for r in shared if focus in r)
    fig,axes=plt.subplots(2,2,figsize=(7.1,5.1),sharex="row",sharey="row")
    bounds=[((xy[:,0].min()-8,xy[:,0].max()+8),(xy[:,1].min()-8,xy[:,1].max()+8)),((-88,26),(-45,30))]
    for c,(m,color) in enumerate(zip(methods,[ORANGE,BLUE])):
        axes[0,c].set_title(["(a) Original ALNS","(b) MaskCO--OrderSplit"][c],loc="left")
        for row,(xlim,ylim) in enumerate(bounds):
            ax=axes[row,c];ax.set_aspect("equal",adjustable="box")
            ax.set_xlim(xlim);ax.set_ylim(ylim)
            for route in sets[c]:
                line=xy[[0,*route,0]]
                chosen=route==focusroute
                ax.plot(line[:,0],line[:,1],color="black" if chosen else ".65" if route in shared else color,
                        lw=1.1 if chosen else .65,alpha=1 if chosen else .75,zorder=2)
            ax.scatter(xy[1:,0],xy[1:,1],s=6,c="white",edgecolors=".25",lw=.4,zorder=3)
            ax.scatter(*xy[0],s=28,c="black",marker="s",zorder=5)
            ax.scatter(*xy[focus],s=65,c="white",edgecolors="black",marker="*",zorder=6)
            if row==0: ax.add_patch(Rectangle((-88,-45),114,75,fill=False,ls="--",ec=".4",lw=.7))
            ax.spines[["top","right"]].set_visible(False)
            if c==0: ax.set_ylabel("Northing (km)")
            if row==1: ax.set_xlabel("Easting (km)")
            ax.tick_params(labelsize=7)
    handles=[Line2D([],[],color=".65",lw=1,label="Shared routes"),Line2D([],[],color=ORANGE,lw=1,label="ALNS-only routes"),
             Line2D([],[],color=BLUE,lw=1,label="Proposed-only routes"),Line2D([],[],marker="s",color="black",ls="",label="Depot"),
             Line2D([],[],marker="*",mfc="white",mec="black",ls="",label="Largest delivery")]
    fig.legend(handles=handles,loc="lower center",ncol=3,frameon=False,fontsize=7.5)
    fig.subplots_adjust(left=.1,right=.98,top=.91,bottom=.17,hspace=.26,wspace=.2)
    finish(fig,"route_example")


if __name__=="__main__":
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument("--instance", type=Path, required=True, help="Author-supplied BE_MO_1_F.txt")
    args = parser.parse_args()
    (HERE.parent / "review").mkdir(exist_ok=True)
    mechanism();effects();ranks();retail();routes(args.instance)
