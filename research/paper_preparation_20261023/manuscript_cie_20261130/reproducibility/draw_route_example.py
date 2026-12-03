"""Plot the paired archived fleets with a separately obtained VRPPDL instance."""
import argparse
import json
import math
from pathlib import Path

import matplotlib.pyplot as plt
from matplotlib.lines import Line2D
from matplotlib.patches import Rectangle
import numpy as np

from draw_figures import BLUE, ORANGE, INK, MUTED


def locations(path):
    text = path.read_text(encoding="utf-8-sig")
    if text.split()[0] != "BE_MO_1_F":
        raise ValueError("The figure uses BE_MO_1_F")
    section = text.split("[Nodes/requests]")[1].splitlines()[1:]
    records = [line.split() for line in section if line.strip()]
    depot = next(r for r in records if r[0] == "0" and r[4] == "-1")
    deliveries = [r for r in records if r[4] == "1" and r[1] == "0"
                  and int(r[8]) == 0 and int(r[9]) == 86400][:100]
    if len(deliveries) != 100:
        raise ValueError("Expected 100 admitted deliveries")
    focus = max(range(1, 101), key=lambda i: int(deliveries[i-1][6]))
    lat0, lon0 = map(math.radians, map(float, depot[2:4]))
    coordinates = []
    for rec in [depot, *deliveries]:
        lat, lon = map(math.radians, map(float, rec[2:4]))
        east = math.cos(lat)*math.sin(lon-lon0)
        north = math.cos(lat0)*math.sin(lat)-math.sin(lat0)*math.cos(lat)*math.cos(lon-lon0)
        dot = math.sin(lat0)*math.sin(lat)+math.cos(lat0)*math.cos(lat)*math.cos(lon-lon0)
        radius = 6371.0*math.atan2(math.hypot(east,north),dot)
        theta = math.atan2(east,north)
        coordinates.append([radius*math.sin(theta),radius*math.cos(theta)])
    return np.array(coordinates), focus


def draw(record, instance, output):
    xy, focus = locations(instance)
    if focus != record["selected_customer"]:
        raise ValueError("Selected maximum-demand customer differs from the archived case")
    fleets = record["fleets"]
    methods = ["ALNS","ORDER_SPLIT"]
    routes = [set(map(tuple, fleets[m]["routes"])) for m in methods]
    shared = routes[0] & routes[1]
    focus_route = next(route for route in shared if focus in route)
    fig = plt.figure(figsize=(7, 3.75))
    grids = fig.add_gridspec(2, 2, left=.04, right=.974, top=.83, bottom=.205,
                            wspace=.10, hspace=.10, height_ratios=[.62,1.06])
    detail_xlim, detail_ylim = (-88,26),(-45,30)
    full_xlim = (xy[:,0].min()-7, xy[:,0].max()+7)
    full_ylim = (xy[:,1].min()-9, xy[:,1].max()+9)
    for col, (method, name, color) in enumerate(zip(methods, ("ALNS","MaskCO–OrderSplit"), (ORANGE,BLUE))):
        fleet = fleets[method]
        left = .04 + col*.484
        fig.text(left,.957, f"{'ab'[col]}   {name}", fontweight="bold",fontsize=11,color=color)
        fig.text(left,.884, f"{len(routes[col])} vehicles   ·   {fleet['net_benefit_U']:,.2f} U",
                 fontsize=9.0, color=INK)
        for row, (xlim,ylim) in enumerate(((full_xlim,full_ylim),(detail_xlim,detail_ylim))):
            ax = fig.add_subplot(grids[row,col])
            ax.set(xlim=xlim,ylim=ylim, aspect="equal")
            ax.set_facecolor("#fafbfb")
            ax.tick_params(bottom=False,left=False,labelbottom=False,labelleft=False)
            for s in ax.spines.values():
                s.set(color="#d3dfe2",linewidth=.55)
            def line(route, col, width, z, alpha=1):
                path = xy[[0,*route,0]]
                ax.plot(path[:,0],path[:,1],color=col,lw=width,zorder=z,alpha=alpha,
                        solid_capstyle="round",solid_joinstyle="round",clip_on=True)
            for route in sorted(routes[col]-shared):
                line(route,color,.65 if row==0 else .88,2,.56)
            for route in sorted(shared-{focus_route}):
                line(route,"#8c989d",.92,3,.95)
            line(focus_route, "white",2.55,4,.86)
            line(focus_route, INK,1.18,5)
            ax.scatter(xy[1:,0],xy[1:,1],s=3.6 if row==0 else 5.0,fc="#727f83",ec="white",
                       lw=.18,zorder=6,alpha=.92)
            ax.scatter(*xy[0],marker="s",s=24,fc=INK,ec="white",lw=.55,zorder=8)
            ax.scatter(*xy[focus],marker="*",s=65,fc="#ffdd78",ec=INK,lw=.65,zorder=9)
            if row==0:
                ax.add_patch(Rectangle((detail_xlim[0],detail_ylim[0]),np.ptp(detail_xlim),np.ptp(detail_ylim),
                                       fill=False,ec=MUTED,ls=(0,(2,3)),lw=.55,zorder=1))
            else:
                ax.plot([-86,-66],[27.2,27.2], color=INK,lw=1.45)
                ax.text(-76,25.2,"20 km",ha="center",va="top",color=INK,fontsize=6.7)
    handles = [Line2D([],[],ls="",marker="s",color=INK,ms=4,label="Depot"),
               Line2D([],[],ls="",marker="*",mfc="#ffdd78",mec=INK,mew=.6,ms=8,label="Largest delivery"),
               Line2D([],[],color=INK,lw=1.3,label="Its route"),
               Line2D([],[],color="#8c989d",lw=1.3,label="Other shared route"),
               Line2D([],[],color=ORANGE,lw=1.25,label="ALNS only"),
               Line2D([],[],color=BLUE,lw=1.25,label="Proposed only")]
    fig.legend(handles=handles,loc="lower center",bbox_to_anchor=(.5,.095),frameon=False,
               ncol=6,fontsize=7.3,handlelength=1.25,columnspacing=.80,handletextpad=.32)
    difference = fleets["ORDER_SPLIT"]["net_benefit_U"] - fleets["ALNS"]["net_benefit_U"]
    fig.text(.5,.035, f"Fleet net-benefit gain: {difference:+.2f} U",ha="center",
             color=INK,fontsize=9.0,fontweight="bold")
    output.parent.mkdir(parents=True,exist_ok=True)
    fig.savefig(output,metadata={"Title":"Archived fleets for the Belgian Monday delivery day"})
    plt.close(fig)


if __name__ == "__main__":
    here = Path(__file__).resolve().parent
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument("--instance",type=Path, required=True,
                        help="Original author-supplied BE_MO_1_F.txt")
    parser.add_argument("--data",type=Path,default=here/"data"/"route_example.json")
    parser.add_argument("--out",type=Path,default=here/"reproduced"/"route_example.pdf")
    cfg = parser.parse_args()
    draw(json.loads(cfg.data.read_text("utf-8")),cfg.instance,cfg.out)
