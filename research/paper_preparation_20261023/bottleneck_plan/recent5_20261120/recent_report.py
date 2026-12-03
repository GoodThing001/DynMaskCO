"""Summarize the complete, independently audited recent-method comparison."""
import csv
import json
import math
from collections import defaultdict
from datetime import datetime
from pathlib import Path
from statistics import fmean

import numpy as np


HERE = Path(__file__).resolve().parent
HISTORY = HERE.parent / "maskco_perishable_external_20261119"
OUR = "ORDER_SPLIT"
RECENT = (OUR, "RouteFinder", "CaDA", "MVMoE", "RRNCO", "PyVRP")
OLD = ("ORDER_SPLIT_D", "HYBRID", "HYBRID_D", "DIST_SLOT", "DIST",
       "ALNS", "VNS", "NDS-Econ", "CaR", "DeepACO", "POMO", "AttentionModel")
SEEDS = (33001, 33002, 33003)
SOURCES = ("PDPCDPG-D100", "XTW-p100", "GH-p100")
LOW = "XTW 低重叠"
EPS = 1e-6
DRAWS = 20000


def read(path):
    return json.loads(path.read_text(encoding="utf-8"))


def require(condition, reason):
    if not condition:
        raise ValueError(reason)


def write_csv(path, rows):
    with path.open("w", newline="", encoding="utf-8-sig") as stream:
        writer = csv.DictWriter(stream, fieldnames=list(rows[0]))
        writer.writeheader()
        writer.writerows(rows)


def check_status(status, blocks, phase):
    require(status.get("end") and not status["failed"] and not status["active"]
            and status["total"] == status["complete"] == blocks,
            f"{phase} controller did not complete {blocks} blocks")


def check_endpoint(row, case, seed, method):
    context = f"{case}/{seed}/{method}"
    require((row["case"], row["seed"], row["method"], row["role"]) ==
            (case, seed, method, "external_test"), f"Endpoint identity mismatch: {context}")
    require(row["status"] == "AUDITED" and row["endpoint"]["independently_audited"],
            f"Endpoint audit missing: {context}")
    require(0 <= row["selected_s"] <= 60 and math.isfinite(row["initial_U"])
            and math.isclose(row["U"], row["endpoint"]["net_benefit_U"], abs_tol=EPS, rel_tol=0)
            and row["U"] >= row["initial_U"] - EPS and len(row["cpu"]) == 1,
            f"Endpoint value, cutoff or core mismatch: {context}")


