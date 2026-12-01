"""Summarize the paired 60-second and equal-evaluation P8 panels."""
from collections import defaultdict
import csv
import json
import math
from pathlib import Path
from statistics import mean

HERE = Path(__file__).resolve().parent
FOLDER = HERE/"wall01"
ARMS = ("distance", "economy", "f0_r0", "f0_r1", "f0_r2")


def read(path):
    return json.loads(path.read_text(encoding="utf8"))


def collect(kind):
    quota = kind == "quota"
    prefix = "quota_" if quota else ""
    rows = []
    for i, block in enumerate(read(FOLDER/"wall_panel.json")):
        if int((FOLDER/f"{prefix}{i}.exit").read_text()) != 0:
            raise ValueError(f"{kind} block {i} incomplete")
        paired = {arm:read(FOLDER/f"{prefix}{i}_{arm}.json") for arm in ARMS}
        initial = paired["distance"]["initial_U"]
        for arm, row in paired.items():
            if (row["case"],row["source"],row["seed"],row["arm"]) != (
                block["case"],block["source"],67128 if quota else block["seed"],arm
            ):
                raise ValueError(f"{kind} identity mismatch {i}/{arm}")
            if not row["endpoint"]["independently_audited"] or not math.isclose(
                row["initial_U"],initial,rel_tol=0,abs_tol=1e-6
            ):
                raise ValueError(f"{kind} audit mismatch {i}/{arm}")
            if quota and row["requests"] != 10000:
                raise ValueError("Different work quota")
            if not quota and (row["budget_s"] != 60 or row["core"] != [block["core"]]
                              or not 0 <= row["selected_s"] <= 60):
                raise ValueError("Time budget or core mismatch")
            requests = row["requests"] if quota else row["native_route_requests"]
            seconds = row["elapsed_s"] if quota else row["budget_s"]
            rows.append(dict(protocol=kind,source=row["source"],case=row["case"],arm=arm,seed=row["seed"],
                             U=row["U"],gain_U=row["U"]-initial,vs_distance_U=row["U"]-paired["distance"]["U"],
                             vs_economy_U=row["U"]-paired["economy"]["U"],requests=requests,
                             forward_s=row["forward_s"],seconds=seconds))
    return rows


def report():
    rows = [*collect("quota"), *collect("wall")]
    with (HERE/"p8_online_metrics.csv").open("w",newline="",encoding="utf8") as stream:
        writer = csv.DictWriter(stream,rows[0].keys())
        writer.writeheader()
        writer.writerows(rows)
    lines = ["# P8 配对搜索结果", "",
             "每种协议 9 个案例、5 臂，共 45 个独立复算终点。三来源每组各 3 个案例。"
             "表中配对差单位为 U，正差表示相对相应对照净效益更大。", ""]
    arms = defaultdict(list)
    for row in rows:
        arms[row["protocol"],row["arm"]].append(row)
    for protocol, heading in (("quota","每臂 10,000 次严格路线评价"), ("wall","每臂 60 秒")):
        lines += [f"## {heading}", "",
                  "| 排序 | 相对距离 ΔU | 相对经济 ΔU | 优于距离案例数 | 优于经济案例数 | 平均评价请求 | 平均前向秒 |",
                  "|---|---:|---:|---:|---:|---:|---:|"]
        for arm in ARMS:
            data=arms[protocol,arm]
            dist = mean(r["vs_distance_U"] for r in data)
            econ = mean(r["vs_economy_U"] for r in data)
            wins_dist = sum(r["vs_distance_U"]>1e-7 for r in data)
            wins_econ = sum(r["vs_economy_U"]>1e-7 for r in data)
            requests = mean(r["requests"] for r in data)
            forward = mean(r["forward_s"] for r in data)
            lines.append(f"| {arm} | {dist:+.3f} | {econ:+.3f} | {wins_dist}/9 | {wins_econ}/9 | {requests:,.0f} | {forward:.3f} |")
        lines.append("")
    lines += ["等次数批次使用共用贪心重插和严格路线评价。",
              "等时批次计入完整求解器的在线前向、试选和搜索，权重装载与预热单独记录。"]
    (HERE/"P8_ONLINE_RESULTS.md").write_text("\n".join(lines)+"\n",encoding="utf8")


if __name__ == "__main__":
    report()
