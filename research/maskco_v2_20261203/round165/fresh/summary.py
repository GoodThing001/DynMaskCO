"""Summarize the locked XLTW methods after independent strict replay."""
import json
from pathlib import Path

import pandas as pd

HERE = Path(__file__).resolve().parent
EXTERNAL = ("ALNS+", "NDS-Econ", "PyVRP-HGS", "cached_ALNS")
SCALES = (100, 500, 1000)
DISPLAY = {"economic":"原经济候选", "reuse":"严格定价复用", "mixed18":"混合路线 18 客",
           "reuse_mixed18":"复用与混合路线 18 客", "reuse_spatial18":"复用与纯空间 18 客",
           "v1":"冻结 V1", "current_v2":"登记原生 V2", "cached_ALNS":"严格缓存 ALNS",
           "nearest_start":"最近邻开局", "heatmap_start":"局部热图开局"}


def label(name):
    return DISPLAY.get(name, name)


def effect(table, n, left, right, field="U60", kind="fixed", other=None):
    other = kind if other is None else other
    return table[(table.N == n) & (table.left == f"{left}/{kind}") & (table.right == f"{right}/{other}")
                 & (table.metric == field)].iloc[0]


def wtl(row):
    return f"{row.wins:g}/{row.ties:g}/{row.losses:g}"


