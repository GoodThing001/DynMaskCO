"""Audit relaxed fleets against both vehicle loading limits on the original orders."""
import gzip
import json

import pandas as pd

from data import HERE, PAYLOAD_KG, VOLUME_M3
from report import AuditDay


def analyze():
    rows = []
    valid_states = 0
    max_error = 0.
    for day in range(1, 10):
        audit = AuditDay(day, float("inf"), float("inf"))
        for condition in ("both", "relax_kg", "relax_m3"):
            path = HERE / "capacity01" / f"d{day}_{condition}.json.gz"
            with gzip.open(path, "rt", encoding="utf-8") as handle:
                run = json.load(handle)
            if (run["day"], run["loading"], run["seed"], run["traffic"], run["K"], run["budget_s"]) != (
                    day, condition, 74204, "mostlikely", 6, 60):
                raise ValueError(f"Unexpected run identity in {path}")
            kg_cap = audit.kg.sum() if condition == "relax_kg" else PAYLOAD_KG
            m3_cap = audit.vol.sum() if condition == "relax_m3" else VOLUME_M3
            end = dict(eligible=False, both_feasible=False)
            best_u, previous_time = -float("inf"), 0.
            for event in run["history"]:
                fleet = audit.fleet("mostlikely", 6, event["routes"])
                if (not fleet["complete"] or fleet["max_kg"] > kg_cap + 1e-7 or fleet["max_m3"] > m3_cap + 1e-7
                        or not previous_time <= event["elapsed_s"] <= 60 or event["U"] <= best_u):
                    raise ValueError(f"Invalid state in {path}")
                discrepancy = abs(fleet["U"] - event["U"])
                if discrepancy > 1e-6:
                    raise ValueError(f"Objective disagreement in {path}")
                max_error = max(max_error, discrepancy)
                valid_states += 1
                previous_time, best_u = event["elapsed_s"], event["U"]
            if run["history"]:
                routes = run["history"][-1]["routes"]
                kg = [sum(audit.kg[i] for i in route) for route in routes]
                vol = [sum(audit.vol[i] for i in route) for route in routes]
                overweight = sum(k > PAYLOAD_KG + 1e-7 for k in kg)
                overvolume = sum(v > VOLUME_M3 + 1e-7 for v in vol)
                end = dict(eligible=True, both_feasible=not (overweight or overvolume), U=fleet["U"],
                           vehicles=len(routes), max_kg=max(kg), max_m3=max(vol), overweight=overweight,
                           overvolume=overvolume, kg_excess=max(0., max(kg) - PAYLOAD_KG),
                           m3_excess=max(0., max(vol) - VOLUME_M3))
            rows.append(dict(day=day, condition=condition, cpu=run["cpu"], order=run["order"], **end))
    all_rows = pd.DataFrame(rows)
    for _, group in all_rows.groupby("day"):
        if group.cpu.nunique() != 1 or set(group.order) != {0, 1, 2}:
            raise ValueError("Conditions were not run in one ordered block on the same CPU")
    refs = all_rows[all_rows.condition == "both"].set_index("day")
    all_rows["delta_U_if_loadable"] = [
        row.U - refs.at[row.day, "U"] if row.both_feasible and refs.at[row.day, "both_feasible"] else None
        for row in all_rows.itertuples()]
    all_rows.to_csv(HERE / "capacity_endpoints.csv", index=False)
    summary = all_rows.groupby("condition", sort=False).agg(
        runs=("day","size"), own_feasible=("eligible","sum"), both_feasible=("both_feasible","sum"),
        overweight_routes=("overweight","sum"), overvolume_routes=("overvolume","sum"),
        largest_kg_excess=("kg_excess","max"), largest_m3_excess=("m3_excess","max"),
        paired_days=("delta_U_if_loadable","count"), loadable_delta_U=("delta_U_if_loadable","mean"))
    summary.to_csv(HERE / "capacity_effects.csv")
    labels = {"both":"双约束", "relax_kg":"放宽载重", "relax_m3":"放宽容积"}
    lines = ["# 实际装载维度的单项消融", "",
             "同一配送日在典型交通、六车上限下分别运行完整 V2、只放宽载重、只放宽容积，每个条件 60 秒。"
             "放宽的维度取该日订单总量，使所有客户子集均能满足该维度。按原始订单重新累加各车公斤、立方米，并按同一时间与品质要求逐站重算。"
             "实车规格统一按 745 kg、3.65 m³ 判断。[登记与数据来源](CAPACITY.md)", "",
             "| 条件 | 本条件可行/9 | 两项均可装车/9 | 超载路线 | 超容路线 | 最大超载 kg | 最大超容 m³ | 共同可装日 | 对双约束 ΔU |",
             "|---|---:|---:|---:|---:|---:|---:|---:|---:|"]
    for cond, r in summary.iterrows():
        delta = f"{r.loadable_delta_U:+.2f}" if pd.notna(r.loadable_delta_U) else "—"
        lines.append(f"| {labels[cond]} | {r.own_feasible:.0f} | {r.both_feasible:.0f} | {r.overweight_routes:.0f} | "
                     f"{r.overvolume_routes:.0f} | {r.largest_kg_excess:.2f} | {r.largest_m3_excess:.3f} | {r.paired_days:.0f} | {delta} |")
    lines += ["", "ΔU 只在该条件和双约束基准都能按车型装载的日内求差，再按日平均。某天放宽后仍能装车，说明该次求得的路线满足两项约束。"
              "其他路线或车型的装载结果取决于实际货物分配。", "",
              f"27 个端点共复算 {valid_states:,} 个接受状态；最大净效益差 {max_error:.3g} U。"
              "[逐日路线装载和差额](capacity_endpoints.csv) · [各条件汇总](capacity_effects.csv) · [原始轨迹](capacity01/)"]
    (HERE / "CAPACITY_RESULTS.md").write_text("\n".join(lines) + "\n", encoding="utf-8")
    print(summary, valid_states, max_error)


if __name__ == "__main__":
    analyze()
