"""Plot paired heatmap contributions and the independent comparison ranks."""
import json
from pathlib import Path
import sys

import matplotlib
matplotlib.use("Agg")
import matplotlib.pyplot as plt
from matplotlib.colors import ListedColormap, BoundaryNorm
import numpy as np

HERE = Path(__file__).resolve().parent
def read(name):
    return json.loads((HERE / name).read_text(encoding="utf8"))

def diagnosis():
    d=read("diagnosis.json")["datasets"]
    use=read("mechanism_summary.json")["development"]
    datasets=["VRPTWQ-C2","XTW-p100","GH-p100"]
    labels=["VRPTWQ-C2","XTW","GH"]
    fig,(gain,cost)=plt.subplots(1,2,figsize=(9.3,3.65),layout="constrained",
                                gridspec_kw={"width_ratios":[1.45,1]})
    y=np.arange(3)[::-1]
    for offset,key,label,color in [(.16,"equal_work_gain","Equal repair count","#007b80"),
                                   (-.16,"original_gap","Equal 60 s","#a9551b")]:
        values=[d[k][key] for k in datasets]
        gain.barh(y+offset,values,height=.28,color=color,label=label)
        for yi,v in zip(y+offset,values):
            gain.text(v+(4 if v>0 else -4),yi,f"{v:+.1f}",va="center",
                      ha="left" if v>0 else "right",fontsize=9)
    gain.set(yticks=y,yticklabels=labels,xlim=(-158,355),xlabel="Learned minus matched distance (U)")
    gain.axvline(0,color="#39454a",lw=.8)
    gain.set_title("A   Original SLOT search",loc="left",fontsize=11,fontweight="bold")
    gain.legend(loc="upper center",bbox_to_anchor=(.5,-.24),ncol=2,frameon=False,fontsize=8)
    for offset,label,color,values in [
        (.16,"SLOT replay","#4b647e",[d[k]["forward_percent"] for k in datasets]),
        (-.16,"HYBRID development","#2b9085",[100*use[k]["forward_s"]/60 for k in datasets])]:
        cost.barh(y+offset,values,height=.28,color=color,label=label)
        for yi,v in zip(y+offset,values):cost.text(v+1,yi,f"{v:.1f}%",va="center",fontsize=9)
    cost.set(yticks=y,yticklabels=labels,xlim=(0,110),xlabel="Time in neural forward passes (%)")
    cost.set_title("B   Inference share of runtime",loc="left",fontsize=11,fontweight="bold")
    cost.legend(loc="upper center",bbox_to_anchor=(.5,-.24),ncol=1,frameon=False,fontsize=8)
    for ax in (gain,cost):
        ax.spines["top"].set_visible(False)
        ax.spines["right"].set_visible(False)
    fig.savefig(HERE/"timing_diagnosis.png",dpi=220,bbox_inches="tight")
    plt.close(fig)

def main():
    method = read("locked_method.json")["candidate"]
    phase = read("locked_method.json")["development_phase"]
    development = read(f"results/{phase}/analysis.json")
    validation = read("results/confirm01/analysis.json")
    if read("results/confirm01/independent_audit.json")["endpoints"] != validation["complete"] or validation["complete"] != 891:
        raise ValueError("Publication figure requires complete independently audited cells")
    plt.rcParams.update({"font.size":9, "axes.spines.top":False, "axes.spines.right":False})
    fig, axes = plt.subplots(1, 2, figsize=(10.0,5.15), gridspec_kw={"width_ratios":[1.23,1]},layout="constrained")
    ax, ranks = axes
    order = ["VRPTWQ","XTW-p100","GH-p100"]
    contrast = method+"_D"
    for j, (res,label,suffix,symbol,color,offset) in enumerate([
        (development, "Development", "-C2", "s", "#aa5b18", 0.35),
        (validation, "Independent", "-C1", "o", "#006d76", -0.35),
    ]):
        for i, source in enumerate(order):
            key = source+suffix if i==0 else source
            d = res["sources"][key]["contrasts"][method][contrast]
            y=(2-i)*2+offset
            ax.scatter(d["mean"], y, marker=symbol, color=color, s=48,zorder=3,label=label if i==0 else "")
            if d["ci95"] is not None:
                ax.plot(d["ci95"], [y,y], color=color,lw=1.8,zorder=2)
            ax.annotate(f"{d['mean']:+.1f}", (d["mean"],y),xytext=(0,7),textcoords="offset points",ha="center",color=color)
    ax.axvline(0,color="#505963",lw=0.9,ls="--")
    ax.set(yticks=[4,2,0],yticklabels=["VRPTWQ\n1 geometry","XTW\n10 geometries","GH\n5 geometries"],xlabel="Net benefit difference (U)",ylim=(-1.05,5.0))
    ax.legend(frameon=False,loc="lower center",bbox_to_anchor=(.5,-.27),ncol=2)
    ax.set_title("A   Learned heatmap vs. matched distance",loc="left",fontsize=11,fontweight="bold",pad=21)
    ax.grid(axis="x",color="#dfe3e6",lw=.6)
    keys=["VRPTWQ-C1","XTW-p100","GH-p100"]
    names=sorted(validation["sources"][keys[0]]["scores"],key=lambda m:(m!=method, np.mean([validation["sources"][k]["ranks"][m] for k in keys]),m))
    values=np.array([[validation["sources"][k]["ranks"][m] for k in keys] for m in names])
    cmap=ListedColormap(["#006d76","#61b2ac","#bedfd9","#eef1f2"])
    ranks.imshow(values,cmap=cmap,norm=BoundaryNorm([.5,1.5,2.5,3.5,11.5],4),aspect="auto")
    for r,c in np.ndindex(values.shape):
        ranks.text(c,r,str(values[r,c]),ha="center",va="center",color="white" if values[r,c]==1 else "#263238",
                   fontweight="bold" if values[r,c]<=3 else "normal")
    ranks.set(xticks=range(3),xticklabels=["C1","XTW","GH"],yticks=range(len(names)),yticklabels=names)
    ranks.xaxis.tick_top()
    ranks.tick_params(axis="both",length=0,pad=5)
    ranks.get_yticklabels()[0].set_fontweight("bold")
    for spine in ranks.spines.values(): spine.set_visible(False)
    ranks.set_title("B   Independent ranks among 11 methods",loc="left",fontsize=11,fontweight="bold",pad=12)
    fig.savefig(HERE/"heatmap_validation.png",dpi=230,bbox_inches="tight")
    plt.close(fig)

if __name__=="__main__":
    if sys.argv[1:]==["diagnosis"]:
        diagnosis()
    else:
        main()