def load_panels(root=HERE, history=HISTORY):
    stage = root / "results" / "benchmark01"
    plan, meta = read(root / "matrix.json"), read(root / "metadata.json")
    status, audit = read(stage / "status.json"), read(stage / "independent_audit.json")
    check_status(status, 90, "benchmark01")
    require(status["cells"] == status["total_cells"] == 540
            and audit["status"] == "PASS" and audit["endpoints"] == 540,
            "540 completed and independently audited endpoints required")
    cases = meta["cases"]
    primary, low = set(meta["primary"]), set(meta["low_overlap"])
    primary_folder = history / "reserved_validation"
    low_folder = history / "xtw_low_overlap"
    selection = read(low_folder / "selection.json")
    require(set(read(primary_folder / "heldout_sources.json")["cases"]) == primary
            and low == set(selection["retained"] + selection["added"])
            and (len(cases), len(primary), len(low), len(primary & low)) == (30, 27, 10, 7),
            "Panel case selection differs from the registered comparison")
    require(set(cases) == primary | low and len(plan["blocks"]) == 90 and plan["seconds"] == 60,
            "Unexpected benchmark matrix")
    old_rows, fresh = {}, {}
    for folder, name, n in ((primary_folder, "reserve02", 81), (low_folder, "xtwsupp01", 9)):
        cfg = read(folder / f"{name}.json")
        directory = folder / "results" / name
        check_status(read(directory / "status.json"), n, name)
        previous_audit = read(directory / "independent_audit.json")
        require(cfg["seconds"] == 60 and len(cfg["blocks"]) == n and previous_audit["status"] == "PASS"
                and previous_audit["endpoints"] == n * 13, f"Incomplete historical audit in {name}")
        registry = read(folder / "heldout_sources.json")["cases"]
        for case, source in registry.items():
            require(source == cases[case], f"Case metadata mismatch: {case}")
        for index, block in enumerate(cfg["blocks"]):
            case, seed = block["case"], block["seed"]
            pair = (case, seed)
            rr = read(directory / "out" / f"{index}.json")
            require((rr["case"], rr["seed"]) == pair and pair not in old_rows and
                    set(rr["arms"]) == {OUR, *OLD} == set(block["arms"]), f"Historical key mismatch: {pair}")
            for method, row in rr["arms"].items():
                check_endpoint(row, case, seed, method)
            old_rows[pair] = rr["arms"]

    for index, block in enumerate(plan["blocks"]):
        case, seed = block["case"], block["seed"]
        pair = (case, seed)
        require(pair not in fresh and pair in old_rows and set(block["methods"]) == set(RECENT)
                and len(block["methods"]) == len(RECENT), f"Unexpected benchmark pairing: {pair}")
        current = {}
        for method in RECENT:
            row = read(stage / "out" / f"{index}_{method}.json")
            check_endpoint(row, case, seed, method)
            require(row["budget_s"] == 60, f"Unexpected search budget: {pair}/{method}")
            current[method] = row
        require(len({tuple(row["cpu"]) for row in current.values()}) == 1,
                f"Methods used different cores in the same block: {pair}")
        reference = current[OUR]
        for row in (*current.values(), *old_rows[pair].values()):
            require(row["initial_routes"] == reference["initial_routes"]
                    and abs(row["initial_U"] - reference["initial_U"]) <= EPS,
                    f"Initial fleet/value mismatch: {pair}/{row['method']}")
        fresh[pair] = current
    expected = {(case, seed) for case in cases for seed in SEEDS}
    require(set(fresh) == set(old_rows) == expected, "Incomplete case × seed crossing")
    return meta, fresh, old_rows, status, audit


def group_matrix(values, panel_cases, meta):
    """Rows are geometries, columns are seeds; each geometry averages its instances."""
    groups = defaultdict(list)
    for case in sorted(panel_cases):
        groups[meta[case]["geometry"]].append([values[case, seed] for seed in SEEDS])
    return np.asarray([np.mean(groups[g], axis=0) for g in sorted(groups)], dtype=float)


def ranks(scores):
    return {key: 1 + sum(v >= value - EPS for m, v in scores.items() if m != key)
            for key, value in scores.items()}


def interval(samples):
    return np.quantile(samples, [0.025, 0.975]).tolist()


def summary(meta, fresh, old_rows):
    panels = {source: sorted(c for c in meta["primary"] if meta["cases"][c]["dataset"] == source)
              for source in SOURCES}
    panels[LOW] = sorted(meta["low_overlap"])
    output, draws = {}, {}
    rng = np.random.default_rng(20261120)
    for panel, panel_cases in panels.items():
        n_geo = len({meta["cases"][c]["geometry"] for c in panel_cases})
        sample = rng.integers(n_geo, size=(DRAWS, n_geo))
        matrices = {}
        for method in RECENT + OLD:
            data = fresh if method in RECENT else old_rows
            matrices[method] = group_matrix({k: v[method]["U"] for k, v in data.items()},
                                            panel_cases, meta["cases"])
        scores = {m: float(a.mean()) for m, a in matrices.items()}
        bridge = group_matrix({k: fresh[k][OUR]["U"] - old_rows[k][OUR]["U"] for k in fresh},
                              panel_cases, meta["cases"])
        differences, draws[panel] = {}, {}
        for method in RECENT[1:]:
            delta = matrices[OUR] - matrices[method]
            geometry_means = delta.mean(axis=1)
            boot = geometry_means[sample].mean(axis=1)
            draws[panel][method] = boot
            differences[method] = dict(mean=float(geometry_means.mean()), ci95=interval(boot),
                wins=int((geometry_means > EPS).sum()), ties=int((abs(geometry_means) <= EPS).sum()),
                losses=int((geometry_means < -EPS).sum()), seeds=delta.mean(axis=0).tolist())
        output[panel] = dict(cases=len(panel_cases), geometries=n_geo, scores=scores,
            ranks_recent=ranks({m: scores[m] for m in RECENT}), ranks_expanded=ranks(scores),
            paired=differences, current_minus_previous_maskco=float(bridge.mean()),
            initial_at_U={m: sum(abs(fresh[c, s][m]["U"] - fresh[c, s][m]["initial_U"]) <= EPS
                                 for c in panel_cases for s in SEEDS) for m in RECENT})
    equal_source = {}
    for method in RECENT[1:]:
        equal_source[method] = dict(mean=fmean(output[p]["paired"][method]["mean"] for p in SOURCES),
            ci95=interval(np.mean([draws[p][method] for p in SOURCES], axis=0)))
    return output, equal_source


