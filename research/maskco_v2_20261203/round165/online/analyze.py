"""Recompute every accepted fleet and summarize paired development endpoints."""
from collections import defaultdict
import csv
import json
from statistics import fmean, median
import sys

import numpy as np

from run import ARMS, HERE, SEEDS

V2 = HERE.parent.parent
sys.path.insert(0, str(V2 / "round163"))
from report import ProjectionTask, load, write_table


def audit():
    panel = json.loads((V2 / "external_scale01/panel.json").read_text(encoding="utf-8"))
    rows = {row["case"]: row for row in panel if row["N"] == 500}
    blocks = defaultdict(dict)
    initial = {}
    counts = dict(endpoints=0, states=0, routes=0, maximum_error_U=0.)
    for result in load(HERE / "main01"):
        case, seed, arm = (result[k] for k in ("case", "seed", "arm"))
        row = rows[case]
        if seed not in SEEDS or arm not in ARMS or arm in blocks[case, seed]:
            raise ValueError(f"Invalid endpoint {case}, {seed}, {arm}")
        if result["cap_s"] != 60 or result["N"] != 500 or result["recipe"] != "economic":
            raise ValueError(f"Endpoint conflicts with protocol for {case}, {arm}")
        task = ProjectionTask(row)
        previous_time, previous_u = 0., -float("inf")
        history = result["history"]
        for event in history:
            score = task.evaluate(event["routes"], audit=True)
            error = abs(score["net_benefit_U"] - event["U"])
            if error > 1e-6 or not previous_time <= event["elapsed_s"] <= 60 or event["U"] <= previous_u:
                raise ValueError(f"Invalid feasible incumbent sequence in {case}, {arm}")
            previous_time, previous_u = event["elapsed_s"], event["U"]
            counts["states"] += 1
            counts["routes"] += len(event["routes"])
            counts["maximum_error_U"] = max(error, counts["maximum_error_U"])
        if case not in initial:
            initial[case] = history[0]["routes"]
        if initial[case] != history[0]["routes"] or result["terminal_U"] != previous_u or result["restart_history"]:
            raise ValueError(f"Initial fleet or terminal record differs for {case}, {arm}")
        terminal = result["terminal_score"]
        if any(abs(terminal[k] - score[k]) > 1e-6 for k in ("distance_km", "net_benefit_U", "refrigeration_cost_U",
                                                            "quality_loss_value_U", "used_vehicles")):
            raise ValueError(f"Inconsistent terminal accounting for {case}, {arm}")
        for t in (45, 60):
            if result["snapshots"][str(t)] != next(e["U"] for e in reversed(history) if e["elapsed_s"] <= t):
                raise ValueError(f"Wrong snapshot for {case}, {seed}, {arm}")
        search = result["search"]
        block = dict(case=case, mother=row["mother"], source=row["source"], N=500, seed=seed, arm=arm,
                     U0=history[0]["U"], U45=result["snapshots"]["45"], U60=previous_u, core=result["core"][0],
                     construct_s=result["construct_s"], wall_s=result["wall_s"], states=len(history),
                     restarts=search["restarts"], group_choices=search.get("group_choices"),
                     nonfirst_maxima=search.get("nonfirst_maxima"), granular_moves=search["granular_moves"],
                     quality_loss_U=score["quality_loss_value_U"], km=score["distance_km"],
                     distance_cost_U=score["distance_km"] * row["config"]["money"]["distance_U_per_km"],
                     cold_cost_U=score["refrigeration_cost_U"], vehicles=score["used_vehicles"])
        if len(result["core"]) != 1:
            raise ValueError(f"Expected a single CPU in {case}, {arm}")
        blocks[case, seed][arm] = block
        counts["endpoints"] += 1
    expected = {(case, seed) for case in rows for seed in SEEDS}
    if set(blocks) != expected or len(rows) != 8:
        raise ValueError("Missing open development blocks")
    for key, values in blocks.items():
        if set(values) != set(ARMS) or len({v["core"] for v in values.values()}) != 1:
            raise ValueError(f"Missing arm or inconsistent affinity in {key}")
    return blocks, counts


