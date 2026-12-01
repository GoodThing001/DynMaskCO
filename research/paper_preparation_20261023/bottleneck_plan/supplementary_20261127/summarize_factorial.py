"""Aggregate the contemporaneous factorial confirmation at the case level."""
from collections import defaultdict
import json
from pathlib import Path
from statistics import mean

import numpy as np

from summarize_p8_confirm import read, write_csv

HERE = Path(__file__).resolve().parent
FOLDER = HERE / "factorial_confirm01"
SOURCES = ("VRPPDL", "XTW", "RWVRP")
ARMS = ("HYBRID_D", "HYBRID", "ORDER_SPLIT_D", "ORDER_SPLIT")
CONTRASTS = {
    "C_split_learned": {"ORDER_SPLIT": 1, "HYBRID": -1},
    "D_split_distance": {"ORDER_SPLIT_D": 1, "HYBRID_D": -1},
    "A_learning_without_split": {"HYBRID": 1, "HYBRID_D": -1},
    "B_learning_with_split": {"ORDER_SPLIT": 1, "ORDER_SPLIT_D": -1},
    "interaction": {"ORDER_SPLIT": 1, "ORDER_SPLIT_D": -1, "HYBRID": -1, "HYBRID_D": 1},
}
LABELS = {
    "C_split_learned": "C：学习条件下 Split 组合增量",
    "D_split_distance": "D：距离条件下 Split 组合增量",
    "A_learning_without_split": "A：无 Split 时学习增量",
    "B_learning_with_split": "B：有 Split 时学习增量",
    "interaction": "交互：B−A=C−D",
}
METRICS = ("U", "quality_loss_U", "distance_cost_U", "refrigeration_U", "distance_km", "vehicles")
EXECUTION = ("iterations", "epochs", "forwards", "forward_s", "split_orders", "split_offers",
             "native_route_requests", "cpu_s", "search_finished_s", "cpu_fraction")


