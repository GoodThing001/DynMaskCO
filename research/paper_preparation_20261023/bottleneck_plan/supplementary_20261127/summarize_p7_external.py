"""Aggregate the locked external classical comparison by source and case."""
from collections import defaultdict
import json
from pathlib import Path
from statistics import mean

import numpy as np

from summarize_p8_confirm import read, write_csv

HERE = Path(__file__).resolve().parent
FOLDER = HERE/"p7_external04"
SOURCES = ("VRPPDL", "XTW", "RWVRP")
CONTRASTS = (("ORDER_SPLIT", "ALNS_NATIVE"), ("ORDER_SPLIT_D", "ALNS_NATIVE"),
             ("ALNS_NATIVE", "ALNS"), ("ORDER_SPLIT", "ORDER_SPLIT_D"))


def main():
    if int((FOLDER/"batch.exit").read_text()) != 0:
        raise ValueError("External batch incomplete")
    rows = []
    pairs = []
    for index, block in enumerate(read(FOLDER/"external_panel.json")):
        if not read(FOLDER/f"block_{index}.json")["paired"] or int((FOLDER/f"{index}_pair.exit").read_text()) != 0:
            raise ValueError("Unpaired comparison block")
        data = {arm: read(FOLDER/f"{index}_{arm}.json") for arm in block["arms"]}
        first = data["ALNS"]
        metrics = {}
        for arm, row in data.items():
            if (row["case"], row["source"], row["seed"], row["arm"]) != (block["case"], block["source"], block["seed"], arm):
                raise ValueError("Endpoint identity mismatch")
            if (int((FOLDER/f"{index}_{arm}.exit").read_text()) != 0 or row["status"] != "AUDITED"
                    or not row["endpoint"]["independently_audited"] or row["budget_s"] != 60
                    or row["cpu"] != [block["core"]] or not 0 <= row["selected_s"] <= 60
                    or row["initial_routes"] != first["initial_routes"] or row["initial_U"] != first["initial_U"]):
                raise ValueError("Endpoint audit, time budget or common initializer differs")
            e = row["endpoint"]
            metrics[arm] = dict(U=row["U"], quality_loss_U=e["quality_loss_value_U"],
                                refrigeration_U=e["refrigeration_cost_U"],
                                distance_cost_U=e["equivalent_loss_cost_U"]-e["quality_loss_value_U"]-e["refrigeration_cost_U"],
                                distance_km=e["distance_km"], vehicles=e["used_vehicles"])
            rows.append(dict(source=block["source"], case=block["case"], seed=block["seed"], arm=arm,
                             **metrics[arm], iterations=row["iterations"]))
        for left, right in CONTRASTS:
            delta = {key: metrics[left][key]-metrics[right][key] for key in metrics[left]}
            if abs(delta["U"]+delta["quality_loss_U"]+delta["refrigeration_U"]+delta["distance_cost_U"]) > 1e-6:
                raise ValueError("Economic decomposition does not close")
            pairs.append(dict(source=block["source"], case=block["case"], seed=block["seed"],
                              contrast=left+"-"+right, **delta))
    if len(rows) != 312 or len(pairs) != 312:
        raise ValueError("Expected 312 endpoints and 78 blocks")
    write_csv(FOLDER/"endpoint_metrics.csv", rows)
    write_csv(FOLDER/"paired_metrics.csv", pairs)
    numeric = list(metrics["ALNS"])
    grouped = defaultdict(list)
    for row in pairs:
        grouped[row["source"], row["case"], row["contrast"]].append(row)
    cases = []
    for (source, case, contrast), data in sorted(grouped.items()):
        if {r["seed"] for r in data} != {68401, 68402, 68403}:
            raise ValueError("Missing paired search seed")
        cases.append(dict(source=source, case=case, contrast=contrast,
                          **{k: mean(r[k] for r in data) for k in numeric}))
    write_csv(FOLDER/"case_contrasts.csv", cases)
    rng = np.random.default_rng(68499)
    draws = {s: rng.integers(0, n, (10000, n)) for s, n in zip(SOURCES, (10, 8, 8))}
    summary = []
    sources = []
    seeds = []
    for left, right in CONTRASTS:
        contrast = left+"-"+right
        data = [r for r in cases if r["contrast"] == contrast]
        by_source = {s: sorted((r for r in data if r["source"] == s), key=lambda r: r["case"]) for s in SOURCES}
        for source, selected in by_source.items():
            sources.append(dict(contrast=contrast, source=source, cases=len(selected),
                                **{k: mean(r[k] for r in selected) for k in numeric}))
        sampled = [np.array([r["U"] for r in by_source[s]])[draws[s]].mean(axis=1) for s in SOURCES]
        lo, hi = map(float, np.quantile(np.stack(sampled).mean(axis=0), [.025, .975]))
        summary.append(dict(contrast=contrast, **{k: mean(mean(r[k] for r in by_source[s]) for s in SOURCES) for k in numeric},
                            lo=lo, hi=hi, wins=sum(r["U"] > 1e-7 for r in data), cases=len(data)))
        for seed in (68401, 68402, 68403):
            selected = [r for r in pairs if r["contrast"] == contrast and r["seed"] == seed]
            seeds.append(dict(contrast=contrast, seed=seed,
                              **{k: mean(mean(r[k] for r in selected if r["source"] == s) for s in SOURCES) for k in numeric}))
    for name, data in (("summary", summary), ("source_contrasts", sources), ("seed_contrasts", seeds)):
        write_csv(FOLDER/f"{name}.csv", data)
    lines = ["# P7 锁定经典基线外部比较", "", "26 案例、三个配对搜索种子、四臂，共 312 个 60 秒端点完成独立复算，"
             "78 个区组共同初解一致，全部退出 0。按案例内三种子平均、来源内等权、三来源等权汇总。", "",
             "| 配对比较 | ΔU | 描述性 95% 区间 | 改善案例 |",
             "|---|---:|---:|---:|"]
    for r in summary:
        lines.append(f"| {r['contrast']} | {r['U']:+.3f} | [{r['lo']:+.3f}, {r['hi']:+.3f}] | {r['wins']}/26 |")
    lines += ["", "## 来源方向", "", "| 配对比较 | VRPPDL ΔU | XTW ΔU | RWVRP ΔU |", "|---|---:|---:|---:|"]
    for left, right in CONTRASTS:
        contrast = left+"-"+right
        values = [next(r["U"] for r in sources if r["contrast"] == contrast and r["source"] == s) for s in SOURCES]
        lines.append("| "+contrast+" | "+" | ".join(f"{v:+.3f}" for v in values)+" |")
    lines += ["", "## 费用分解", "", "| 配对比较 | 品质损失变化 U | 距离成本变化 U | 制冷成本变化 U |", "|---|---:|---:|---:|"]
    for r in summary:
        lines.append(f"| {r['contrast']} | {r['quality_loss_U']:+.3f} | {r['distance_cost_U']:+.3f} | {r['refrigeration_U']:+.3f} |")
    lines += ["", "费用变化均为左臂减右臂，三项变化的负和等于净效益增量。", "", "## 证据范围", "",
              "ALNS_NATIVE 在两个训练几何上完成预登记选择后锁定移除量 10、冷却率 0.995，"
              "保留官方 ALNS 选择／接受框架，以原生代码严格评价全部插位。ORDER_SPLIT 沿用冻结 f0_r0 及完整在线控制器。", "",
              "本批使用既有外部 26 案例，属于固定面板补证据；不把它称为新盲测。"
              "区间按来源分层重采样案例 10,000 次，不把搜索种子当独立几何。"
              "本对照不能代表所有经典求解器的性能上界。逐案例、种子及成本分解保留在 CSV 中。"]
    (FOLDER/"RESULTS.md").write_text("\n".join(lines)+"\n", encoding="utf8")
    print(json.dumps(summary, indent=2))


if __name__ == "__main__":
    main()
