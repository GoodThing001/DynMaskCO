"""Report certified small-instance gaps and nested-scale performance."""
from collections import defaultdict
import datetime as dt
import json
from pathlib import Path
from statistics import mean
import sys

from summarize_p8_confirm import read, write_csv

HERE = Path(__file__).resolve().parent
ARMS = ("ORDER_SPLIT", "ORDER_SPLIT_D", "ALNS_NATIVE")


def main(name):
    folder = HERE/name
    if int((folder/"numerical.exit").read_text()) != 0:
        raise ValueError("Sized numerical panel incomplete")
    records = read(folder/"instances.json")
    endpoints, pairs = [], []
    for index, block in enumerate(read(folder/"panel.json")):
        instance = records[block["instance"]]
        rows = {arm:read(folder/"outputs"/f"{index}_{arm}.json") for arm in ARMS}
        first = rows[ARMS[0]]
        for arm,row in rows.items():
            if (row["instance"],row["case"],row["N"],row["seed"],row["arm"],row["panel"]) != (block["instance"],instance["case"],instance["N"],block["seed"],arm,instance["panel"]):
                raise ValueError("Sized endpoint identity mismatch")
            if (row["status"] != "AUDITED" or not row["endpoint"]["independently_audited"] or row["budget_s"] != 60
                    or row["core"] != [block["core"]] or not 0 <= row["selected_s"] <= 60 or row["admission"]
                    or row["initial_routes"] != first["initial_routes"] or row["initial_U"] != first["initial_U"]
                    or sorted(i for r in row["routes"] for i in r) != list(range(1,instance["N"]+1))):
                raise ValueError("Sized endpoint audit, coverage, budget or common initializer mismatch")
            if instance["panel"] == "P9" and (row["U"] > instance["optimal_U"]+1e-6 or abs(row["economic_loss_gap_pct"]-100*(instance["optimal_U"]-row["U"])/instance["optimal_L"]) > 1e-7):
                raise ValueError("Exact economic-loss gap inconsistent")
            endpoints.append(dict(panel=instance["panel"], source=instance["source"], case=instance["case"], N=instance["N"],
                seed=block["seed"], arm=arm, U=row["U"], initial_U=row["initial_U"], gain_U=row["U"]-row["initial_U"],
                economic_loss_gap_pct=row.get("economic_loss_gap_pct"), optimal_hit=(abs(instance["optimal_U"]-row["U"])<=1e-6) if instance["panel"] == "P9" else None,
                iterations=row["iterations"], forwards=row.get("forwards",0), forward_s=row.get("forward_s",0),
                split_orders=row.get("split_orders",0), setup_s=row["setup_s"], peak_rss_mib=row["peak_rss_mib"],
                search_finished_s=row["timing"]["search_finished_s"], search_overrun_s=row["timing"]["search_overrun_s"],
                zero_reconstruction=row["iterations"]==0,
                initial_only=row["routes"]==row["initial_routes"],
                selected_s=row["selected_s"], vehicles=row["endpoint"]["used_vehicles"]))
        pairs.append(dict(panel=instance["panel"],source=instance["source"],case=instance["case"],N=instance["N"],seed=block["seed"],
            order_minus_classical_U=rows[ARMS[0]]["U"]-rows[ARMS[2]]["U"],
            distance_minus_classical_U=rows[ARMS[1]]["U"]-rows[ARMS[2]]["U"],
            order_minus_distance_U=rows[ARMS[0]]["U"]-rows[ARMS[1]]["U"]))
    if len(endpoints) != 162 or any(int(p.read_text()) for p in folder.glob("numerical*.exit")):
        raise ValueError("Incomplete matrix or failed numerical worker")
    groups = defaultdict(list)
    for row in endpoints:
        groups[row["panel"],row["source"],row["case"],row["N"],row["arm"]].append(row)
    cases = []
    keys = ("U","gain_U","iterations","forward_s","split_orders","setup_s","peak_rss_mib","search_finished_s","vehicles")
    for (panel,source,case,n,arm),rows in sorted(groups.items()):
        if len(rows) != 3 or {r["seed"] for r in rows} != {68601,68602,68603}:
            raise ValueError("Missing search replicate")
        item = dict(panel=panel,source=source,case=case,N=n,arm=arm,**{k:mean(r[k] for r in rows) for k in keys})
        item.update(gap_pct=mean(r["economic_loss_gap_pct"] for r in rows) if panel == "P9" else None,
                    gap_max_pct=max(r["economic_loss_gap_pct"] for r in rows) if panel == "P9" else None,
                    optimal_hits=sum(r["optimal_hit"] for r in rows) if panel == "P9" else None)
        cases.append(item)
    scales = []
    for n in (50,100,200,500):
        for arm in ARMS:
            selected = [r for r in cases if r["panel"] == "P10" and r["N"] == n and r["arm"] == arm]
            if len(selected) != 3:
                raise ValueError("Missing nested mother instance")
            scales.append(dict(N=n,arm=arm,**{k:mean(r[k] for r in selected) for k in keys}))
    small_summary = []
    for arm in ARMS:
        selected = [r for r in endpoints if r["panel"] == "P9" and r["arm"] == arm]
        small_summary.append(dict(arm=arm, endpoints=len(selected), gap_pct=mean(r["economic_loss_gap_pct"] for r in selected),
                                  gap_max_pct=max(r["economic_loss_gap_pct"] for r in selected), optimal_hits=sum(r["optimal_hit"] for r in selected)))
    scale_pairs, execution = [], []
    for n in (50,100,200,500):
        selected = [r for r in pairs if r["panel"] == "P10" and r["N"] == n]
        scale_pairs.append(dict(N=n, **{k:mean(r[k] for r in selected) for k in
            ("order_minus_classical_U","distance_minus_classical_U","order_minus_distance_U")}))
        for arm in ARMS:
            selected = [r for r in endpoints if r["panel"] == "P10" and r["N"] == n and r["arm"] == arm]
            execution.append(dict(N=n, arm=arm, endpoints=len(selected),
                zero_reconstruction=sum(r["zero_reconstruction"] for r in selected), initial_only=sum(r["initial_only"] for r in selected),
                forward_s=mean(r["forward_s"] for r in selected), mean_search_finished_s=mean(r["search_finished_s"] for r in selected),
                max_search_finished_s=max(r["search_finished_s"] for r in selected), max_selected_s=max(r["selected_s"] for r in selected)))
    for name,rows in (("endpoint_metrics",endpoints),("paired_metrics",pairs),("case_metrics",cases),("scale_metrics",scales),
                      ("small_summary",small_summary),("scale_contrasts",scale_pairs),("execution_summary",execution)):
        write_csv(folder/f"{name}.csv",rows)
    lines = ["# P9/P10 原生规模完整求解", "", "18 个实例、三个配对搜索种子、三方法，共 162 个 60 秒端点完成，"
             "完整路线独立复算、共同初解与截止时间通过。", "", "## P9 十客户精确差距", "",
             "Gap_L=100×(U*−U)/L*；表中为三个搜索种子的均值、最大值及命中精确最优次数。", "",
             "| 来源 / 案例 | 方法 | 平均 Gap_L % | 最大 Gap_L % | 最优命中 / 3 |", "|---|---|---:|---:|---:|"]
    for r in cases:
        if r["panel"] == "P9":
            lines.append(f"| {r['source']} / {r['case']} | {r['arm']} | {r['gap_pct']:.6f} | {r['gap_max_pct']:.6f} | {r['optimal_hits']} |")
    lines += ["", "| 方法 | 平均 Gap_L % | 最大 Gap_L % | 最优命中 / 18 |", "|---|---:|---:|---:|"]
    for r in small_summary:
        lines.append(f"| {r['arm']} | {r['gap_pct']:.6f} | {r['gap_max_pct']:.6f} | {r['optimal_hits']} |")
    lines += ["", "## P10 嵌套规模", "", "三个母实例等权，先在各实例内平均三个搜索种子。", "",
              "| 客户数 | 方法 | 净效益 U | 初解增益 U | 前向秒 | 迭代数 | Split 顺序数 | 峰值内存 MiB |", "|---:|---|---:|---:|---:|---:|---:|---:|"]
    for r in scales:
        lines.append(f"| {r['N']} | {r['arm']} | {r['U']:.3f} | {r['gain_U']:.3f} | {r['forward_s']:.3f} | {r['iterations']:.1f} | {r['split_orders']:.1f} | {r['peak_rss_mib']:.1f} |")
    lines += ["", "| 客户数 | ORDER_SPLIT−ALNS_NATIVE ΔU | ORDER_SPLIT_D−ALNS_NATIVE ΔU | ORDER_SPLIT−ORDER_SPLIT_D ΔU |",
              "|---:|---:|---:|---:|"]
    for r in scale_pairs:
        lines.append(f"| {r['N']} | {r['order_minus_classical_U']:+.3f} | {r['distance_minus_classical_U']:+.3f} | {r['order_minus_distance_U']:+.3f} |")
    large = next(r for r in execution if r["N"]==500 and r["arm"]=="ORDER_SPLIT")
    lines += ["", "## 预算与规模限制", "",
        f"500 客神经版平均前向用时 {large['forward_s']:.3f} 秒；9 个端点中 {large['zero_reconstruction']} 个未完成任何重构，"
        f"{large['initial_only']} 个终值为共同初解。原 1.6 秒轮窗口在这些运行中未留出有效的重构时间。"
        "这些端点保留为同预算规模结果，不能由准入阶段成功推断每个正式端点都执行了重构。", "",
        "所有选定终值均在 60 秒内完成独立评价。原生调用、前向或库退出清理可能跨越截止时刻，"
        f"三方法最大实际搜索结束时间分别为 {max(r['search_finished_s'] for r in endpoints if r['arm']==ARMS[0]):.3f}、"
        f"{max(r['search_finished_s'] for r in endpoints if r['arm']==ARMS[1]):.3f}、"
        f"{max(r['search_finished_s'] for r in endpoints if r['arm']==ARMS[2]):.3f} 秒；截止后的改进不计入终值。"
        "逐端点截止及实际耗时见 endpoint_metrics.csv 和 execution_summary.csv。"]
    lines += ["", "## 证据范围", "", "P9 原生求解只在真实十客户子问题运行，精确值来自既有完整枚举和集合划分证书。"
              "P10 是三个原始母实例的嵌套子集、冻结百客检查点的零重训规模测试；车队上限为 K≤N，容量仍为 20 吨。"
              "60 秒包含初始化、前向与完整搜索，模型加载及新形状编译预热单列。峰值内存为进程生命周期峰值，包括模型准备。"
              "三个母实例及其嵌套规模不构成独立大样本泛化结论。逐实例、逐种子、初始化和预算实际值见 CSV。"]
    (folder/"RESULTS.md").write_text("\n".join(lines)+"\n",encoding="utf8")
    plan = read(folder/"plan.json")
    plan.update(status="COMPLETE",audited_endpoints=162,observed_completion_utc=dt.datetime.now(dt.timezone.utc).isoformat())
    (folder/"plan.json").write_text(json.dumps(plan,indent=2),encoding="utf8")
    print(json.dumps(dict(endpoints=162,small_optimal_hits=sum(r["optimal_hit"] for r in endpoints if r["panel"] == "P9"),scale_means=scales),indent=2))


if __name__ == "__main__":
    main(sys.argv[1])