def main():
    plan = read(FOLDER / "plan.json")
    if int((FOLDER / "batch.exit").read_text()) != 0:
        raise ValueError("The registered batch is incomplete")
    panel = read(FOLDER / "panel.json")
    rows, pairs = [], []
    for index, block in enumerate(panel):
        pair = read(FOLDER / f"block_{index}.json")
        if not pair["paired"] or int((FOLDER / f"{index}.exit").read_text()) != 0:
            raise ValueError("Incomplete four-arm block")
        data = {arm: read(FOLDER / f"{index}_{arm}.json") for arm in ARMS}
        first = data[ARMS[0]]
        metrics = {}
        for arm, row in data.items():
            if (row["case"], row["source"], row["seed"], row["arm"], row["method"], row["order"]) != (
                    block["case"], block["source"], block["seed"], arm, arm, block["arms"].index(arm)):
                raise ValueError("Endpoint identity or registered order differs")
            if (row["status"] != "AUDITED" or not row["endpoint"]["independently_audited"]
                    or row["budget_s"] != 60 or row["core"] != [block["core"]]
                    or row["checkpoint"] != "f0_r0" or not 0 <= row["selected_s"] <= 60
                    or row["initial_routes"] != first["initial_routes"] or row["initial_U"] != first["initial_U"]):
                raise ValueError("Endpoint audit, budget, core, checkpoint or initializer differs")
            if arm.endswith("_D") and row["forwards"] != 0:
                raise ValueError("Distance arm used inference")
            if arm.startswith("HYBRID") and any(row[k] for k in (
                    "split_blocks", "split_orders", "split_offers", "split_route_requests")):
                raise ValueError("No-Split arm invoked Split")
            e = row["endpoint"]
            if abs(row["U"] - e["net_benefit_U"]) > 1e-7:
                raise ValueError("Endpoint objective mismatch")
            metrics[arm] = dict(U=row["U"], quality_loss_U=e["quality_loss_value_U"],
                                distance_cost_U=e["equivalent_loss_cost_U"] - e["quality_loss_value_U"] - e["refrigeration_cost_U"],
                                refrigeration_U=e["refrigeration_cost_U"], distance_km=e["distance_km"], vehicles=e["used_vehicles"])
            elapsed = row["timing"]["search_finished_s"]
            rows.append(dict(source=block["source"], case=block["case"], seed=block["seed"],
                             arm=arm, core=block["core"], order=row["order"], **metrics[arm],
                             **{k: row[k] for k in EXECUTION if k not in ("search_finished_s", "cpu_fraction")},
                             search_finished_s=elapsed, cpu_fraction=row["cpu_s"] / elapsed,
                             selected_s=row["selected_s"], initial_U=row["initial_U"],
                             host_load_start=row["host_load_start"][0], host_load_end=row["host_load_end"][0]))
        for contrast, weights in CONTRASTS.items():
            delta = {key: sum(w * metrics[arm][key] for arm, w in weights.items()) for key in METRICS}
            if abs(delta["U"] + delta["quality_loss_U"] + delta["distance_cost_U"] + delta["refrigeration_U"]) > 1e-6:
                raise ValueError("Economic decomposition does not close")
            pairs.append(dict(source=block["source"], case=block["case"], seed=block["seed"], contrast=contrast, **delta))
    if len(rows) != 312 or len(panel) != 78:
        raise ValueError("Expected exactly 312 endpoints and 78 blocks")
    write_csv(FOLDER / "endpoint_metrics.csv", rows)
    write_csv(FOLDER / "paired_metrics.csv", pairs)
    grouped = defaultdict(list)
    for row in pairs:
        grouped[row["source"], row["case"], row["contrast"]].append(row)
    cases = []
    for (source, case, contrast), data in sorted(grouped.items()):
        if {r["seed"] for r in data} != set(plan["seeds"]) or len(data) != 3:
            raise ValueError("Missing or duplicated paired search seed")
        cases.append(dict(source=source, case=case, contrast=contrast,
                          **{k: mean(r[k] for r in data) for k in METRICS}))
    write_csv(FOLDER / "case_contrasts.csv", cases)
    rng = np.random.default_rng(plan["bootstrap_seed"])
    draws = {s: rng.integers(0, n, (plan["bootstrap_draws"], n)) for s, n in zip(SOURCES, (10, 8, 8))}
    summary, sources, seeds = [], [], []
    for contrast in CONTRASTS:
        data = [r for r in cases if r["contrast"] == contrast]
        by_source = {s: sorted((r for r in data if r["source"] == s), key=lambda r: r["case"]) for s in SOURCES}
        sampled = []
        for source, selected in by_source.items():
            boot = np.array([r["U"] for r in selected])[draws[source]].mean(axis=1)
            sampled.append(boot)
            lo, hi = map(float, np.quantile(boot, [.025, .975]))
            sources.append(dict(contrast=contrast, source=source, cases=len(selected),
                                **{k: mean(r[k] for r in selected) for k in METRICS}, lo=lo, hi=hi,
                                wins=sum(r["U"] > 1e-7 for r in selected)))
        boot = np.stack(sampled).mean(axis=0)
        lo, hi, lo_adjusted, hi_adjusted = map(float, np.quantile(boot, [.025, .975, .0125, .9875]))
        summary.append(dict(contrast=contrast,
                            **{k: mean(mean(r[k] for r in by_source[s]) for s in SOURCES) for k in METRICS},
                            lo=lo, hi=hi, lo_97_5=lo_adjusted, hi_97_5=hi_adjusted,
                            wins=sum(r["U"] > 1e-7 for r in data), cases=len(data)))
        for seed in plan["seeds"]:
            selected = [r for r in pairs if r["contrast"] == contrast and r["seed"] == seed]
            seeds.append(dict(contrast=contrast, seed=seed,
                              **{k: mean(mean(r[k] for r in selected if r["source"] == s) for s in SOURCES) for k in METRICS}))
    execution = []
    for arm in ARMS:
        selected = [r for r in rows if r["arm"] == arm]
        execution.append(dict(arm=arm, endpoints=len(selected), **{k: mean(r[k] for r in selected) for k in EXECUTION},
                              min_cpu_fraction=min(r["cpu_fraction"] for r in selected),
                              max_search_finished_s=max(r["search_finished_s"] for r in selected),
                              max_selected_s=max(r["selected_s"] for r in selected),
                              zero_iterations=sum(r["iterations"] == 0 for r in selected)))
    for name, data in (("summary", summary), ("source_contrasts", sources), ("seed_contrasts", seeds), ("execution_summary", execution)):
        write_csv(FOLDER / f"{name}.csv", data)
    checks = dict(status="COMPLETE", endpoints=len(rows), paired_blocks=len(panel),
                  common_initial_blocks=len(panel), same_core_blocks=len(panel),
                  learned_with_inference=sum(not r["arm"].endswith("_D") and r["forwards"] > 0 for r in rows),
                  split_with_orders=sum(r["arm"].startswith("ORDER") and r["split_orders"] > 0 for r in rows),
                  max_selected_s=max(r["selected_s"] for r in rows),
                  host_load_min=min(r["host_load_start"] for r in rows), host_load_max=max(r["host_load_end"] for r in rows))
    (FOLDER / "completion.json").write_text(json.dumps(checks, indent=2), encoding="utf8")
    report(summary, sources, seeds, execution)
    print(json.dumps(dict(checks=checks, summary=summary), indent=2))