def row_fields(row):
    adapter = row.get("adapter", {})
    wall = row.get("wall_s", row.get("timing", {}).get("total_measured_s"))
    return dict(U=row["U"], initial_U=row["initial_U"], gain_over_initial_U=row["U"]-row["initial_U"],
        final_at_initial_U=int(abs(row["U"] - row["initial_U"]) <= EPS),
        final_is_initial_routes=int(row["routes"] == row["initial_routes"]),
        vehicles=len(row["routes"]), selected_s=row["selected_s"], core=row["cpu"][0],
        cpu_s=row["cpu_s"], measured_wall_s=wall, setup_s=row["setup_s"],
        task_route_requests=row.get("requests"), native_route_requests=row.get("native_route_requests"),
        decoded_fleets=adapter.get("decoded_fleets"), strict_feasible=adapter.get("strict_feasible"),
        audited_in_time=adapter.get("audited_in_time"), offspring=adapter.get("offspring"),
        split_offers=row.get("split_offers"), source=row.get("source"),
        accepted_records=row.get("accepted"), independent_audit=row["endpoint"]["independently_audited"])


def receipt_rows(meta, fresh, old_rows):
    rows = []
    for (case, seed), group in sorted(fresh.items()):
        for batch, arms in (("benchmark01", group), ("reserve02" if case in meta["primary"] else "xtwsupp01",
                                                     old_rows[case, seed])):
            for method, receipt in arms.items():
                rows.append(dict(batch=batch, case=case, seed=seed, method=method, **meta["cases"][case],
                    primary=int(case in meta["primary"]), low_overlap=int(case in meta["low_overlap"]),
                    used_in_18=int(batch == "benchmark01" or method != OUR), **row_fields(receipt)))
    return rows


def totals(rows):
    costs = {}
    for method in RECENT:
        selected = [r for r in rows if r["batch"] == "benchmark01" and r["method"] == method]
        record = {}
        for key in ("cpu_s", "measured_wall_s", "setup_s", "task_route_requests", "native_route_requests",
                    "decoded_fleets", "strict_feasible", "audited_in_time", "offspring", "split_offers",
                    "final_at_initial_U", "final_is_initial_routes"):
            record[key] = sum(r[key] for r in selected) if all(r[key] is not None for r in selected) else None
        costs[method] = dict(cells=len(selected), **record)
    return costs


