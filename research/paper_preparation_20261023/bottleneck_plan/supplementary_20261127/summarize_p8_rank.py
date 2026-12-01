"""Summarize the complete paired ranking diagnostic without mixing budgets."""
from collections import defaultdict
import json
from pathlib import Path
from statistics import mean

import numpy as np

from summarize_p8_confirm import read, write_csv

HERE = Path(__file__).resolve().parent
FOLDER = HERE/"rankbudget01"
ARMS = ("distance", "economy", "f0_r0_raw", "f0_r0_calibrated",
        "f0_r1_raw", "f0_r1_calibrated", "f0_r2_raw", "f0_r2_calibrated")
SOURCES = ("VRPPDL", "XTW", "RWVRP")
SEEDS = (68201, 68202, 68203)


def collect():
    if int((FOLDER/"batch.exit").read_text()) != 0:
        raise ValueError("Registered diagnostic is not complete")
    rows = []
    for index, block in enumerate(read(FOLDER/"rank_panel.json")):
        if int((FOLDER/f"{index}.exit").read_text()) != 0:
            raise ValueError(f"Block {index} incomplete")
        common = None
        for budget in ("wall", "work"):
            data = {arm: read(FOLDER/f"{index}_{arm}_{budget}.json") for arm in ARMS}
            for arm, row in data.items():
                if (row["case"], row["source"], row["seed"], row["arm"], row["budget"]) != (
                    block["case"], block["source"], block["seed"], arm, budget
                ):
                    raise ValueError("Endpoint identity mismatch")
                first = row["initial_routes"], row["initial_U"]
                if common is not None and first != common:
                    raise ValueError("Common initializer mismatch")
                common = first
                if (row["status"] != "AUDITED" or not row["endpoint"]["independently_audited"] or
                        row["core"] != [block["core"]] or not 0 <= row["selected_s"] <= row["budget_s"]):
                    raise ValueError("Endpoint audit, single-core or cutoff mismatch")
                if budget == "work":
                    if (row["epochs"] != 20 or row["iterations"] != 87040 or row["budget_s"] != 300 or
                            len(row["epoch_history"]) != 20 or row["split_orders"] != 512*row["split_blocks"] or
                            any(e["iterations"] != 4352 or e["chunks"] != 32 for e in row["epoch_history"])):
                        raise ValueError("Incomplete registered reconstruction work")
                elif row["budget_s"] != 60:
                    raise ValueError("Unexpected wall-clock budget")
                expected_forwards = row["epochs"] if arm.startswith("f0_") else 0
                if row["forwards"] != expected_forwards:
                    raise ValueError("Unexpected network invocation count")
                raw = arm.rsplit("_", 1)[0]+"_raw" if arm.startswith("f0_") else arm
                rows.append(dict(source=block["source"], case=block["case"], seed=block["seed"], arm=arm,
                                 budget=budget, U=row["U"], gain_U=row["U"]-row["initial_U"],
                                 vs_distance_U=row["U"]-data["distance"]["U"],
                                 vs_economy_U=row["U"]-data["economy"]["U"], vs_raw_U=row["U"]-data[raw]["U"],
                                 iterations=row["iterations"], epochs=row["epochs"],
                                 native_route_requests=row["native_route_requests"],
                                 split_orders=row["split_orders"], split_blocks=row["split_blocks"],
                                 regret_epochs=row["regret_epochs"], forward_s=row["forward_s"],
                                 search_s=row["timing"]["search_finished_s"]))
    if len(rows) != 432:
        raise ValueError("Expected exactly 432 endpoints")
    return rows


