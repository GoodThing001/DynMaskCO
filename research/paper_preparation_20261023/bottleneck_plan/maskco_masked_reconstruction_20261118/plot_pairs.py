"""Display both observed search seeds and their mean for each paired geometry."""
from pathlib import Path
import json

import matplotlib
matplotlib.use("Agg")
import matplotlib.pyplot as plt
from matplotlib.lines import Line2D
import numpy as np

HERE=Path(__file__).resolve().parent


def read(p):
    return json.loads(p.read_text(encoding="utf8"))


def contrast(folder,left,right):
    rows=[read(p) for p in folder.glob("*.json")]
    lookup={(r["case"],r["seed"],r["arm"]):r for r in rows}
    cases=sorted({r["case"] for r in rows},key=lambda x:int(x.split("_")[1][1:]))
    seeds=[24700,24701]
    if len(cases)!=11 or any(lookup[c,s,a]["status"]!="AUDITED" for c in cases for s in seeds for a in (left,right)):
        raise ValueError("A full audited pair is required for each geometry")
    return cases,np.array([[lookup[c,s,left]["U"]-lookup[c,s,right]["U"] for s in seeds] for c in cases])


def render(panels,destination):
    plt.rcParams.update({"font.family":"sans-serif","font.sans-serif":["Microsoft YaHei","DejaVu Sans"],
                         "axes.unicode_minus":False,"font.size":10,"axes.spines.top":False,
                         "axes.spines.right":False,"axes.spines.left":False,"axes.spines.bottom":False})
    fig,axes=plt.subplots(1,len(panels),figsize=(4.15*len(panels)+1.1,5.7),sharex=True,sharey=True,squeeze=False)
    fig.subplots_adjust(left=.08,right=.98,bottom=.17,top=.76,wspace=.15)
    fig.suptitle("MASKCO 重构改进在各开发几何上的表现",x=.035,y=.985,ha="left",fontsize=16,fontweight="bold",color="#172d38")
    colors=["#28759b","#c27722"]
    legend=[Line2D([],[],linestyle="none",marker="o",color=colors[0],label="搜索种子 24700"),
            Line2D([],[],linestyle="none",marker="^",color=colors[1],label="搜索种子 24701"),
            Line2D([],[],linestyle="none",marker="D",color="#142f3a",label="两种子均值")]
    fig.legend(handles=legend,loc="upper left",bbox_to_anchor=(.029,.922),ncol=3,frameon=False,handletextpad=.2)
    maximum=max(1.,max(float(np.abs(x).max()) for _,_,x in panels))*1.08
    for ax,(title,cases,data) in zip(axes[0],panels):
        ypos=np.arange(len(cases))[::-1]
        ax.axvline(0,linewidth=1,color="#70818a",zorder=1)
        for y,(a,b) in zip(ypos,data):
            ax.plot([a,b],[y,y],color="#becbd0",linewidth=1.4,zorder=2)
        for j,shape in enumerate(("o","^")):
            ax.scatter(data[:,j],ypos,s=29,c=colors[j],marker=shape,zorder=3)
        ax.scatter(data.mean(axis=1),ypos,s=13,c="#142f3a",marker="D",zorder=4)
        ax.set_yticks(ypos,[c.split("_")[1] for c in cases])
        ax.set_xlim(-maximum,maximum)
        ax.set_ylim(-.6,len(cases)-.4)
        ax.set_title(title+"\n"+f"几何等权均差 {data.mean():+.1f} U",fontsize=11,loc="left",pad=8)
        ax.grid(axis="y",color="#e8edef",linewidth=.6)
        ax.tick_params(length=0,labelsize=9,pad=4)
        ax.locator_params(axis="x",nbins=5)
    fig.supxlabel("60 秒独立审计净效益差（U）  ·  正值表示减号左侧方法收益更高",y=.055,fontsize=10)
    fig.savefig(destination,dpi=230,facecolor="white")
    plt.close(fig)


def main():
    status=read(HERE/"program_close.json")
    base=HERE/"run01/recovered/A/cells"
    panels=[("平衡损失 − 原损失",*contrast(base,"BALANCED","BASE"))]
    if status["decoder"]:
        source=HERE/"run02/recovered/outputs/cells"
        panels += [("新状态 − 重复旧状态",*contrast(source,"REFRESH","REPLAY")),
                   ("新状态 − 单次预测",*contrast(source,"REFRESH","SINGLE"))]
    else:
        panels.append(("平衡损失 − 距离排序",*contrast(base,"BALANCED","DIST")))
        b=HERE/"run01/recovered/B"
        if (b/"summary.json").exists():
            panels.append(("第二训练根，平衡损失 − 原损失",*contrast(b/"cells","BALANCED","BASE")))
    render(panels,HERE/"paired_geometry.png")

if __name__=="__main__":main()