def report(summary, sources, seeds, execution):
    lines = ["# 核心机制同期四臂确认", "", "26 个原外部案例、三个新配对搜索种子、四臂，共 312 个 60 秒端点完成。"
             "78 个区组均同物理核、轮换执行顺序、共同初解一致，全部通过严格独立终点评价。"
             "冻结权重为 f0_r0。", "", "## 主结果", "",
             "先案例内平均三种子，再来源内案例等权，最后三来源等权。正 ΔU 表示左侧机制提高净效益。", "",
             "| 配对量 | ΔU | 描述性 95% 区间 | 改善案例 |", "|---|---:|---:|---:|"]
    for r in summary:
        lines.append(f"| {LABELS[r['contrast']]} | {r['U']:+.3f} | [{r['lo']:+.3f}, {r['hi']:+.3f}] | {r['wins']}/26 |")
    lines += ["", "两项主比较的 97.5% 区间采用双比较 Bonferroni 口径："]
    for r in summary[:2]:
        lines.append(f"{LABELS[r['contrast']]} [{r['lo_97_5']:+.3f}, {r['hi_97_5']:+.3f}] U。")
    lines += ["", "两条 Split 主比较的校正区间均高于零，三个搜索种子的三来源平均增量也均为正，"
              "支持跨车顺序搜索与经济分车组合在本面板上的贡献。学习增量在本批有正向支持，主要来自 XTW；"
              "交互区间跨零。结合既有 P8 的检查点差异，学习模块的跨来源、跨检查点稳定优势仍未成立。", "",
              "[效应与区间图（PDF）](factorial_effects.pdf) · [矢量图（SVG）](factorial_effects.svg) · [完整精度表](summary.csv)"]
    lines += ["", "## 来源差异", "", "| 配对量 | 来源 | ΔU | 描述性 95% 区间 | 改善案例 |", "|---|---|---:|---:|---:|"]
    for r in sources:
        lines.append(f"| {LABELS[r['contrast']]} | {r['source']} | {r['U']:+.3f} | [{r['lo']:+.3f}, {r['hi']:+.3f}] | {r['wins']}/{r['cases']} |")
    lines += ["", "## 搜索种子", "", "| 配对量 | 68701 | 68702 | 68703 |", "|---|---:|---:|---:|"]
    for contrast in CONTRASTS:
        values = [r["U"] for r in seeds if r["contrast"] == contrast]
        lines.append("| " + LABELS[contrast] + " | " + " | ".join(f"{v:+.3f}" for v in values) + " |")
    lines += ["", "## 费用分解", "", "| 配对量 | 品质损失变化 U | 距离成本变化 U | 制冷成本变化 U |", "|---|---:|---:|---:|"]
    for r in summary:
        lines.append(f"| {LABELS[r['contrast']]} | {r['quality_loss_U']:+.3f} | {r['distance_cost_U']:+.3f} | {r['refrigeration_U']:+.3f} |")
    lines += ["", "各费用变化的负和等于净效益增量。", "", "## 执行统计", "",
              "下表为各臂 78 个端点的算术均值；模型装载与预热、原生编译在预算外，所有搜索与推理计入 60 秒。", "",
              "| 方法 | 重构次数 | 前向秒数 | Split 顺序数 | CPU 秒数 | CPU／墙钟 | 最晚终值秒数 |", "|---|---:|---:|---:|---:|---:|---:|"]
    for r in execution:
        lines.append(f"| {r['arm']} | {r['iterations']:.0f} | {r['forward_s']:.3f} | {r['split_orders']:.0f} | {r['cpu_s']:.3f} | {r['cpu_fraction']:.3f} | {r['max_selected_s']:.3f} |")
    lines += ["", "## 证据范围", "",
              "该四臂比较识别冻结求解器中相近路线分组、访问顺序提案与经济动态规划分车这一组合的同预算增量。"
              "学习臂采用原完整在线控制器，包含距离／原始热图／冻结校准选择；它不是纯热图排序。"
              "组合模块内部的分组、提案和动态规划不分别归因。", "",
              "本批使用已有的外部面板，属于同期确认而非新盲测。区间以来源内案例为重采样单位，10,000 次，种子 68799；"
              "搜索种子先在案例内平均。两条主比较另外给出 97.5% 区间，其余比较及来源区间保持描述性身份。"
              "共享服务器上的同核和次序轮换控制了配对的调度条件，仍可能存在随时间变化的外部负载；CPU／墙钟及主机负载保留在逐端点表中。", "",
              "原 P3 的跨批结果作为历史证据保留。本批的主机制论证以本批全部 312 个同期端点为依据。"]
    (FOLDER / "RESULTS.md").write_text("\n".join(lines) + "\n", encoding="utf8")


if __name__ == "__main__":
    main()