def figure(path, panels):
    import matplotlib
    matplotlib.use("Agg")
    import matplotlib.pyplot as plt
    from matplotlib.font_manager import findfont, FontProperties
    # Figure labels use short source identifiers when CJK fonts are unavailable.
    try:
        font = findfont(FontProperties(family=["Microsoft YaHei", "Noto Sans CJK SC", "SimHei"]),
                        fallback_to_default=False)
        font = FontProperties(fname=font)
    except ValueError:
        font = None
    fig, axes = plt.subplots(1, 4, figsize=(11, 3.05), sharey=True)
    for index, (ax, (panel, table)) in enumerate(zip(axes, panels.items())):
        ax.axvline(0, color="#a2a5a8", linewidth=0.9)
        title = ("XTW low-overlap" if panel == LOW and font is None else panel)
        ax.set_title(title, fontproperties=font, fontsize=10)
        for y, method in enumerate(RECENT[1:]):
            effect = table["paired"][method]
            lower, upper = effect["ci95"]
            ax.hlines(y, lower, upper, color="#267a7c", linewidth=2)
            ax.plot(effect["mean"], y, "o", color="#123d50", markersize=4.5)
        ax.set_yticks(range(len(RECENT)-1), RECENT[1:])
        ax.tick_params(axis="x", labelsize=8)
        ax.spines[["right", "top"]].set_visible(False)
        if not index:
            ax.invert_yaxis()
    label = ("MASKCO relative to each method (U); geometry-cluster 95% interval" if font is None
             else "MASKCO 相对各方法的净效益差（U）及几何整簇 95% 描述区间")
    fig.supxlabel(label, fontproperties=font, fontsize=10, y=0.02)
    fig.tight_layout(rect=(0, 0.07, 1, 1))
    fig.savefig(path, dpi=180, bbox_inches="tight")
    plt.close(fig)


def fmt(value):
    return f"{value:+,.2f}"


