"""Assemble the paper archive from named versions and audited figures."""
from pathlib import Path
from urllib.parse import unquote
import re
import shutil

import matplotlib
matplotlib.use("Agg")
import matplotlib.pyplot as plt
from matplotlib.patches import FancyBboxPatch
import numpy as np

HERE = Path(__file__).resolve().parent
V2 = HERE.parent
ROOT = V2.parents[1]
OLD = V2.parent / "paper_preparation_20261023/manuscript_cie_20261130"
OUT = HERE / "DynMaskCO-CC"
DOC = OUT / "01_论文文档"
FIG = OUT / "02_论文图"
DATA = OUT / "03_对照表与数据"
HISTORY = OUT / "04_历史论文稿"
DESTINATIONS = {}


def register(source, target):
    DESTINATIONS[source.resolve()] = target


def sources():
    docs = {
        "论文主线_20261210.md": "论文主线与证据边界.md",
        "期刊实验清单_20261210.md": "期刊实验清单.md",
        "audit_20261210/论文主结果表.md": "60秒外部主结果.md",
        "audit_20261210/论文消融结果表.md": "模块消融结果.md",
        "audit_20261210/MASKCO_V2实验结果深度审计报告.md": "实验结果审计.md",
        "budget_validation_20261210/补充验证报告.md": "时间预算与补充验证.md",
        "round165/运行说明.md": "冻结方法复现说明.md",
        "round165/前瞻验证明细.md": "XLTW三规模前瞻验证.md",
        "round165/extended/RESULTS.md": "XLTW独立500客确认.md",
        "round169_solomon_full/RESULTS.md": "Solomon六类全量对照.md",
        "round168_journal_development/RESULTS.md": "小规模最优性与开发结果.md",
        "round165/heat100/RESULTS.md": "100客热图三臂确认.md",
        "round165/road/RESULTS.md": "Routific有向道路与原车队.md",
        "round166_athens/RESULTS.md": "雅典九日运营外测.md",
        "round166_athens/CAPACITY_RESULTS.md": "雅典四车紧车队结果.md",
        "quick_first_holdout_20261210/外测结果.md": "Routific快首解千客外测.md",
        "economic_constructor_speed_20261210/实验结果.md": "原经济构造加速报告.md",
        "search_alignment_20261210/轨迹对齐结果.md": "两例60秒搜索对齐.md",
    }
    for source, filename in docs.items():
        path = V2 / source
        if path.is_file():
            register(path, DOC / "02_实验证据" / filename)
    figures = {
        "audit_20261210/时间质量曲线": ("03_时间与收敛", "时间质量曲线"),
        "budget_validation_20261210/论文图_预算效率": ("03_时间与收敛", "预算与首次可行"),
        "round165/convergence": ("03_时间与收敛", "固定与自适应收敛"),
        "round165/paired_effects": ("02_主结果", "三规模XLTW前瞻配对"),
        "round165/extended/paired_mothers": ("02_主结果", "独立500客配对"),
        "round166_athens/paired_days": ("05_运营外测", "雅典九天运营配对"),
        "search_alignment_20261210/搜索轨迹对齐": ("03_时间与收敛", "两例搜索轨迹对齐"),
    }
    for base, (group, title) in figures.items():
        for ext in (".pdf", ".png"):
            path = V2 / f"{base}{ext}"
            if path.is_file():
                register(path, FIG / group / f"{title}{ext}")
    batches = {
        "全方法原始汇总": ("single_table_20261210", ("table_data.json", "batch60_compact.json.gz",
                                                   "legacy60_compact.json.gz", "recovery60_compact.json.gz")),
        "外部方法配对": ("audit_20261210", ("全外部方法配对统计.csv", "逐实例对照_严格缓存ALNS.csv",
                                          "限时轨迹汇总.csv")),
        "学习与预算": ("budget_validation_20261210", ("共同父解学习消融.csv", "独立截止配对.csv", "多种子母例配对.csv")),
        "雅典运营": ("round166_athens", ("daily_effects.csv", "capacity_effects.csv")),
        "千客快首解外测": ("quick_first_holdout_20261210", ("逐运行结果.csv", "60秒逐母例配对.csv")),
        "经济构造加速": ("economic_constructor_speed_20261210", ("逐运行结果.csv", "逐母例配对.csv",
                                                          "构造一致性.csv", "15次超时分段.csv")),
        "两例搜索轨迹对齐": ("search_alignment_20261210", ("逐种子对齐.csv", "等墙钟对齐.csv",
                                                      "等迭代对齐.csv")),
    }
    for group,(directory,names) in batches.items():
        for name in names:
            source=V2/directory/name
            if source.is_file():
                register(source,DATA/"配表数据"/group/name)
    for name in ("MaskCO_CIE_Manuscript.pdf","METHOD_FREEZE.md","README.md"):
        register(OLD/name,HISTORY/"20261130_百客稿"/name)
    for path in (OLD/"overleaf").rglob("*"):
        if path.is_file():
            register(path,HISTORY/"20261130_百客稿"/path.relative_to(OLD))