def fixed_report(lines, protocols):
    out = HERE / "verify01"
    raw = pd.read_csv(out / "endpoints.csv")
    scores = pd.read_csv(out / "methods.csv").set_index(["N","arm","kind"])
    effects = pd.read_csv(out / "effects.csv")
    costs = pd.read_csv(out / "cost_effects.csv")
    audit = json.loads((out / "audit.json").read_text())
    best = {}
    detail = []
    lines.extend(["## 固定 60 秒", "",
                  "| 客户 | 冻结主配方 | 主配方 U | 对冻结 V1 ΔU | 对原生 V2 ΔU | 对原经济候选 ΔU | 最强外部对照 | 对其 ΔU | 胜/平/负 |",
                  "|---:|---|---:|---:|---:|---:|---|---:|---:|"])
    for n in SCALES:
        primary = protocols[str(n)]["primary"]
        external = max(EXTERNAL, key=lambda name:scores.loc[(n,name,"fixed"),"U60"])
        best[n] = external
        d = effect(effects, n, primary, external)
        lines.append(f"| {n} | {label(primary)} | {scores.loc[(n,primary,'fixed'),'U60']:,.2f} | "
                     f"{effect(effects,n,primary,'v1')['mean']:+,.2f} | {effect(effects,n,primary,'current_v2')['mean']:+,.2f} | "
                     f"{effect(effects,n,primary,'economic')['mean']:+,.2f} | {label(external)} | {d['mean']:+,.2f} | {wtl(d)} |")
        m = raw[raw.N == n].groupby(["source","mother","arm"]).mean(numeric_only=True)
        for (source, mother), group in m.groupby(level=["source","mother"]):
            u = group.droplevel(["source","mother"]).U60
            detail.append(dict(N=n, source=source, mother=mother, primary=primary, U60=u[primary],
                               external=external, external_U60=u[external], vs_external_U=u[primary]-u[external],
                               vs_v1_U=u[primary]-u["v1"], vs_current_v2_U=u[primary]-u["current_v2"],
                               vs_economic_U=u[primary]-u["economic"]))
    pd.DataFrame(detail).to_csv(out / "mother_summary.csv",index=False)
    lines.extend(["", "各规模的最强外部对照按该规模四个固定对照的面板平均净效益确定。", "",
                  "| 客户 | 主配方相对的方法 | 45 秒 ΔU | 60 秒 ΔU | 1xxx / 2xxx 层 60 秒 ΔU | 60 秒 95% 描述区间 U | 母例胜/平/负 |",
                  "|---:|---|---:|---:|---:|---:|---:|"])
    for n in SCALES:
        primary = protocols[str(n)]["primary"]
        for ref in ("economic", *EXTERNAL):
            d = effect(effects, n, primary, ref)
            earlier = effect(effects, n, primary, ref, "U45")["mean"]
            lines.append(f"| {n} | {label(ref)} | {earlier:+,.2f} | {d['mean']:+,.2f} | "
                         f"{d['XLTW1xxx']:+,.2f} / {d['XLTW2xxx']:+,.2f} | [{d.lo:+,.2f}, {d.hi:+,.2f}] | {wtl(d)} |")
    passed, passed_external = [], []
    for n in SCALES:
        primary = protocols[str(n)]["primary"]
        d = effect(effects,n,primary,"economic")
        if min(d.lo,d["XLTW1xxx"],d["XLTW2xxx"]) > 0:
            passed.append(str(n))
        ex = effect(effects,n,primary,best[n])
        if min(ex.lo,ex["XLTW1xxx"],ex["XLTW2xxx"]) > 0:
            passed_external.append(str(n))
    statement = ("、".join(passed) + " 客" if passed else "无") + "。"
    external_statement = ("、".join(passed_external) + " 客" if passed_external else "无") + "。"
    lines.extend(["", "预登记的重复改善条件要求两个来源层的平均差额均为正，且总体区间下界大于零。"
                  "相对原经济候选满足条件的规模为" + statement + "相对该规模最强外部对照满足条件的规模为" + external_statement, "",
                  "## 初解与后续搜索", "",
                  "仅更换第一次构造。各规模使用其冻结主配方的后续搜索，百客还保留共同的第二开局。差为该开局减主配方的严格经济开局。", "",
                  "| 客户 | 开局 | 初解差 U | 45 秒差 U | 60 秒差 U | 1xxx / 2xxx 层 60 秒差 U | 胜/平/负 | 首解用时 s | 热图用时 s |",
                  "|---:|---|---:|---:|---:|---:|---:|---:|---:|"])
    for n in SCALES:
        primary = protocols[str(n)]["primary"]
        for arm in ("nearest_start","heatmap_start"):
            d = effect(effects,n,arm,primary)
            score = scores.loc[(n,arm,"fixed")]
            lines.append(f"| {n} | {label(arm)} | {effect(effects,n,arm,primary,'start_U')['mean']:+,.2f} | "
                         f"{effect(effects,n,arm,primary,'U45')['mean']:+,.2f} | {d['mean']:+,.2f} | "
                         f"{d['XLTW1xxx']:+,.2f} / {d['XLTW2xxx']:+,.2f} | {wtl(d)} | {score.start_s:.2f} | {score.heat_s:.2f} |")
    priced = []
    for n in SCALES:
        amounts = raw[(raw.N == n) & (raw.arm == "heatmap_start")].prices
        low, high = int(amounts.min()), int(amounts.max())
        priced.append(f"{low:,}" if low == high else f"{low:,}–{high:,}")
    lines.extend(["", "严格经济构造与局部热图构造逐例计价额度相同，100、500、1000 客每次分别计价 " +
                  "、".join(priced) + " 个候选。", "",
                  "| 客户 | 主配方相对的经济搜索 | 60 秒 ΔU | 1xxx / 2xxx 层 ΔU | 95% 描述区间 U | 胜/平/负 |",
                  "|---:|---|---:|---:|---:|---:|"])
    for n in (500,1000):
        primary = protocols[str(n)]["primary"]
        for ref in ("reuse","mixed18","reuse_mixed18","reuse_spatial18"):
            if ref == primary:
                continue
            d = effect(effects,n,primary,ref)
            lines.append(f"| {n} | {label(ref)} | {d['mean']:+,.2f} | {d['XLTW1xxx']:+,.2f} / {d['XLTW2xxx']:+,.2f} | "
                         f"[{d.lo:+,.2f}, {d.hi:+,.2f}] | {wtl(d)} |")
    lines.extend(["", "## 净效益构成", "", "以同规模最强外部对照为参照，正值表示节省成本或减少品质折损。", "",
                  "| 客户 | 对照 | 品质折损差 U | 距离成本差 U | 制冷成本差 U | 净效益差 U | 平均增用车辆 |",
                  "|---:|---|---:|---:|---:|---:|---:|"])
    for n in SCALES:
        p, ref = protocols[str(n)]["primary"], best[n]
        c = costs[(costs.N == n) & (costs.left == f"{p}/fixed") & (costs.right == f"{ref}/fixed")].iloc[0]
        lines.append(f"| {n} | {label(ref)} | {c.quality_saved_U:+,.2f} | {c.distance_saved_U:+,.2f} | "
                     f"{c.cold_saved_U:+,.2f} | {c.mean_gain_U:+,.2f} | {c.vehicles_added:+.2f} |")
    return audit