def summarize(blocks):
    endpoints = [v for group in blocks.values() for v in group.values()]
    source_map = {r["mother"]: r["source"] for r in endpoints}
    effects, detailed = [], []
    rng = np.random.default_rng(73864)
    for candidate, control in (("saving7", "spatial7"), ("saving7", "economic"), ("spatial7", "economic")):
        for moment in (45, 60):
            key = f"U{moment}"
            by_mother = defaultdict(list)
            for group in blocks.values():
                value = group[candidate]
                by_mother[value["mother"]].append(value[key] - group[control][key])
            for mother, seeds in by_mother.items():
                detailed.append(dict(candidate=candidate, control=control, seconds=moment, source=source_map[mother],
                                     mother=mother, delta_U=fmean(seeds), seeds=len(seeds)))
            for source in ("all", *sorted(set(source_map.values()))):
                values = [fmean(v) for m, v in by_mother.items() if source == "all" or source_map[m] == source]
                sources = sorted(set(source_map.values())) if source == "all" else [source]
                draws = np.zeros(10000)
                for group_source in sources:
                    stratum = [fmean(v) for m, v in by_mother.items() if source_map[m] == group_source]
                    draws += rng.choice(stratum, size=(len(draws), len(stratum))).mean(axis=1) / len(sources)
                lo, hi = np.percentile(draws, [2.5, 97.5])
                effects.append(dict(candidate=candidate, control=control, seconds=moment, source=source,
                                    mothers=len(values), delta_U=fmean(values), median_U=median(values), lo_U=lo, hi_U=hi,
                                    wins=sum(v > .01 for v in values), ties=sum(abs(v) <= .01 for v in values),
                                    losses=sum(v < -.01 for v in values)))
    methods = []
    for arm in ARMS:
        rows = [r for r in endpoints if r["arm"] == arm]
        methods.append(dict(arm=arm, U45=fmean(r["U45"] for r in rows), U60=fmean(r["U60"] for r in rows),
                            median_restarts=median(r["restarts"] for r in rows),
                            median_granular_moves=median(r["granular_moves"] for r in rows)))
    return endpoints, effects, detailed, methods


def archived_references(endpoints):
    with (V2 / "round163/candidate01/endpoints.csv").open(encoding="utf-8", newline="") as stream:
        refs = {(r["case"], int(r["seed"]), r["arm"]): float(r["U60"]) for r in csv.DictReader(stream)
                if int(r["N"]) == 500}
    rows = []
    for arm in ARMS:
        records = [r for r in endpoints if r["arm"] == arm]
        for ref in ("v1", "current_v2", "ALNS+", "PyVRP-HGS", "NDS-Econ"):
            delta = defaultdict(list)
            for r in records:
                delta[r["mother"]].append(r["U60"] - refs[r["case"], r["seed"], ref])
            ds = [fmean(v) for v in delta.values()]
            rows.append(dict(candidate=arm, reference=ref, N=500, seconds=60, mothers=len(ds), delta_U=fmean(ds),
                             wins=sum(v > .01 for v in ds), ties=sum(abs(v) <= .01 for v in ds),
                             losses=sum(v < -.01 for v in ds), reference_batch="round163/candidate01"))
    return rows


def components(blocks):
    result = []
    for control in ("economic", "spatial7"):
        for source in ("all", "GH", "XLTW"):
            pairs = [(v["saving7"], v[control]) for v in blocks.values()
                     if source == "all" or v["saving7"]["source"] == source]
            def benefit_difference(field):
                return fmean(b[field] - a[field] for a, b in pairs)
            row = dict(candidate="saving7", control=control, source=source,
                       quality_U=benefit_difference("quality_loss_U"), distance_U=benefit_difference("distance_cost_U"),
                       refrigeration_U=benefit_difference("cold_cost_U"), extra_vehicles=-benefit_difference("vehicles"),
                       net_delta_U=-benefit_difference("U60"))
            if abs(row["quality_U"] + row["distance_U"] + row["refrigeration_U"] - row["net_delta_U"]) > 1e-6:
                raise ValueError(f"Net benefit components do not sum for {source} and {control}")
            result.append(row)
    return result