def copy_materials():
    for source,target in DESTINATIONS.items():
        target.parent.mkdir(parents=True,exist_ok=True)
        if source.suffix.lower() != ".md":
            shutil.copy2(source,target)
            continue
        def link(match):
            label, raw=match.groups()
            raw=raw.removeprefix("<").removesuffix(">")
            if re.match(r"[a-zA-Z][\w+.-]*:",raw) or raw.startswith("#"):
                return match.group()
            locator, anchor=(raw.split("#",1)+[""])[:2]
            resolved=(source.parent/unquote(locator)).resolve()
            if not resolved.exists():
                return match.group()
            if resolved in DESTINATIONS:
                from os.path import relpath
                replacement=Path(relpath(DESTINATIONS[resolved],target.parent)).as_posix()
            else:
                replacement="/"+resolved.as_posix()
            return f"[{label}](<{replacement}{'#'+anchor if anchor else ''}>)"
        target.write_text(re.sub(r"\[([^\]]+)\]\(([^)]+)\)",link,source.read_text(encoding="utf-8")),
                          encoding="utf-8")


def save(fig, directory, name):
    dest=FIG/directory
    dest.mkdir(parents=True,exist_ok=True)
    fig.savefig(dest/f"{name}.pdf",bbox_inches="tight",pad_inches=.09)
    fig.savefig(dest/f"{name}.png",bbox_inches="tight",pad_inches=.09,dpi=300)
    plt.close(fig)


def framework():
    fig,ax=plt.subplots(figsize=(9.4,3.0))
    ax.set(xlim=(0,10.2),ylim=(0,3.25))
    ax.axis("off")
    def block(x,y,w,h,title,body):
        ax.add_patch(FancyBboxPatch((x,y),w,h,boxstyle="round,pad=.03,rounding_size=.08",
                                   linewidth=1,edgecolor="#22374a",facecolor="#f3f6f9"))
        ax.text(x+w/2,y+h*.69,title,ha="center",va="center",weight="bold",size=11)
        ax.text(x+w/2,y+h*.37,body,ha="center",va="center",size=9.5,linespacing=1.28)
    def arrow(start,end,**kwargs):
        ax.annotate("",xy=end,xytext=start,arrowprops=dict(arrowstyle="-|>",lw=1.1,color="#22374a",**kwargs))
    for x,title,body in (
        (.12,"Original instance","Orders, depot, distances\nTime windows and fleet"),
        (2.69,"Economic construction","Rank insertion gaps\nPrice shortlisted routes"),
        (5.26,"Economic search","Strict local moves\nRestart with 18 customers"),
        (7.83,"Audited incumbent","Best in-budget fleet\nNet benefit and feasibility")):
        block(x,1.82,2.23,1.13,title,body)
    for x in (2.36,4.93,7.5):
        arrow((x,2.38),(x+.31,2.38))
    block(2.69,.11,4.8,.94,"Strict cold-chain evaluator",
          "Capacity, time windows, freshness, return and coverage\nQuality-adjusted revenue less travel and cooling costs")
    for x in (3.805,6.375):
        arrow((x,1.08),(x,1.79))
    save(fig,"01_方法框架","DynMaskCO-CC经济搜索框架")


