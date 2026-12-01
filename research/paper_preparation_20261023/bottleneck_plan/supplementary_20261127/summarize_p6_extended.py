"""Summarize paired scenario endpoints and feasible-route repricing."""
from collections import defaultdict
import datetime as dt
import json
from pathlib import Path
from statistics import mean

import numpy as np

from p6_admission import SCENARIOS
from summarize_p8_confirm import read, write_csv

HERE = Path(__file__).resolve().parent
FOLDER = HERE / "p6_extended02"
SOURCES = ("VRPPDL", "XTW", "RWVRP")
ARMS = ("ORDER_SPLIT", "ORDER_SPLIT_D", "ALNS_NATIVE")
CONTRASTS = ((ARMS[0], ARMS[2]), (ARMS[1], ARMS[2]), (ARMS[0], ARMS[1]))
SEEDS = {68501, 68502, 68503}


def metrics(e):
    return dict(U=e["net_benefit_U"], quality_loss_U=e["quality_loss_value_U"],
                distance_cost_U=e["equivalent_loss_cost_U"]-e["quality_loss_value_U"]-e["refrigeration_cost_U"],
                refrigeration_U=e["refrigeration_cost_U"], distance_km=e["distance_km"],
                vehicles=e["used_vehicles"])


def main():
    if int((FOLDER / "batch.exit").read_text()) != 0:
        raise ValueError("Scenario batch incomplete")
    endpoints, pairs, repricing = [], [], []
    for index, block in enumerate(read(FOLDER / "scenario_panel.json")):
        if not read(FOLDER / f"block_{index}.json")["paired"]:
            raise ValueError("Scenario pairing failed")
        for condition in SCENARIOS:
            scenario = condition[0]
            rows = {arm: read(FOLDER / f"{index}_{scenario}_{arm}.json") for arm in ARMS}
            first = rows[ARMS[0]]
            for arm, row in rows.items():
                if (row["case"], row["source"], row["seed"], row["arm"], row["scenario"]) != (block["case"], block["source"], block["seed"], arm, scenario):
                    raise ValueError("Scenario endpoint identity mismatch")
                if (row["status"] != "AUDITED" or not row["endpoint"]["independently_audited"]
                        or row["budget_s"] != 60 or not 0 <= row["selected_s"] <= 60
                        or row["core"] != [block["core"]] or row["scenario_parameters"] != list(condition)
                        or row["initial_U"] != first["initial_U"] or row["initial_routes"] != first["initial_routes"]
                        or abs(row["U"]-row["endpoint"]["net_benefit_U"]) > 1e-7):
                    raise ValueError("Scenario audit, parameter, initializer or cutoff mismatch")
                endpoints.append(dict(source=block["source"], case=block["case"], seed=block["seed"],
                                      scenario=scenario, arm=arm, **metrics(row["endpoint"]),
                                      iterations=row["iterations"], selected_s=row["selected_s"]))
            for left, right in CONTRASTS:
                a, b = metrics(rows[left]["endpoint"]), metrics(rows[right]["endpoint"])
                delta = {key: a[key]-b[key] for key in a}
                if abs(delta["U"]+delta["quality_loss_U"]+delta["distance_cost_U"]+delta["refrigeration_U"]) > 1e-6:
                    raise ValueError("Scenario economic decomposition does not close")
                pairs.append(dict(source=block["source"], case=block["case"], seed=block["seed"],
                                  scenario=scenario, contrast=left+"-"+right, **delta))
        for arm in ARMS:
            records = read(FOLDER / f"reprice_{index}_{arm}.json")
            if len(records) != 8 or {r["scenario"] for r in records} != {s[0] for s in SCENARIOS[1:]}:
                raise ValueError("Incomplete route repricing")
            for row in records:
                endpoint = read(FOLDER / f"{index}_{row['scenario']}_{arm}.json")
                if (row["case"], row["source"], row["seed"], row["arm"]) != (block["case"], block["source"], block["seed"], arm):
                    raise ValueError("Repricing identity mismatch")
                if row["new_endpoint"] != endpoint["endpoint"] or row["new_U"] != endpoint["U"]:
                    raise ValueError("Repricing endpoint mismatch")
                if row["old_feasible"]:
                    if (not row["old_endpoint"]["independently_audited"] or row["old_U"] != row["old_endpoint"]["net_benefit_U"]
                            or abs(row["replanning_U"]-(row["new_U"]-row["old_U"])) > 1e-7):
                        raise ValueError("Feasible repricing lacks independent audit")
                elif any(row[k] is not None for k in ("old_U", "old_endpoint", "replanning_U")):
                    raise ValueError("Infeasible old routes cannot have a replanning gain")
                repricing.append({k: v for k, v in row.items() if not k.endswith("endpoint")})
    if len(endpoints) != 729 or len(repricing) != 648 or any(int(p.read_text()) for p in FOLDER.glob("*.exit")):
        raise ValueError("Incomplete scenario matrix or failed process")
    numeric = list(metrics(first["endpoint"]))
    grouped = defaultdict(list)
    for row in pairs:
        grouped[row["source"], row["case"], row["scenario"], row["contrast"]].append(row)
    cases = []
    for (source, case, scenario, contrast), rows in sorted(grouped.items()):
        if {r["seed"] for r in rows} != SEEDS or len(rows) != 3:
            raise ValueError("Incomplete seed pairing")
        cases.append(dict(source=source, case=case, scenario=scenario, contrast=contrast,
                          **{k: mean(r[k] for r in rows) for k in numeric}))
    rng = np.random.default_rng(68599)
    draws = {s: rng.integers(0, 3, (10000, 3)) for s in SOURCES}
    summary, sources = [], []
    for scenario, *_ in SCENARIOS:
        for left, right in CONTRASTS:
            contrast = left+"-"+right
            data = [r for r in cases if r["scenario"] == scenario and r["contrast"] == contrast]
            by_source = {s: sorted((r for r in data if r["source"] == s), key=lambda r: r["case"]) for s in SOURCES}
            for source, selected in by_source.items():
                if len(selected) != 3:
                    raise ValueError("Expected three cases per source")
                sources.append(dict(scenario=scenario, contrast=contrast, source=source,
                                    **{k: mean(r[k] for r in selected) for k in numeric}))
            sampled = [np.array([r["U"] for r in by_source[s]])[draws[s]].mean(axis=1) for s in SOURCES]
            lo, hi = map(float, np.quantile(np.stack(sampled).mean(axis=0), [.025, .975]))
            summary.append(dict(scenario=scenario, contrast=contrast,
                                **{k: mean(mean(r[k] for r in by_source[s]) for s in SOURCES) for k in numeric},
                                lo=lo, hi=hi, wins=sum(r["U"] > 1e-7 for r in data), cases=9))
    replan_cases, replan_summary = [], []
    for scenario, *_ in SCENARIOS[1:]:
        for arm in ARMS:
            data = [r for r in repricing if r["scenario"] == scenario and r["arm"] == arm]
            case_groups = defaultdict(list)
            for row in data:
                case_groups[row["source"], row["case"]].append(row)
            selected_cases = []
            for (source, case), rows in sorted(case_groups.items()):
                feasible = [r for r in rows if r["old_feasible"]]
                item = dict(source=source, case=case, scenario=scenario, arm=arm, pairs=3,
                            old_feasible=len(feasible), old_infeasible=3-len(feasible),
                            replanning_U=mean(r["replanning_U"] for r in feasible) if feasible else None)
                replan_cases.append(item)
                if feasible:
                    selected_cases.append(item)
            by_source = {s: [r for r in selected_cases if r["source"] == s] for s in SOURCES}
            available = [s for s in SOURCES if by_source[s]]
            replan_summary.append(dict(scenario=scenario, arm=arm, pairs=len(data),
                old_feasible=sum(r["old_feasible"] for r in data), restored_feasibility=sum(not r["old_feasible"] for r in data),
                feasible_cases=len(selected_cases), represented_sources=len(available),
                conditional_replanning_U=mean(mean(r["replanning_U"] for r in by_source[s]) for s in available) if available else None))
    for name, data in (("endpoint_metrics", endpoints), ("paired_metrics", pairs), ("case_contrasts", cases),
                       ("source_contrasts", sources), ("summary", summary), ("repricing", repricing),
                       ("replanning_cases", replan_cases), ("replanning_summary", replan_summary)):
        write_csv(FOLDER / f"{name}.csv", data)
    lines = ["# P6 九情景冷链敏感性", "", "九案例、九情景、三个搜索种子、三方法，共 729 个 60 秒端点完成独立复算；"
             "27 个区组共同初解一致，648 条基准路线情景复评完成，全部进程退出 0。", "",
             "案例内平均三种子，来源内三案例等权，三来源等权。区间按来源分层重采样案例 10,000 次。", "",
             "| 情景 | ORDER_SPLIT−ALNS_NATIVE ΔU [95% 区间] | ORDER_SPLIT_D−ALNS_NATIVE ΔU | ORDER_SPLIT−ORDER_SPLIT_D ΔU |", "|---|---:|---:|---:|"]
    for scenario, *_ in SCENARIOS:
        selected = [r for r in summary if r["scenario"] == scenario]
        a, b, c = selected
        lines.append(f"| {scenario} | {a['U']:+.3f} [{a['lo']:+.3f}, {a['hi']:+.3f}] | {b['U']:+.3f} | {c['U']:+.3f} |")
    lines += ["", "## 旧路线复评与重规划", "", "| 情景 | 方法 | 旧路线可行 / 27 | 恢复可行数 | 有可行配对案例 / 9 | 条件重规划 ΔU |", "|---|---|---:|---:|---:|---:|"]
    for r in replan_summary:
        gain = f"{r['conditional_replanning_U']:+.3f}" if r["conditional_replanning_U"] is not None else "NA"
        lines.append(f"| {r['scenario']} | {r['arm']} | {r['old_feasible']} | {r['restored_feasibility']} | {r['feasible_cases']} | {gain} |")
    lines += ["", "条件收益在各案例可行旧路线种子内取均值，再按案例、来源等权；各方法分母可能不同。"
              "旧路线不可行时只计恢复可行，不填入收益。重规划为从共同初解独立求解，未以上一情景路线热启动。", "",
              "## 证据范围", "", "这是固定九案例的模型参数敏感性。情景沿用已登记的动力学、品质阈值、货值、"
              "运输成本、制冷系数与环境温度，未据结果选择参数。九个情景及三种比较均保留，区间为探索性描述，未作多重比较校正。"
              "温度与费用变化不等同于实际企业参数标定。逐案例、费用分解、全部比较区间和复评分母见 CSV。"]
    (FOLDER / "RESULTS.md").write_text("\n".join(lines)+"\n", encoding="utf8")
    plan = read(FOLDER / "plan.json")
    plan.update(status="COMPLETE", audited_endpoints=729, audited_repricing=648,
                observed_completion_utc=dt.datetime.now(dt.timezone.utc).isoformat())
    (FOLDER / "plan.json").write_text(json.dumps(plan, indent=2), encoding="utf8")
    print(json.dumps(dict(comparisons=summary, replanning=replan_summary), indent=2))


if __name__ == "__main__":
    main()
