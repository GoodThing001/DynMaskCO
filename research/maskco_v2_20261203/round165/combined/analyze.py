"""Replay combination endpoints and select eligible restart recipes within each size."""
import argparse
from collections import defaultdict
from concurrent.futures import ProcessPoolExecutor
import gzip
import json
from pathlib import Path
from statistics import fmean, median
import sys

import numpy as np

HERE = Path(__file__).resolve().parent
sys.path.insert(0, str(HERE))
from run import ARMS, SEEDS

V2 = HERE.parent.parent
sys.path.insert(0, str(V2 / "round163"))
from report import ProjectionTask, write_table

LARGE = ("mixed18", "reuse_mixed18", "reuse_spatial18")


def replay_case(row):
    task = ProjectionTask(row)
    endpoints = []
    counts = dict(accepted_states=0, routes=0, maximum_error_U=0.)
    first = None
    for seed in SEEDS:
        cores = set()
        for arm in ARMS:
            path = HERE / "main01" / f"{row['case']}_{seed}_{arm}.json.gz"
            with gzip.open(path, "rt", encoding="utf-8") as stream:
                record = json.load(stream)
            if any(record[k] != row[k] for k in ("case", "mother", "source", "N")) or record["arm"] != arm:
                raise ValueError("Wrong run identity")
            if record["seed"] != seed or record["cap_s"] != 60 or record["recipe"] != "economic" or len(record["core"]) != 1:
                raise ValueError("Unexpected start, budget, seed or CPU")
            cores.update(record["core"])
            history = record["history"]
            if first is None:
                first = history[0]["routes"]
            if first != history[0]["routes"] or record["restart_history"]:
                raise ValueError(f"Different economic start: {row['case']} {seed} {arm}")
            previous_t, previous_u = 0., -float("inf")
            for e in history:
                score = task.evaluate(e["routes"], audit=True)
                error = abs(score["net_benefit_U"] - e["U"])
                if error > 1e-6 or not previous_t <= e["elapsed_s"] <= 60 or e["U"] <= previous_u:
                    raise ValueError(f"Invalid strict incumbent: {row['case']} {seed} {arm}")
                previous_t, previous_u = e["elapsed_s"], e["U"]
                counts["accepted_states"] += 1
                counts["routes"] += len(e["routes"])
                counts["maximum_error_U"] = max(counts["maximum_error_U"], error)
            u45 = next(e["U"] for e in reversed(history) if e["elapsed_s"] <= 45)
            if u45 != record["snapshots"]["45"] or previous_u != record["snapshots"]["60"] or previous_u != record["terminal_U"]:
                raise ValueError(f"Wrong checkpoint for {row['case']} {seed} {arm}")
            info = record["search"]
            if info["granular_passes"] != info["granular_calls"] or info["repair_calls"] < info["restarts"]:
                raise ValueError("Inconsistent native operation counts")
            expected_large = (info["group_calls"] if arm == "reuse_spatial18" else
                              info["group_calls"] // 4 if arm.endswith("mixed18") else 0)
            if info["large_groups"] != expected_large or (arm == "reuse_spatial18" and info["customers_selected"] != 18 * expected_large):
                raise ValueError("Restart mix differs from registered recipe")
            item = dict(case=row["case"], mother=row["mother"], source=row["source"], N=row["N"], seed=seed,
                        arm=arm, core=record["core"][0], U0=history[0]["U"], U45=u45, U60=previous_u,
                        construct_s=record["construct_s"], wall_s=record["wall_s"], states=len(history),
                        vehicles=score["used_vehicles"], distance_U=score["distance_km"] * row["config"]["money"]["distance_U_per_km"],
                        quality_loss_U=score["quality_loss_value_U"], refrigeration_U=score["refrigeration_cost_U"])
            item.update({k:info[k] for k in ("group_s", "granular_s", "repair_s", "group_calls", "granular_calls", "repair_calls",
                                             "customers_selected", "large_groups", "restarts", "granular_moves", "granular_queries", "restart_prices")})
            endpoints.append(item)
        if len(cores) != 1:
            raise ValueError(f"Within-seed hardware differs for {row['case']} {seed}")
    return endpoints, counts


def collect(sizes):
    folder = HERE / "main01"
    panel = json.loads((V2 / "external_scale01/panel.json").read_text(encoding="utf-8"))
    entries, counts = [], defaultdict(int)
    for size in sizes:
        cases = [r for r in panel if r["N"] == size]
        if len(list(folder.glob(f"*_p{size}_*.json.gz"))) != len(cases) * len(ARMS) * len(SEEDS):
            raise ValueError(f"Missing combined endpoints at {size}")
        audit_file = folder / f"strict_replay_{size}.json"
        if audit_file.exists():
            replayed = json.loads(audit_file.read_text())
        else:
            with ProcessPoolExecutor(max_workers=3) as pool:
                replayed = []
                for rows, audit in pool.map(replay_case, cases):
                    replayed.append((rows, audit))
                    print("replayed", rows[0]["case"], flush=True)
            audit_file.write_text(json.dumps(replayed), encoding="utf-8")
        for rows, audit in replayed:
            entries.extend(rows)
            for k, v in audit.items():
                counts[k] = max(counts[k], v) if k == "maximum_error_U" else counts[k] + v
    counts["endpoints"] = len(entries)
    return entries, counts


def summarize(rows):
    effects, by_mother = [], []
    contrasts = [(a, b, {a:1., b:-1.}) for i, a in enumerate(ARMS) for b in ARMS[:i]]
    contrasts.append(("kernel_restart_interaction", "additive", {"reuse_mixed18":1., "reuse":-1., "mixed18":-1., "economic":1.}))
    for n in sorted({r["N"] for r in rows}):
        blocks = defaultdict(dict)
        for r in rows:
            if r["N"] == n:
                blocks[r["source"], r["mother"], r["seed"]][r["arm"]] = r
        for candidate, reference, terms in contrasts:
            for t in (45, 60):
                pairs = defaultdict(list)
                for (source, mother, _), arms in blocks.items():
                    pairs[source, mother].append(sum(coeff * arms[a][f"U{t}"] for a, coeff in terms.items()))
                ds = {k:fmean(v) for k, v in pairs.items()}
                for (source, mother), delta in ds.items():
                    by_mother.append(dict(N=n, seconds=t, candidate=candidate, reference=reference,
                                          source=source, mother=mother, delta_U=delta))
                for source in ("all", "GH", "XLTW"):
                    chosen = ("GH", "XLTW") if source == "all" else (source,)
                    values = [v for (name, _), v in ds.items() if name in chosen]
                    rng = np.random.default_rng(74033)
                    draws = np.zeros(10000)
                    for data in chosen:
                        v = [x for (name, _), x in ds.items() if name == data]
                        draws += rng.choice(v, size=(len(draws), len(v))).mean(axis=1) / len(chosen)
                    lo, hi = np.percentile(draws, [2.5, 97.5])
                    effects.append(dict(N=n, seconds=t, candidate=candidate, reference=reference, source=source,
                                        delta_U=fmean(values), median_U=median(values), lo_U=lo, hi_U=hi,
                                        positive_mothers=sum(v > 0. for v in values),
                                        wins=sum(v > .01 for v in values), ties=sum(abs(v) <= .01 for v in values),
                                        losses=sum(v < -.01 for v in values)))
    return effects, by_mother


def choose(effects):
    decisions = []
    for n in sorted({r["N"] for r in effects}):
        candidates = []
        for arm in LARGE:
            values = {r["source"]:r for r in effects if r["N"] == n and r["seconds"] == 60
                      and r["candidate"] == arm and r["reference"] == "reuse"}
            lower = min(values["GH"]["delta_U"], values["XLTW"]["delta_U"])
            candidates.append(dict(arm=arm, GH_U=values["GH"]["delta_U"], XLTW_U=values["XLTW"]["delta_U"],
                                   weaker_source_U=lower, all_U=values["all"]["delta_U"], wins=values["all"]["positive_mothers"],
                                   eligible=lower > 0 and values["all"]["positive_mothers"] >= 5))
        eligible = [r for r in candidates if r["eligible"]]
        selected = max(eligible, key=lambda r:(r["weaker_source_U"], r["all_U"]))["arm"] if eligible else None
        decisions.append(dict(N=n, selected=selected, candidates=candidates))
    return decisions


def method_costs(rows):
    output = []
    for n in sorted({r["N"] for r in rows}):
        for arm in ARMS:
            group = [r for r in rows if r["N"] == n and r["arm"] == arm]
            def total(key):
                return sum(r[key] for r in group)
            result = dict(N=n, arm=arm, U45=fmean(r["U45"] for r in group), U60=fmean(r["U60"] for r in group),
                          accepted_moves=fmean(r["granular_moves"] for r in group), restarts=fmean(r["restarts"] for r in group),
                          selected_per_restart=total("customers_selected") / total("group_calls"))
            for component in ("group", "granular", "repair"):
                result[f"{component}_calls_avg"] = total(f"{component}_calls") / len(group)
                result[f"{component}_s_avg"] = total(f"{component}_s") / len(group)
                result[f"{component}_ms_per_call"] = 1000 * total(f"{component}_s") / total(f"{component}_calls")
            result.update(granular_us_per_query=1e6 * total("granular_s") / total("granular_queries"),
                          repair_us_per_reported_price=1e6 * total("repair_s") / total("restart_prices"))
            output.append(result)
    return output


def economic_effects(rows):
    by_key = {(r["case"], r["seed"], r["arm"]):r for r in rows}
    output = []
    for n in sorted({r["N"] for r in rows}):
        for arm in ("reuse", *LARGE):
            for ref in (("economic",) if arm == "reuse" else ("economic", "reuse")):
                for source in ("all", "GH", "XLTW"):
                    chosen = [r for r in rows if r["arm"] == arm and r["N"] == n and (source == "all" or r["source"] == source)]
                    def difference(k):
                        return fmean(r[k] - by_key[r["case"], r["seed"], ref][k] for r in chosen)
                    record = dict(N=n, source=source, candidate=arm, reference=ref, quality_U=-difference("quality_loss_U"),
                                  distance_U=-difference("distance_U"), refrigeration_U=-difference("refrigeration_U"),
                                  extra_vehicles=difference("vehicles"), delta_U=difference("U60"))
                    if abs(record["quality_U"] + record["distance_U"] + record["refrigeration_U"] - record["delta_U"]) > 1e-6:
                        raise ValueError("Objective components do not sum to the 60-second effect")
                    output.append(record)
    return output


def seed_effects(rows):
    records = {(r["case"], r["seed"], r["arm"]):r for r in rows}
    output = []
    for n in sorted({r["N"] for r in rows}):
        for seed in SEEDS:
            for arm in LARGE:
                chosen = [r for r in rows if r["N"] == n and r["seed"] == seed and r["arm"] == arm]
                diffs = [r["U60"] - records[r["case"], seed, "reuse"]["U60"] for r in chosen]
                output.append(dict(N=n, seed=seed, arm=arm, reference="reuse", delta_U=fmean(diffs),
                                   positive_mothers=sum(d > 0 for d in diffs)))
    return output


def main():
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument("--size", type=int, choices=(500, 1000))
    args = parser.parse_args()
    rows, audit = collect([args.size] if args.size else [500, 1000])
    effects, by_mother = summarize(rows)
    decisions = choose(effects)
    costs = method_costs(rows)
    economics = economic_effects(rows)
    folder = HERE / "main01"
    if args.size:
        (folder / f"decision_{args.size}.json").write_text(json.dumps(decisions[0], indent=2), encoding="utf-8")
        print(json.dumps(decisions), flush=True)
        return
    for filename, table in (("endpoints", rows), ("effects", effects), ("mother_effects", by_mother),
                            ("costs", costs), ("components", economics), ("seed_effects", seed_effects(rows))):
        write_table(folder / f"{filename}.csv", table)
    (folder / "selection.json").write_text(json.dumps(decisions, indent=2), encoding="utf-8")
    (folder / "independent_audit.json").write_text(json.dumps(audit, indent=2), encoding="utf-8")
    lines = ["# 经济重启与严格定价复用的组合结果", "",
             "八个开放母例跨 GH、XLTW 两个来源，每例两个新种子。各臂从相同经济初解起步，配对使用同一物理核的 60 秒。", "",
             "| 规模 | 大组配方 | 相对复用原重启 ΔU | GH / XLTW ΔU | 改善母例 | 进入新母例复验 |",
             "|---:|---|---:|---:|---:|---|"]
    for d in decisions:
        for c in d["candidates"]:
            outcome = "选用" if d["selected"] == c["arm"] else ("通过开发准入" if c["eligible"] else "未通过")
            lines.append(f"| {d['N']} | {c['arm']} | {c['all_U']:+,.2f} | {c['GH_U']:+,.2f} / {c['XLTW_U']:+,.2f} | "
                         f"{c['wins']}/8 | {outcome} |")
    lines += ["", "## 同预算效果和实付开销", "",
              "| 客户 | 配方 | 45 秒 U | 60 秒 U | 平均成功重启 | 选组 ms/次 | 粒度搜索 ms/次 | 严格重插 ms/次 |",
              "|---:|---|---:|---:|---:|---:|---:|---:|"]
    for r in costs:
        lines.append(f"| {r['N']} | {r['arm']} | {r['U45']:,.2f} | {r['U60']:,.2f} | {r['restarts']:,.1f} | "
                     f"{r['group_ms_per_call']:.3f} | {r['granular_ms_per_call']:.3f} | {r['repair_ms_per_call']:.3f} |")
    lines += ["", "每次耗时为该算子累计墙钟除以调用总数。粒度搜索和严格重插统计原生内核调用。"
              "Python 删除、车队打包和整车队评价计入 60 秒总预算。", "",
              "mixed18 每四次重启使用一次路线组，spatial18 每次都使用空间大组。二者的直接差额同时覆盖大组频率和选组结构。"
              "下表的交互项等于复用内核时 mixed18 的增益减去原内核时 mixed18 的增益。", "",
              "| 客户 | 45 秒交互 U | 60 秒交互 U | 60 秒分层母例 95% 描述区间 U |",
              "|---:|---:|---:|---:|"]
    for n in (500, 1000):
        lookup = {r["seconds"]:r for r in effects if r["candidate"] == "kernel_restart_interaction" and r["source"] == "all" and r["N"] == n}
        a, b = lookup[45], lookup[60]
        lines.append(f"| {n} | {a['delta_U']:+,.2f} | {b['delta_U']:+,.2f} | [{b['lo_U']:+,.2f}, {b['hi_U']:+,.2f}] |")
    if any(d["selected"] for d in decisions):
        lines += ["", "## 选中配方的效益来源", "", "以相同规模的复用原重启为对照，正值表示节省成本或减少品质折损。", "",
                  "| 客户 | 选中配方 | 品质折损差 U | 距离成本差 U | 制冷成本差 U | 车数差 |", "|---:|---|---:|---:|---:|---:|"]
        for d in decisions:
            if d["selected"]:
                r = next(r for r in economics if r["source"] == "all" and r["candidate"] == d["selected"] and r["N"] == d["N"] and r["reference"] == "reuse")
                lines.append(f"| {d['N']} | {d['selected']} | {r['quality_U']:+,.2f} | {r['distance_U']:+,.2f} | "
                             f"{r['refrigeration_U']:+,.2f} | {r['extra_vehicles']:+.2f} |")
    lines += ["", f"共 {audit['endpoints']} 个端点、{audit['accepted_states']:,} 个接受状态、{audit['routes']:,} 条路线"
              f"通过本机独立复算，最大目标差 {audit['maximum_error_U']:g} U。各方法按同样方式记录算子耗时。", "",
              "[预登记](PROTOCOL.md) · [决策](main01/selection.json) · [逐母例差值](main01/mother_effects.csv) · "
              "[各时间点和来源](main01/effects.csv) · [调用与实付耗时](main01/costs.csv) · [原始端点](main01/)"]
    (HERE / "RESULTS.md").write_text("\n".join(lines) + "\n", encoding="utf-8")
    print(json.dumps(decisions), flush=True)


if __name__ == "__main__":
    main()
