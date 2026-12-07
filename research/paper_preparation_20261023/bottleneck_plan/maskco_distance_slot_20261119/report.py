"""Render the paired economics, fixed-mask diagnostic and search accounting."""

import json
from pathlib import Path

import matplotlib
matplotlib.use("Agg")
import matplotlib.pyplot as plt

ROOT = Path(__file__).resolve().parent


def number(case):
    return case.split("_")[1]


def chart(stages):
    fig, axes = plt.subplots(len(stages), 1, squeeze=False, figsize=(9,2.65*len(stages)))
    for ax,(key,stage) in zip(axes[:,0],stages.items()):
        d=stage["comparisons"]["DIST"]
        cases=sorted(d["by_geo"],key=lambda k:int(number(k)[1:]))
        values=[d["by_geo"][c] for c in cases]
        ax.bar([number(c) for c in cases],values,color=["#176665" if x>=0 else "#ae563f" for x in values])
        ax.axhline(0,color="#242f37",lw=.8)
        ax.axhline(d["mean_delta_U"],color="#343a40",ls="--",lw=1,label=f"Mean {d['mean_delta_U']:+.2f} U")
        ax.legend(frameon=False,loc="best",fontsize=9)
        ax.set_ylabel("Profit gain (U)")
        ax.set_title(f"{'Development' if key.startswith('dev_') else 'Held-out check'}    {stage['candidate']} vs DIST",loc="left")
        ax.spines[["top","right"]].set_visible(False)
    fig.tight_layout()
    fig.savefig(ROOT/"paired_geometry.png",dpi=160,bbox_inches="tight",facecolor="white")
    plt.close(fig)


