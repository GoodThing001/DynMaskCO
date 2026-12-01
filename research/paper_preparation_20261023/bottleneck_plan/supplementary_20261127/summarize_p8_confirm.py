"""Aggregate the registered full-framework P8 replication at case level."""
from collections import defaultdict
import csv
import json
import math
from pathlib import Path
from statistics import mean

import numpy as np

HERE = Path(__file__).resolve().parent
FOLDER = HERE / "fullwall02r1"
ARMS = ("distance", "economy", "f0_r0", "f0_r1", "f0_r2")
SOURCES = ("VRPPDL", "XTW", "RWVRP")


def read(path):
    return json.loads(path.read_text(encoding="utf8"))


def write_csv(path, rows):
    with path.open("w", newline="", encoding="utf8") as stream:
        writer = csv.DictWriter(stream, fieldnames=list(rows[0]))
        writer.writeheader()
        writer.writerows(rows)


def collect():
    if int((FOLDER/"batch.exit").read_text()) != 0:
        raise ValueError("The complete registered batch has not succeeded")
    rows = []
    for index, block in enumerate(read(FOLDER/"wall_panel.json")):
        if int((FOLDER/f"{index}.exit").read_text()) != 0:
            raise ValueError(f"Block {index} incomplete")
        paired = {arm: read(FOLDER/f"{index}_{arm}.json") for arm in ARMS}
        first = paired["distance"]
        for arm, row in paired.items():
            if (row["case"], row["source"], row["seed"], row["arm"]) != (
                block["case"], block["source"], block["seed"], arm
            ):
                raise ValueError(f"Unexpected endpoint identity: {index}/{arm}")
            if row["initial_routes"] != first["initial_routes"] or not math.isclose(
                row["initial_U"], first["initial_U"], abs_tol=1e-6, rel_tol=0
            ):
                raise ValueError(f"Different initial state: {index}/{arm}")
            if (row["status"] != "AUDITED" or not row["endpoint"]["independently_audited"]
                    or row["budget_s"] != 60 or not 0 <= row["selected_s"] <= 60
                    or row["core"] != [block["core"]]):
                raise ValueError(f"Audit, budget or core mismatch: {index}/{arm}")
            rows.append(dict(source=row["source"], case=row["case"], seed=row["seed"], arm=arm,
                             U=row["U"], gain_U=row["U"]-row["initial_U"],
                             vs_distance_U=row["U"]-first["U"],
                             vs_economy_U=row["U"]-paired["economy"]["U"],
                             forward_s=row["forward_s"], forwards=row["forwards"],
                             native_route_requests=row["native_route_requests"],
                             split_orders=row["split_orders"], regret_epochs=row["regret_epochs"],
                             rank_distance=row["ranking_counts"][0], rank_raw=row["ranking_counts"][1],
                             rank_calibrated=row["ranking_counts"][2], epochs=row["epochs"]))
    if len(rows) != 135:
        raise ValueError(f"Expected 135 endpoints, got {len(rows)}")
    return rows