def markdown(panels, equal_source, costs, status, audit):
    lines = ["# MASKCO 与五项近期方法的静态冷链比较", "",
        "锁定方法 ORDER_SPLIT 与五项新增方法在相同机器、案例和随机种子下重新求解。六法共用同一可行初解保底，每法限单物理核 60 秒。"
        "30 例、90 个配对块、540 个终点均通过独立复算。主面板含 27 例，低重叠 XTW 含 10 例，其中 7 例与主面板共用。",
        "", "| 面板 | 实例 / 几何 | MASKCO 同期名次 /6 | 最强同期对照 | 对它的净效益差 U | 扩展名次 /18 |",
        "|---|---:|---:|---|---:|---:|"]
    for panel, t in panels.items():
        best = max(RECENT[1:], key=t["scores"].get)
        lines.append(f"| {panel} | {t['cases']} / {t['geometries']} | {t['ranks_recent'][OUR]} | {best} | "
                     f"{fmt(t['paired'][best]['mean'])} | {t['ranks_expanded'][OUR]} |")
    best = min(RECENT[1:], key=lambda m: equal_source[m]["mean"])
    mean_gap = equal_source[best]["mean"]
    lo, hi = equal_source[best]["ci95"]
    wins = sum(panels[p]["paired"][best]["wins"] for p in SOURCES)
    count = sum(panels[p]["geometries"] for p in SOURCES)
    lines += ["", f"按三个主来源等权，最接近 MASKCO 的新增方法为 {best}。MASKCO 平均领先 {fmt(mean_gap)} U，"
              f"几何整簇 95% 描述区间 [{fmt(lo)}, {fmt(hi)}] U，{count} 个主面板几何中有 {wins} 个改善。"]
    lines += ["", "净效益越高越好。每个实例先取三个种子均值，同一几何内实例等权，再对来源内几何等权。"
        "差值方向为 MASKCO 减对照，1×10⁻⁶ U 内并列，名次取并列组末位。",
        "", "![同批比较的配对收益与几何区间](paired_recent.png)", "",
        "## 同期六法与分批十八法", "",
        "单元格为净效益 U（同期六法名次 / 扩展十八法名次）。扩展表的 12 个历史方法来自相同案例、相同种子的已审计批次；"
        "所有配对均逐条核对了初解路线和净效益。",
        "", "| 方法 | 批次 | " + " | ".join(panels) + " |", "|---|---|" + "---:|"*len(panels)]
    for m in RECENT + OLD:
        cells = []
        for t in panels.values():
            rank = str(t["ranks_recent"].get(m, "—"))
            cells.append(f"{t['scores'][m]:,.2f}（{rank} / {t['ranks_expanded'][m]}）")
        lines.append(f"| {m} | {'本轮' if m in RECENT else '历史'} | " + " | ".join(cells) + " |")
    lines += ["", "作为分批计时波动的参照，同一锁版 MASKCO 本轮减历史的净效益差为 " +
              "，".join(f"{p} {fmt(t['current_minus_previous_maskco'])} U" for p, t in panels.items()) + "。",
              "", "## 五项对照的配对结果", "",
              "| 面板 | 对照 | 均值 U | 几何整簇 95% 区间 U | 胜 / 平 / 负几何 | 种子 33001 / 33002 / 33003，U |",
              "|---|---|---:|---|---:|---|"]
    for panel, t in panels.items():
        for m, d in t["paired"].items():
            lo, hi = d["ci95"]
            lines.append(f"| {panel} | {m} | {fmt(d['mean'])} | [{fmt(lo)}, {fmt(hi)}] | "
                f"{d['wins']} / {d['ties']} / {d['losses']} | " + " / ".join(fmt(x) for x in d["seeds"]) + " |")
    lines += ["", "三个主来源各占三分之一，固定三种子，在每个来源内对整个几何有放回重采样 20,000 次。"
              "区间描述面板内几何变异；低重叠面板单列。", "",
              "| 主来源等权 | " + " | ".join(RECENT[1:]) + " |", "|---|" + "---:|"*5,
              "| MASKCO 配对均值 U | " + " | ".join(fmt(v["mean"]) for v in equal_source.values()) + " |",
              "| 95% 描述区间 U | " + " | ".join(f"[{fmt(v['ci95'][0])}, {fmt(v['ci95'][1])}]"
                                                    for v in equal_source.values()) + " |",
              "", "## 初解回退与计算费用", "",
              "| 终点与初解效益相同 | " + " | ".join(f"{p} /{t['cases']*3}" for p,t in panels.items()) +
              " | 全 90 格 |", "|---|" + "---:|" * (len(panels)+1)]
    for method in RECENT:
        lines.append(f"| {method} | " + " | ".join(str(t["initial_at_U"][method]) for t in panels.values())
                     + f" | {costs[method]['final_at_initial_U']}/90 |")
    seconds = (datetime.fromisoformat(status["end"])-datetime.fromisoformat(status["start"])).total_seconds()
    cpu_total = sum(v["cpu_s"] for v in costs.values())
    lines += ["", f"540 格共分配 32,400 核秒搜索，实际在线搜索与收尾 CPU 累加 {cpu_total:,.1f} 秒，"
              f"各核并行的控制器墙钟 {seconds/60:.1f} 分钟。实例无关准备单列。每格在线墙钟见 CSV，"
              "其中 ORDER_SPLIT 使用搜索时钟的 total_measured_s，其余方法计到额外终点复算结束。"
              f"每次独立进程记录的搜索前准备，MASKCO 平均 {costs[OUR]['setup_s']/costs[OUR]['cells']:.1f} 秒，"
              f"PyVRP 平均 {costs['PyVRP']['setup_s']/costs['PyVRP']['cells']:.2f} 秒。名次按模型就绪后的 60 秒在线预算计算。", "",
              "| 方法 | CPU 秒 | 在线墙钟累加秒 | 准备累加秒 | 生成的完整车队或 HGS 子代 | 已记录的原生候选指标 | 路线请求 |",
              "|---|---:|---:|---:|---:|---|---:|"]
    for m,c in costs.items():
        count = c["decoded_fleets"] if c["decoded_fleets"] is not None else c["offspring"]
        count_text = "—" if count is None else f"{count:,}"
        if m == OUR:
            detail = f"分车改善提交 {c['split_offers']:,}"
        elif m == "PyVRP":
            detail = f"通过严格冷链路线检查 {c['strict_feasible']:,}"
        elif c["audited_in_time"] is not None:
            detail = f"限时内完成评价 {c['audited_in_time']:,}"
        else:
            detail = "解码时逐步使用冷链可行性掩码"
        requests = c["native_route_requests"] if m == OUR else c["task_route_requests"]
        lines.append(f"| {m} | {c['cpu_s']:,.1f} | {c['measured_wall_s']:,.1f} | {c['setup_s']:,.1f} | "
                     f"{count_text} | {detail} | {requests:,} |")
    lines += ["", "ORDER_SPLIT 的路线请求来自原生搜索内核，其余为 Python 路线缓存的命中与未命中之和。"
              "完整车队、HGS 子代和分车改善提交对应各算法不同的搜索操作。", "",
              "## 比较范围", "",
              "| 对照 | 本次使用的作者实现 | 冷链适配与初解用途 |",
              "|---|---|---|",
              "| RouteFinder | 100 客户多任务 RF-Transformer，八视图多起点解码 | 需求、时窗、服务时间进入部署模型，逐步屏蔽冷链不可行动作。由首客开始构造，共同初解保底 |",
              "| CaDA | 100 客户多任务权重，约束提示和局部、全局双注意力 | 输入容量与时窗提示，八视图多起点构造并应用冷链可行性掩码。共同初解保底 |",
              "| MVMoE | 100 客户、四专家模型与多起点贪心解码 | 输入原始需求和时窗，每步检查冷链约束。由首客开始构造，共同初解保底 |",
              "| RRNCO | RCVRPTW 权重和 RRNet 编解码器 | 输入坐标、距离、行驶时间和时窗，按可行动作多起点构造。共同初解保底。本面板行驶时间由距离和固定速度推算 |",
              "| PyVRP 0.11.3 | 混合遗传搜索、路线交叉和局部搜索 | 共同初解进入种群。内层目标含里程、制冷和品质损失下界，可行候选按完整非线性净效益择优 |",
              "", "锁版 MASKCO 从共同初解执行掩码重构，使用已有 1,440 步冷链适配权重。四项神经对照使用作者公开权重直接迁移。"
              "六法均按完整冷链车队净效益计分；本轮衡量这些具体实现的单核 60 秒表现。"
              "本轮沿用已披露的案例和种子，另行保留的 32 例新面板仍可用于独立验证。",
              "", "[实验登记与论文](../../实验登记.md) · [原始回执](out) · "
              "[独立复算](independent_audit.json) · [全部终点](endpoints.csv) · [逐例逐种子差值](paired.csv) · "
              "[统计与计量](recent_summary.json)"]
    return "\n".join(lines) + "\n"