def generate():
    analysis=json.loads((ROOT/"analysis.json").read_text(encoding="utf-8"))
    stages=analysis["stages"]
    chart(stages)
    lines=["# MASKCO 冷链掩码重构的同时间比较",""]
    if analysis["winner"]:
        s=list(stages.values())[-1]
        d=s["comparisons"]["DIST"]
        m=s["comparisons"]["DIST_MATCHED"]
        lines+=[f"锁定的 **{analysis['winner']}** 在 {d['total_geometries']} 个复核几何上的平均净效益为 **{d['mean_U']:,.2f} U**。相对同期普通距离基线提高 **{d['mean_delta_U']:+.2f} U（{d['delta_percent']:+.3f}%）**，其中 {d['positive_geometries']}/{d['total_geometries']} 个几何改善。相对同算子的纯距离版本，MASKCO 热图的平均增量为 **{m['mean_delta_U']:+.2f} U**。",""]
    else:
        lines+=["本轮未获得同时通过开发与异几何复核的 MASKCO 版本。",""]
    lines+=["| 阶段 | 对比 | 候选净效益 U | 参照净效益 U | 配对差 U | 改善几何 | 逐种子差 U |",
            "|---|---|---:|---:|---:|---:|---|"]
    for stage,s in stages.items():
        label="开发" if stage.startswith("dev_") else "锁版复核"
        for ref,d in s["comparisons"].items():
            seed_delta=" / ".join(f"{k} 为 {v:+.2f}" for k,v in d["by_seed"].items())
            lines+=[f"| {label} | {s['candidate']} − {ref} | {d['mean_U']:,.2f} | {d['baseline_mean_U']:,.2f} | **{d['mean_delta_U']:+.2f}** | {d['positive_geometries']}/{d['total_geometries']} | {seed_delta} |"]
    lines+=["","每项比较共享几何、种子和初始解，每臂独立搜索 60 秒。先在几何内平均两个种子，再对几何等权。晋级与确认均要求完整交付、平均净效益大于 0、相对 DIST 的平均增量大于 0。","",
            "![不同几何上候选相对 DIST 的净效益差，虚线为几何等权均值](paired_geometry.png)","",
            "| 候选相对 DIST | 品质损失减少 U | 行驶费用减少 U | 制冷费用减少 U | 几何重采样 95% 区间 U | 最差几何 U | 最差几何 × 种子 U |",
            "|---|---:|---:|---:|---|---|---|"]
    for stage,s in stages.items():
        d=s["comparisons"]["DIST"]
        terms=d["profit_contributions_U"]
        worst=min(d["by_geo"],key=d["by_geo"].get)
        c,seed,v=d["worst_block"]
        lo,hi=d["bootstrap95_U"]
        lines += [f"| {stage} | {terms['quality_loss_value_U']:+.2f} | {terms['distance_km']:+.2f} | {terms['refrigeration_cost_U']:+.2f} | [{lo:+.2f}, {hi:+.2f}] | {number(worst)} {d['by_geo'][worst]:+.2f} | {number(c)} × {seed} {v:+.2f} |"]
    lines+=["","三项费用贡献相加为净效益差；每公里行驶费用为 1 U。区间按几何整簇重采样，两个种子始终成对，仅作面板波动描述。","",
            "## MASKCO 的作用与固定掩码诊断","",
            "每轮将当前解的 10 个客户遮去，冻结的 MASKCO 对剩余路线做一次前向预测。修复器用预测的边分数给插位排序，并对入围位置算严格冷链净效益。DIST 用距离给插位排序；DIST_MATCHED 同时复用锁定候选的改动。",""]
    for stage,s in stages.items():
        if "distance_rule_effect" not in s:continue
        slot=s["distance_rule_effect"]
        neural=s["comparisons"]["DIST_MATCHED"]
        lo,hi=neural["bootstrap95_U"]
        lines += [f"复核时，纯距离搜索采用锁定的插位规则，平均改变 {slot['mean_delta_U']:+.2f} U；在同一规则下加入 MASKCO 热图，平均再改变 {neural['mean_delta_U']:+.2f} U。后者逐种子为 "+'、'.join(f"{v:+.2f} U" for v in neural["by_seed"].values())+f"，几何整簇 95% 描述区间为 [{lo:+.2f}, {hi:+.2f}] U。",""]
    f=analysis["mechanism"]
    counts=f["counts"];effects=f["differences"]
    lines += [f"在 {f['blocks']} 个相同起点、相同掩码、相同神经热图的单次重构配对上，SLOT 在 {counts['SLOT']['slot_decisions']:,} 次短名单选择中替换了 {counts['SLOT']['slot_changed']:,} 次末位。终值 {f['improved']} 胜、{f['tied']} 平、{f['worse']} 负，均值 {f['mean_gain_U']:+.2f} U。每个重构平均少行驶 {-effects['distance_km']:.2f} km，品质损失增加 {effects['quality_loss_value_U']:.2f} U，制冷费用减少 {-effects['refrigeration_cost_U']:.2f} U。严格插位检查由 {counts['BASE']['exact_positions']:,} 次升至 {counts['SLOT']['exact_positions']:,} 次。",
              "","## 执行与证据","",
              "| 阶段 | 有效终值 | 搜索 CPU 秒 | 单元实测墙钟秒 | 路线缓存请求 | 未命中 |","|---|---:|---:|---:|---:|---:|"]
    for stage,s in stages.items():
        amounts=list(s["accounting"].values())
        def total(key):
            return sum(a[key] for a in amounts)
        lines += [f"| {stage} | {total('cells')} | {total('cpu_s'):,.1f} | {total('timed_s'):,.1f} | {total('route_cache_requests'):,} | {total('misses'):,} |"]
    a=analysis["accounting"]
    lines+=["",f"{analysis['cells']} 个限时终值全部由独立评价器复算，复算终点路线 {a['closing_audit_routes']:,} 条。每个终点覆盖 100 名客户。单元搜索合计 {60*analysis['cells']:,} 个配额秒，工作进程累计 CPU {analysis['worker_cpu_s']:,.1f} 秒，自预算起点至工作进程关账 {analysis['campaign_wall_s']:,.1f} 秒，预算上限 18,000 秒。路线缓存请求含命中与重算。使用既有 f0_r0 权重，本轮训练 0 次。",
              "",f"停止决定为 `{analysis['decision']}`。各阶段独立审计分数、请求、逐几何差及模型锁见[分析账本](analysis.json)、[配对明细](paired.csv)和[远端原始交付](recovered/delivery.tar.gz)。样本、候选顺序及预算见[冻结方案](执行方案.md)。",
              "","### 证据范围","",
              "复核几何与本轮开发几何相互独立，各来源保留相同的 100 客户投影。部分几何用于过往研究。每个几何使用两个固定搜索种子，模型使用一个固定检查点。历史 ALNS、R、P 的结果按原面板[独立归档](../archive_20261119_maskco_and_strong/归档说明.md)；本轮结论针对同期 DIST。"]
    (ROOT/"RESULTS.md").write_text("\n".join(lines)+"\n",encoding="utf-8")


if __name__=="__main__":
    generate()