def main():
    rows = collect()
    write_csv(FOLDER/"endpoint_metrics.csv", rows)
    grouped = defaultdict(list)
    for row in rows:
        grouped[row["source"], row["case"], row["arm"]].append(row)
    metrics = [key for key in rows[0] if key not in ("source", "case", "seed", "arm")]
    cases = []
    for (source, case, arm), data in sorted(grouped.items()):
        if {r["seed"] for r in data} != {68101, 68102, 68103}:
            raise ValueError(f"Unpaired search seeds: {source}/{case}/{arm}")
        cases.append(dict(source=source, case=case, arm=arm,
                          **{key: mean(r[key] for r in data) for key in metrics}))
    write_csv(FOLDER/"case_metrics.csv", cases)
    rng = np.random.default_rng(68199)
    draws = rng.integers(0, 3, size=(10000, 3, 3))
    summary = []
    for arm in ARMS:
        data = [row for row in cases if row["arm"] == arm]
        record = dict(arm=arm, cases=len(data),
                      **{key: mean(row[key] for row in data) for key in metrics})
        for contrast in ("vs_distance_U", "vs_economy_U"):
            source_values = []
            for source in SOURCES:
                selected = sorted((row for row in data if row["source"] == source),
                                  key=lambda row: row["case"])
                if len(selected) != 3:
                    raise ValueError("Expected three cases per source")
                source_values.append([row[contrast] for row in selected])
            values = np.asarray(source_values)
            samples = np.stack([values[s][draws[:, s, :]].mean(axis=1) for s in range(3)]).mean(axis=0)
            record[contrast+"_lo"], record[contrast+"_hi"] = map(float, np.quantile(samples, [.025, .975]))
            record[contrast+"_wins"] = sum(row[contrast] > 1e-7 for row in data)
        summary.append(record)
    write_csv(FOLDER/"summary.csv", summary)
    source_rows = []
    seed_rows = []
    for arm in ARMS:
        for source in SOURCES:
            data = [row for row in cases if row["source"] == source and row["arm"] == arm]
            source_rows.append(dict(source=source, arm=arm,
                                    **{key: mean(row[key] for row in data) for key in metrics}))
        for seed in (68101, 68102, 68103):
            data = [row for row in rows if row["seed"] == seed and row["arm"] == arm]
            seed_rows.append(dict(seed=seed, arm=arm,
                                  **{key: mean(row[key] for row in data) for key in metrics}))
    write_csv(FOLDER/"source_metrics.csv", source_rows)
    write_csv(FOLDER/"seed_metrics.csv", seed_rows)
    lines = ["# P8 完整框架三搜索种子结果", "",
             "九案例、三配对搜索种子、五臂，共 135 个 60 秒终点完成独立复算。"
             "先在案例内平均三个种子，再按来源等权汇总；差值单位为 U。", "",
             "| 方法 | 相对距离 ΔU [95% 区间] | 相对经济 ΔU [95% 区间] | 优于距离案例 | 平均前向秒 |",
             "|---|---:|---:|---:|---:|"]
    for row in summary:
        d, e = "vs_distance_U", "vs_economy_U"
        lines.append(f"| {row['arm']} | {row[d]:+.3f} [{row[d+'_lo']:+.3f}, {row[d+'_hi']:+.3f}] "
                     f"| {row[e]:+.3f} [{row[e+'_lo']:+.3f}, {row[e+'_hi']:+.3f}] "
                     f"| {row[d+'_wins']}/9 | {row['forward_s']:.3f} |")
    lines += ["", "## 来源与种子", "",
              "| 检查点 | VRPPDL ΔU | XTW ΔU | RWVRP ΔU | 种子 68101 ΔU | 种子 68102 ΔU | 种子 68103 ΔU |",
              "|---|---:|---:|---:|---:|---:|---:|"]
    for arm in ARMS[2:]:
        values = [next(r['vs_distance_U'] for r in source_rows if r['arm']==arm and r['source']==s)
                  for s in SOURCES]
        values += [next(r['vs_distance_U'] for r in seed_rows if r['arm']==arm and r['seed']==s)
                   for s in (68101, 68102, 68103)]
        lines.append("| " + arm + " | " + " | ".join(f"{v:+.3f}" for v in values) + " |")
    lines += ["", "## 证据范围", "",
              "检查点臂保留完整求解器的距离／原始／冻结校准排序在线试选，不是纯热图排序消融。"
              "本批只比较相同 60 秒预算；前向时间和请求数为描述性数据，不能单独识别前向耗时的因果影响。",
              "", "面板为既有九个已暴露案例。区间按来源分层重采样案例 10,000 次，"
              "各来源仅三个案例，区间用于描述本面板波动。搜索种子和检查点均不作为额外独立几何。", "",
              "逐端点、案例、来源及种子表分别见 endpoint_metrics.csv、case_metrics.csv、"
              "source_metrics.csv、seed_metrics.csv；summary.csv 保存完整汇总精度。"]
    (FOLDER/"RESULTS.md").write_text("\n".join(lines)+"\n", encoding="utf8")
    print(json.dumps([dict(arm=r['arm'], vs_distance_U=r['vs_distance_U'],
                           vs_economy_U=r['vs_economy_U']) for r in summary], indent=2))


if __name__ == "__main__":
    main()