def ablation():
    report=(V2/"audit_20261210/论文消融结果表.md").read_text(encoding="utf-8")
    rows=[s.split("|")[1:-1] for s in report.splitlines() if s.startswith("| XLTW ") or s.startswith("| 独立 XLTW ")][:8]
    if len(rows)!=8:
        raise ValueError("Eight ablation comparisons expected")
    def number(s):
        return float(s.strip().replace(",","").replace("−","-"))
    labels=("Economic search, 500", "Spatial restart, 500", "Spatial restart, 1000",
            "Real vs no heatmap, 100", "Real vs shuffled, 100",
            "Real vs no heatmap, 500", "Real vs shuffled, 500", "Real vs no heatmap, 1000")
    fig,axes=plt.subplots(1,2,figsize=(10.1,3.15),gridspec_kw=dict(width_ratios=[1,1.15]))
    for ax,items,title in zip(axes,(range(3),range(3,8)),("Economic-search components","Heatmap contribution")):
        for y,i in enumerate(items):
            endpoint=number(rows[i][3])
            interval=rows[i][4].strip()
            if interval.startswith("["):
                lo,hi=(number(x) for x in interval[1:-1].split(", "))
                ax.errorbar(endpoint,y,xerr=[[endpoint-lo],[hi-endpoint]],fmt="o",ms=4.2,
                            capsize=3,color="#245875",elinewidth=1.05)
            else:
                ax.plot(endpoint,y,marker="D",ms=4.5,mfc="white",mec="#245875")
        ax.axvline(0,ls="--",color=".45",lw=.8)
        ax.set_yticks(range(len(items)),[labels[i] for i in items])
        ax.set_ylim(len(items)-.55,-.58)
        ax.set_xlabel("Paired net-benefit difference at 60 s (U)")
        ax.set_title(title,loc="left",fontsize=11,fontweight="bold",pad=8)
        for name in ("top","right","left"):
            ax.spines[name].set_visible(False)
        ax.tick_params(axis="y",length=0)
        ax.grid(axis="x",alpha=.18)
    fig.tight_layout(w_pad=2.2)
    save(fig,"04_消融","经济搜索组件与热图消融")


def all_panels():
    source=(V2/"audit_20261210/论文主结果表.md").read_text(encoding="utf-8")
    rows=[s.split("|")[1:-1] for s in source.splitlines()
          if s.startswith(("| XLTW","| Solomon","| Routific","| 雅典"))]
    panels=[
        ("XLTW",range(4),("100","500","1,000","500 independent")),
        ("Cold-chain Solomon",range(4,10),("C1","C2","R1","R2","RC1","RC2")),
        ("Routific",range(10,16),("100 geometric","500 geometric","1,000 geometric",
                                 "100 road","500 road","1,000 road")),
        ("Athens",range(16,17),("Original four vehicles",)),
    ]
    fig,axes=plt.subplots(2,2,figsize=(9,5),height_ratios=[1,1])
    for ax,(title,indices,labels) in zip(axes.flat,panels):
        values=[float(rows[i][6].strip().replace(",","")) for i in indices]
        positions=np.arange(len(values))
        ax.barh(positions,values,color=["#2b5d74" if x>=0 else "#ac602f" for x in values],height=.55)
        ax.axvline(0,color=".3",lw=.75)
        ax.set_title(title,loc="left",fontweight="bold",fontsize=11)
        ax.set_yticks(positions,labels)
        ax.invert_yaxis()
        if len(values)==1:
            ax.set_ylim(1.4,-1.4)
        ax.margins(x=.19)
        ax.grid(axis="x",alpha=.18)
        for edge in ("top","right","left"):
            ax.spines[edge].set_visible(False)
        ax.tick_params(axis="y",length=0)
    fig.supxlabel("V2 minus the selected external comparator at 60 s (U)",fontsize=10)
    fig.tight_layout(w_pad=2.5,h_pad=1.35)
    save(fig,"02_主结果","全数据来源的60秒净效益差")


def main():
    plt.rcParams.update({"font.family":"serif","font.serif":["Times New Roman","DejaVu Serif"],
                         "font.size":10,"pdf.fonttype":42,"axes.unicode_minus":False})
    sources()
    copy_materials()
    framework()
    ablation()
    all_panels()


if __name__=="__main__":
    main()