def write_report(audit_counts, effects, methods, costs, old):
    primary = [r for r in effects if r["candidate"] == "saving7" and r["seconds"] == 60]
    advance = all(r["delta_U"] > 0 if r["source"] == "all" else r["delta_U"] >= 0 for r in primary)
    decision = "通过 500 客开发准入，可按冻结规则进入多规模复验。" if advance else "未通过 500 客开发准入，保留原严格经济搜索。"
    lines = ["# 500 客同预算在线选组", "", decision, "",
             "八个开放母例各用两个冻结种子，三臂独立运行 60 秒。相同母例的所有初始车队逐路线一致。每个区组的三臂使用同一个物理核。", "",
             "| 60 秒对照 | 开发母例 | 净效益差 U | 母例胜/平/负 | 分层重采样 95% 描述区间 U |",
             "|---|---|---:|---:|---:|"]
    labels = {"economic": "原经济规则", "spatial7": "同池随机选组", "saving7": "移除距离节省选组"}
    for r in primary:
        lines.append(f"| 移除距离节省选组 − {labels[r['control']]} | {r['source']} | {r['delta_U']:+,.2f} | "
                     f"{r['wins']}/{r['ties']}/{r['losses']} | [{r['lo_U']:+,.2f}, {r['hi_U']:+,.2f}] |")
    lines += ["", "| 求解规则 | 45 秒平均 U | 60 秒平均 U | 重启中位数 | 接受的粒度移动中位数 |", "|---|---:|---:|---:|---:|"]
    for r in methods:
        lines.append(f"| {labels[r['arm']]} | {r['U45']:,.2f} | {r['U60']:,.2f} | "
                     f"{r['median_restarts']:g} | {r['median_granular_moves']:g} |")
    lines += ["", "## 净效益构成", "", "各项均为节省方向，正值提高总净效益。", "",
              "| 移除距离节省选组相对的对照 | 品质折损 ΔU | 距离成本 ΔU | 制冷成本 ΔU | 净效益 ΔU | 用车数量差 |",
              "|---|---:|---:|---:|---:|---:|"]
    for r in costs:
        if r["source"] == "all":
            lines.append(f"| {labels[r['control']]} | {r['quality_U']:+,.2f} | {r['distance_U']:+,.2f} | "
                         f"{r['refrigeration_U']:+,.2f} | {r['net_delta_U']:+,.2f} | {r['extra_vehicles']:+.2f} |")
    lines += ["", "## 版本与口径", "",
              "第 163 轮的参考方法与本轮使用相同实例、种子、预算和目标，但执行批次不同。三臂的判定只采用本轮同核运行的配对差。", "",
              "| 本轮 500 客规则 | 对冻结 V1 ΔU | 对第 163 轮登记的原生 V2 ΔU | 对 ALNS+ ΔU |", "|---|---:|---:|---:|"]
    for method in methods:
        arm = method["arm"]
        reference = {r["reference"]: r["delta_U"] for r in old if r["candidate"] == arm}
        lines.append(f"| {labels[arm]} | {reference['v1']:+,.2f} | {reference['current_v2']:+,.2f} | {reference['ALNS+']:+,.2f} |")
    lines += ["", f"本机复算 {audit_counts['endpoints']} 个端点的 {audit_counts['states']:,} 个接受状态和 "
              f"{audit_counts['routes']:,} 条路线，最大目标差 {audit_counts['maximum_error_U']:g} U。"
              "逐路线检查覆盖、容量、时窗、品质、回仓及目标分解。", "",
              "在线两臂共享建组分布、评分计算和每次八组的额度。路径分化后，各次重启面对各自的父解和候选组。"
              "按母例平均种子，再分别对 GH 与 XLTW 汇总。两个来源各有四个母例，区间仅描述当前开发面板。"
              "距离代理对组内相邻客户分别计价，实际多客移除与严格重插产生的效益需要以后续计算确认。", "",
              "[预登记](PROTOCOL.md) · [原始端点](main01/) · [逐母例差值](main01/mother_effects.csv) · "
              "[全部配对与时间点](main01/effects.csv) · [独立复算](main01/independent_audit.json)"]
    (HERE / "RESULTS.md").write_text("\n".join(lines) + "\n", encoding="utf-8")


def main():
    out = HERE / "main01"
    blocks, counts = audit()
    endpoints, effects, detailed, methods = summarize(blocks)
    costs = components(blocks)
    old = archived_references(endpoints)
    write_table(out / "endpoints.csv", endpoints)
    write_table(out / "effects.csv", effects)
    write_table(out / "mother_effects.csv", detailed)
    write_table(out / "methods.csv", methods)
    write_table(out / "components.csv", costs)
    write_table(out / "archived_references.csv", old)
    (out / "independent_audit.json").write_text(json.dumps(counts, indent=2), encoding="utf-8")
    write_report(counts, effects, methods, costs, old)
    primary = [r for r in effects if r["candidate"] == "saving7" and r["seconds"] == 60]
    print(json.dumps(dict(audit=counts, primary=primary), ensure_ascii=True, indent=2), flush=True)


if __name__ == "__main__":
    main()