def main():
    meta, fresh, old_rows, status, audit = load_panels()
    panels, equal_source = summary(meta, fresh, old_rows)
    rows = receipt_rows(meta, fresh, old_rows)
    costs = totals(rows)
    destination = HERE / "results" / "benchmark01"
    pairs = [dict(case=c, seed=s, dataset=meta["cases"][c]["dataset"], geometry=meta["cases"][c]["geometry"],
             primary=int(c in meta["primary"]), low_overlap=int(c in meta["low_overlap"]),
             reference_m=OUR, comparator=m, reference_U=arms[OUR]["U"], comparator_U=arms[m]["U"],
             paired_delta_U=arms[OUR]["U"]-arms[m]["U"])
             for (c,s), arms in sorted(fresh.items()) for m in RECENT[1:]]
    report = markdown(panels, equal_source, costs, status, audit)
    figure(destination / "paired_recent.png", panels)
    write_csv(destination / "endpoints.csv", rows)
    write_csv(destination / "paired.csv", pairs)
    (destination / "recent_summary.json").write_text(json.dumps(dict(status="COMPLETE", endpoints=540,
        panels=panels, equal_source=equal_source, costs=costs, independent_audit=audit),
        ensure_ascii=False, indent=2, allow_nan=False), encoding="utf-8")
    (destination / "RESULTS.md").write_text(report, encoding="utf-8")
    print("COMPLETE", destination / "RESULTS.md")


if __name__ == "__main__":
    try:
        main()
    except (FileNotFoundError, ValueError, KeyError) as error:
        raise SystemExit(f"NOT_COMPLETE: {error}")