def adaptive_report(lines, protocols):
    folder = HERE / "adaptive01"
    raw = pd.read_csv(folder / "endpoints.csv")
    effects = pd.read_csv(folder / "effects.csv")
    audit = json.loads((folder / "audit.json").read_text())
    lines.extend(["", "## 自适应停止与固定 180 秒", "",
                  "每个新母例使用种子 73981。每 15 秒检查一次，连续三个窗口的各自增益至多为 0.1 U/客，最早 60 秒停止，硬上限 180 秒。"
                  "同一实例和种子的自适应、固定长时各自从头运行。节时取两次在线搜索实际返回时长差，离线复算另计，效益差取各自终值。", "",
                  "| 客户 | 方法 | 平台停止数 | 自适应停止中位 s（范围） | 自适应终值 U | 固定 180 秒终值 U | 自适应−长时 ΔU | 平均节时 s |",
                  "|---:|---|---:|---:|---:|---:|---:|---:|"])
    for n in (500,1000):
        for arm in dict.fromkeys(("cached_ALNS","reuse",protocols[str(n)]["anytime"])):
            a = raw[(raw.N == n) & (raw.arm == arm) & (raw.kind == "adaptive")]
            b = raw[(raw.N == n) & (raw.arm == arm) & (raw.kind == "long")]
            d = effect(effects,n,arm,arm,"end_U","adaptive","long")
            wall = effect(effects,n,arm,arm,"wall_s","long","adaptive")
            lines.append(f"| {n} | {label(arm)} | {(a.reason == 'plateau').sum()}/{len(a)} | {a.stop_s.median():g} "
                         f"（{a.stop_s.min():g}–{a.stop_s.max():g}） | {a.end_U.mean():,.2f} | {b.end_U.mean():,.2f} | "
                         f"{d['mean']:+,.2f} | {wall['mean']:+.2f} |")
    lines.extend(["", "| 客户 | 两臂停止策略 | 主配方对严格缓存 ALNS 的 60 秒差 U | 最终差 U | 1xxx / 2xxx 层最终差 U | 95% 描述区间 U | 胜/平/负 |",
                  "|---:|---|---:|---:|---:|---:|---:|"])
    for n in (500,1000):
        primary = protocols[str(n)]["anytime"]
        for kind, name in (("adaptive","共同自适应"),("long","共同固定 180 秒")):
            d = effect(effects,n,primary,"cached_ALNS","end_U",kind)
            sixty = effect(effects,n,primary,"cached_ALNS","U60",kind)
            lines.append(f"| {n} | {name} | {sixty['mean']:+,.2f} | {d['mean']:+,.2f} | "
                         f"{d['XLTW1xxx']:+,.2f} / {d['XLTW2xxx']:+,.2f} | [{d.lo:+,.2f}, {d.hi:+,.2f}] | {wtl(d)} |")
    return audit


def main():
    protocols = json.loads((HERE / "methods.json").read_text())
    admission = json.loads((HERE / "admission.json").read_text())
    largest = max(item["fraction"] for row in admission for item in row["coordinates"].values())
    fixed_lanes = len(json.loads((HERE / "resources_verify01.json").read_text())["cores"])
    lines = ["# 新 XLTW 母例的前瞻配对验证", "",
             f"八个此前未用于本项目选法的母例来自 XLTW-Test 的 1xxx 和 2xxx 两层，每层四例。"
             f"准入记录中的最大坐标重合比例为 {100*largest:.1f}%。按发布顺序取每个母例的 100、500、1000 客前缀。"
             "三档复用相同母例，各自按母例内平均种子、层内平均母例、两层等权报告。"
             f"固定 60 秒使用种子 73981、73982，批次分配 {fixed_lanes} 个物理核，每个实例与种子的各臂在同一核顺序求解。"
             "固定配方在这些母例开始比较前完成选择。", "",
             "百客主配方先从严格经济初解搜索 30 秒，再独立构造最近邻车队搜索至 60 秒，两个阶段都复用严格定价。"
             "500 和 1000 客仅作一次严格经济构造，粒度搜索停滞时选一个锚点和最近的 17 个客户重插。", ""]
    fixed = fixed_report(lines, protocols)
    adaptive = adaptive_report(lines, protocols) if (HERE / "adaptive01/audit.json").exists() else None
    lines.extend(["", "## 严格复算与适用范围", ""])
    for name, audit in (("固定 60 秒",fixed),("自适应和固定长时",adaptive)):
        if audit:
            c = audit["counts"]
            lines.append(f"{name}共 {audit['endpoints']} 个端点，独立复算 {c.get('accepted',0):,} 个接受的最优状态、"
                         f"{c.get('alns_walk',0):,} 个 ALNS 接受游走状态及 {c.get('route_occurrences',0):,} 条路线出现，"
                         f"最大目标差 {audit['max_error_U']:.3g} U。")
            lines.append("")
    lines.extend(["每档包含八个独立母例，两次种子和三个嵌套规模保留其配对身份。分层母例重采样区间描述这批实例的差异。"
                  "严格缓存 ALNS 为本项目针对相同冷链目标加强的实现。原数据提供基准几何及任务字段，净效益使用冻结冷链投影计算。", "",
                  "各档单车容量为 20 吨。可用车辆数上限等于该档客户数，业务净效益按交付品质价值、里程费和制冷费核算。", "",
                  "[实验协议](PROTOCOL.md) · [母例准入](admission.json) · [冻结配方](methods.json) · "
                  "[逐母例结果](verify01/mother_summary.csv) · [固定预算配对](verify01/effects.csv) · "
                  "[固定预算耗损分解](verify01/cost_effects.csv) · [固定预算独立复算](verify01/audit.json)"])
    if adaptive:
        lines[-1] += " · [自适应与长时配对](adaptive01/effects.csv) · [自适应独立复算](adaptive01/audit.json)"
    (HERE / "RESULTS.md").write_text("\n".join(lines) + "\n", encoding="utf-8")


if __name__ == "__main__":
    main()
