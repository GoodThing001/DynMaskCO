"""Aggregate paired local insertion results at the original case level."""
from collections import defaultdict
import csv
import json
from pathlib import Path
from statistics import mean

import numpy as np

HERE = Path(__file__).resolve().parent


def read(path):
    return json.loads(path.read_text(encoding="utf8"))


def run():
    panel = read(HERE / "p8_fixed_state.json")
    groups = defaultdict(lambda: defaultdict(list))
    for source, cases in panel["groups"].items():
        if int((HERE / f"{source}.exit").read_text()) != 0:
            raise ValueError(f"{source} worker failed")
        rows = [json.loads(line) for line in (HERE / f"p8_{source}.jsonl").read_text().splitlines()]
        expected = {(case, anchor["anchor"], mask) for case, anchors in cases.items()
                    for anchor in anchors for mask in range(2)}
        seen = {(r["case"], r["anchor"], r["mask"]) for r in rows if r["source"] == source}
        if seen != expected or len(rows) != len(expected) or any(len(r["moves"]) != 10 for r in rows):
            raise ValueError(f"{source} rows do not match registration")
        for row in rows:
            groups[source][row["case"]].extend(row["moves"])
    first = next(iter(next(iter(groups.values())).values()))[0]
    arms = sorted(first["scores"])
    records = []
    for source, cases in groups.items():
        for case, moves in sorted(cases.items()):
            for arm in arms:
                options = [move["scores"][arm] for move in moves]
                records.append(dict(source=source, case=case, arm=arm, customers=len(moves),
                                    regret_U=mean(m["regret_U"] for m in options),
                                    hit_rate=mean(int(m["hit"]) for m in options),
                                    feasible_shortlist=mean(m["feasible"] for m in options)))
    with (HERE / "p8_case_metrics.csv").open("w", newline="", encoding="utf8") as stream:
        writer = csv.DictWriter(stream, records[0].keys())
        writer.writeheader()
        writer.writerows(records)
    metrics = {(r["source"], r["case"], r["arm"]): r for r in records}
    indices = {s: np.random.default_rng([20261127, i]).integers(0, len(c), (20000, len(c)))
               for i, (s, c) in enumerate(groups.items())}
    lines = ["# P8 固定状态插位诊断", "", "## 结果", "",
             "| 排序 | 等权遗憾 U ↓ | 等权最优召回率 ↑ | 相对距离遗憾差 U（95% 描述区间） | 相对经济代理遗憾差 U |",
             "|---|---:|---:|---:|---:|"]
    summary = {}
    for arm in arms:
        summary[arm] = {}
        draws = []
        for source, cases in groups.items():
            scores = [metrics[source, case, arm] for case in sorted(cases)]
            regret = np.array([r["regret_U"] for r in scores])
            delta_distance = regret - [metrics[source, case, "distance"]["regret_U"] for case in sorted(cases)]
            delta_economy = regret - [metrics[source, case, "economy"]["regret_U"] for case in sorted(cases)]
            draws.append(delta_distance[indices[source]].mean(axis=1))
            summary[arm][source] = dict(regret_U=float(regret.mean()), hit_rate=mean(r["hit_rate"] for r in scores),
                                       vs_distance_U=float(delta_distance.mean()), vs_economy_U=float(delta_economy.mean()))
        items = list(summary[arm].values())
        macro = {key: mean(item[key] for item in items) for key in items[0]}
        lo, hi = np.quantile(np.mean(draws, axis=0), [.025, .975])
        macro["vs_distance_interval_U"] = [float(lo), float(hi)]
        summary[arm]["macro"] = macro
        lines.append(f"| {arm} | {macro['regret_U']:.4f} | {macro['hit_rate']:.2%} | "
                     f"{macro['vs_distance_U']:+.4f} [{lo:+.4f}, {hi:+.4f}] | {macro['vs_economy_U']:+.4f} |")
    moves = sum(len(rows) for cases in groups.values() for rows in cases.values())
    lines.extend(["", f"覆盖原三来源 26 个案例、78 个状态、156 个共同掩码和 {moves:,} 个逐客户对照。"
                  "区间由各来源内按案例整组重采样 20,000 次得到，并对来源等权。"
                  "终点路线由共同冷链评价器独立复算，插位参照使用同一严格评价器。",
                  "", "结果对应固定搜索状态下的局部候选排序。"])
    (HERE / "P8_FIXED_STATE_RESULTS.md").write_text("\n".join(lines)+"\n", encoding="utf8")
    (HERE / "p8_summary.json").write_text(json.dumps(summary, indent=2), encoding="utf8")
    print(f"{moves} candidate comparisons across {len(records)//len(arms)} cases")


if __name__ == "__main__":
    run()
