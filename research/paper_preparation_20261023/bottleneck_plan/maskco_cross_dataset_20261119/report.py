"""Render study tables and a cross-dataset ranking figure from audited results."""
import datetime as dt
import json
from pathlib import Path
import matplotlib
matplotlib.use("Agg")
import matplotlib.pyplot as plt
import numpy as np

from analysis import HERE,RANKED,SOURCES,SEEDS

def render():
    result=json.loads((HERE/"analysis.json").read_text(encoding="utf8"))
    data=result["datasets"]
    matrix=np.array([[data[d]["ranks"][m] for d in SOURCES] for m in RANKED])
    fig,ax=plt.subplots(figsize=(6.7,4.7),layout="constrained")
    ax.imshow(matrix,aspect="auto",vmin=1,vmax=len(RANKED),cmap="Blues_r")
    ax.set_xticks(range(3),["VRPTWQ-C2","XTW-p100","GH-p100"]);ax.xaxis.tick_top()
    ax.set_yticks(range(len(RANKED)),["MASKCO-SLOT",*RANKED[1:]])
    for i,row in enumerate(matrix):
        for j,v in enumerate(row):ax.text(j,i,str(v),ha="center",va="center",fontsize=13,color="white" if v<=3 else "#172735",fontweight="bold" if i==0 else "normal")
    ax.set_xlabel("Rank by geometry-weighted net benefit (1 = highest)")
    ax.tick_params(length=0,pad=8)
    for border in ax.spines.values():border.set_visible(False)
    fig.savefig(HERE/"rank_by_dataset.png",dpi=170,bbox_inches="tight")
    plt.close(fig)
    def row(cells):return "| "+" | ".join(map(str,cells))+" |"
    def fmt(x):return f"{x:+,.2f}"
    lines=["# MASKCO 掩码重构的跨数据集比较与消融",""]
    place="、".join(f"{d} 第 {s['ranks']['SLOT']}" for d,s in data.items())
    lines += [f"同一锁定版本在八种方法中的名次为 **{place}**。三组共 {result['complete']} 个端点，逐路线重放通过。",
              "",row(["目标","判定"]),row(["---","---"]),row(["三个数据来源各自超过全部五个神经参比","通过" if result["all_neural"] else "未通过"]),
              row(["三个数据来源的八方法排名均进入前三","通过" if result["all_top3"] else "未通过"]),"",
              "![同时间冷链净效益的分数据集排名](rank_by_dataset.png)","","## 各方法净效益","",
              row(["方法"]+[f"{d} · U（名次）" for d in SOURCES]),row(["---"]+["---:"]*3)]
    for m in RANKED:
        lines.append(row(["MASKCO-SLOT" if m=="SLOT" else m]+[f"{data[d]['means'][m]:,.2f}（{data[d]['ranks'][m]}）" for d in SOURCES]))
    lines+=["","各数据来源单独汇总。VRPTWQ-C2 4 个时窗变体共享 1 个空间几何，XTW 为 10 个几何，Gehring–Homberger 的 12 个变体有 5 个几何。后两者均取原仓库和前 100 名客户，实施相同的 20 吨、1,440 分钟冷链映射。","",
            row(["数据来源","最强神经参比","SLOT 增益 U","改善几何","几何重采样 95% 描述区间 U","三个种子的 SLOT 名次","逐几何入前三"]),row(["---","---","---:","---:","---","---","---:"])]
    for d,s in data.items():
        rival=s["strongest_neural"];v=s["paired"][rival];ci=v["ci95"]
        bounds=f"[{fmt(ci[0])}, {fmt(ci[1])}]" if ci is not None else "单一几何"
        lines.append(row([d,rival,fmt(v["mean"]),f"{v['wins']}/{v['geometries']}",bounds," / ".join(str(x) for x in s["slot_seed_ranks"].values()),f"{sum(k<=3 for k in s['slot_geometry_ranks'].values())}/{len(s['slot_geometry_ranks'])}"]))
    lines+=["","## 消融","",
            "每个配对共享初始解、实例、种子和物理核心。MASKCO 每次遮去 10 个客户，用同一权重的一次前向给候选插位排序。SLOT 用最短可行绕行位置补足神经前 8 名，经济评价器在入围位置上重算净效益。四臂中学习版共享同一输入实现。","",
            row(["配对差 U",*SOURCES]),row(["---","---:","---:","---:"])]
    for key,label in [("SLOT-MASK","神经热图上加入最短可行插位"),("SLOT-DIST_SLOT","同插位规则下加入神经热图"),("DIST_SLOT-DIST","纯距离上加入最短可行插位"),("MASK-DIST","原短名单下加入神经热图"),("interaction","热图与插位的交互增益")]:
        lines.append(row([label]+[fmt(data[d]["ablations"][key]["mean"]) for d in SOURCES]))
    lines+=["","最短可行插位在 XTW 与 Gehring–Homberger 上提高了神经重构净效益；三个来源的同规则热图增量均为负。上一轮单 GPU 对普通 DIST 的正收益属于另一套硬件、几何与种子条件。本轮的 CPU 复核支持八法面板内的跨来源竞争力，学习热图独立提高净效益的主张仍缺依据。","",
            row(["计算排名的范围",*SOURCES]),row(["---","---:","---:","---:"]),
            row(["八种预登记方法"]+[data[d]["ranks"]["SLOT"] for d in SOURCES]),
            row(["加入既有普通距离基线 DIST（九项）"]+[data[d]["sensitivity"]["with_plain_distance"] for d in SOURCES]),
            row(["全部方法与消融（十一项）"]+[data[d]["sensitivity"]["all_eleven"] for d in SOURCES]),
            row(["SLOT 相对普通 DIST 的净效益差 U"]+[fmt(data[d]["paired"]["DIST"]["mean"]) for d in SOURCES])]
    lines+=["","## 方法身份与计算条件","",
            "SLOT 与 MASK 使用固定的 f0_r0（种子 2000，1,440 次更新）。AttentionModel、POMO、DeepACO 和 CaR 使用项目既有冷链适配和各自的 epoch50 权重（11,400 次更新）。NDS-Econ 使用作者 VRPTW100 epoch2000 检查点，保留学习破坏策略和每个掩码 15 人的设置，冷链重建改用全插位经济贪心和退火接受，单核每轮取 5 个掩码。它评价的是预训练策略在冷链适配后的表现。ALNS 使用开源库配合项目全净效益算子，VNS 使用项目既有实现。训练任务和训练量因方法而异。",
            "","推理全部使用单个 CPU 核，不使用 GPU；每格从同一严格可行初解独立搜索 60 秒。该计时涵盖案例准备、特征计算、初解、搜索、预算内接受审计。模型加载和训练例暖机单列。每个结果以保存的线路在本地再次独立复算。","",
            row(["来源","比较臂数（含消融）","完整格数","搜索与终审 CPU 秒","路线缓存请求数","共同初解终值数"]),row(["---","---:","---:","---:","---:","---:"])]
    for d,s in data.items():
        records=list(s["accounting"].values())
        total=lambda key:sum(x[key] for x in records)
        lines.append(row([d,len(records),total("units"),f"{total('cpu_s'):,.1f}",f"{total('requests'):,}",total("initial_fallback")]))
    span=(dt.datetime.fromisoformat(result["ended"])-dt.datetime.fromisoformat(result["started"])).total_seconds()
    lines += ["",f"三批合计 {result['complete']*60:,} 单核搜索配额秒；正式矩阵从启动到关账的墙钟为 {span/60:.1f} 分钟。每项方法的初始化回退数、请求、计时及逐种子差值见[分析账本](analysis.json)。XTW 的 30 次搜索中，AttentionModel、POMO、CaR 和 DeepACO 分别有 30、27、26、15 次沿用共同初解，MASKCO-SLOT 和 NDS-Econ 均为 0 次。","",
              "### 证据范围","",
              "排名限定于表中的八种冷链适配及固定计算条件。复核数据包括研究基准的公开投影，VRPTWQ-C2 仅含一个空间几何。消融用于测量热图和插位各自的增量，方法总排名单独判定。","",
              "[冻结方案、作者源码与原始数据入口](protocol.md) · [逐实例逐种子终值](endpoints.csv) · [带路线的完整交付](deliveries/crossmain01.tar.gz)"]
    (HERE/"RESULTS.md").write_text("\n".join(lines)+"\n",encoding="utf8")

if __name__=="__main__":
    render()