def main():
    rows = collect()
    write_csv(FOLDER/"endpoint_metrics.csv", rows)
    numeric = [k for k in rows[0] if k not in ("source", "case", "seed", "arm", "budget")]
    grouped = defaultdict(list)
    for row in rows:
        grouped[row["source"], row["case"], row["arm"], row["budget"]].append(row)
    cases = []
    for (source, case, arm, budget), data in sorted(grouped.items()):
        if {r["seed"] for r in data} != set(SEEDS):
            raise ValueError("Missing paired search seed")
        cases.append(dict(source=source, case=case, arm=arm, budget=budget,
                          **{k: mean(r[k] for r in data) for k in numeric}))
    write_csv(FOLDER/"case_metrics.csv", cases)
    draws = np.random.default_rng(68299).integers(0, 3, (10000, 3, 3))
    summary = []
    sources = []
    seeds = []
    for budget in ("wall", "work"):
        for arm in ARMS:
            data = [r for r in cases if r["arm"] == arm and r["budget"] == budget]
            record = dict(budget=budget, arm=arm, **{k: mean(r[k] for r in data) for k in numeric})
            for contrast in ("vs_distance_U", "vs_economy_U", "vs_raw_U"):
                values = np.array([[r[contrast] for r in sorted(data, key=lambda r: r["case"]) if r["source"] == source]
                                   for source in SOURCES])
                if values.shape != (3, 3):
                    raise ValueError("Expected three cases in each source")
                samples = np.stack([values[s][draws[:, s, :]].mean(axis=1) for s in range(3)]).mean(axis=0)
                record[contrast+"_lo"], record[contrast+"_hi"] = map(float, np.quantile(samples, [.025, .975]))
                record[contrast+"_wins"] = sum(r[contrast] > 1e-7 for r in data)
            summary.append(record)
            for source in SOURCES:
                selected = [r for r in data if r["source"] == source]
                sources.append(dict(budget=budget, arm=arm, source=source,
                                    **{k: mean(r[k] for r in selected) for k in numeric}))
            for seed in SEEDS:
                selected = [r for r in rows if r["arm"] == arm and r["budget"] == budget and r["seed"] == seed]
                seeds.append(dict(budget=budget, arm=arm, seed=seed,
                                  **{k: mean(r[k] for r in selected) for k in numeric}))
    for name, data in (("summary", summary), ("source_metrics", sources), ("seed_metrics", seeds)):
        write_csv(FOLDER/f"{name}.csv", data)
    lines = ["# P8 排序与预算受控诊断", "", "432/432 个端点完成，全部独立复算通过。"
             "九个已暴露案例、三个配对搜索种子、八排序臂、两种预算。"
             "先在案例内平均种子，再按来源等权；区间按来源分层重采样案例 10,000 次。", ""]
    for budget, title in (("wall", "60 秒预算"), ("work", "87,040 次重构预算")):
        lines += ["## "+title, "", "| 排序 | 相对距离 ΔU [95% 区间] | 相对经济 ΔU | 优于距离案例 | 平均搜索秒 | 平均前向秒 |",
                  "|---|---:|---:|---:|---:|---:|"]
        for row in (r for r in summary if r["budget"] == budget):
            lines.append(f"| {row['arm']} | {row['vs_distance_U']:+.3f} [{row['vs_distance_U_lo']:+.3f}, {row['vs_distance_U_hi']:+.3f}] "
                         f"| {row['vs_economy_U']:+.3f} | {row['vs_distance_U_wins']}/9 | {row['search_s']:.3f} | {row['forward_s']:.3f} |")
        lines += [""]
    lines += ["## 同检查点校准增量", "", "| 检查点 | 60 秒：校准−原始 ΔU [95% 区间] | 固定重构：校准−原始 ΔU [95% 区间] |",
              "|---|---:|---:|"]
    for checkpoint in ("f0_r0", "f0_r1", "f0_r2"):
        cells = []
        for budget in ("wall", "work"):
            r = next(r for r in summary if r["arm"] == checkpoint+"_calibrated" and r["budget"] == budget)
            cells.append(f"{r['vs_raw_U']:+.3f} [{r['vs_raw_U_lo']:+.3f}, {r['vs_raw_U_hi']:+.3f}]")
        lines.append("| "+checkpoint+" | "+" | ".join(cells)+" |")
    lines += ["", "## 证据范围", "",
              "两预算使用同一原生搜索实现，保留贪心／regret 试选、自适应移除、聚焦、接受公式和跨车 Split。"
              "每臂固定使用指定排序；这与生产框架的三排序在线控制器有区别，生产框架重复见 ../fullwall02r1/RESULTS.md。", "",
              "work20 的 216 个端点均足额完成 20 轮及 87,040 次重构，各合格跨车分组完成 512 个 Split 顺序。"
              "实际严格路线请求和跨车分组数仍随状态变化，因此不称为等评价次数或完全等计算量。"
              "两个预算之间的差值不能单独识别前向耗时的因果影响。", "",
              "每来源仅三个已暴露案例，描述性区间不能替代独立外部确认。各检查点、来源和搜索种子的完整方向见 source_metrics.csv 与 seed_metrics.csv；"
              "不按该面板结果换选权重或校准系数。"]
    (FOLDER/"RESULTS.md").write_text("\n".join(lines)+"\n", encoding="utf8")
    print(json.dumps([dict(budget=r["budget"], arm=r["arm"], vs_distance_U=r["vs_distance_U"],
                           vs_economy_U=r["vs_economy_U"], vs_raw_U=r["vs_raw_U"]) for r in summary], indent=2))


if __name__ == "__main__":
    main()
