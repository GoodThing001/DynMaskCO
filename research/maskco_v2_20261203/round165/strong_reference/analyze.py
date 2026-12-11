"""Locally replay the paired fleets, walks and all reported wall-clock endpoints."""
from collections import defaultdict
import argparse
from concurrent.futures import ProcessPoolExecutor
import csv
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


def audit_case(args):
    row, folder = args
    output = []
    task = ProjectionTask(row)
    metrics = dict(states=0, routes=0, walk_states=0, restart_states=0, maximum_error_U=0.)
    gate = json.loads((folder / f"{row['case']}.qualification.json").read_text())
    if [r["regret"] for r in gate["paired"]] != [False, True] or not all(r["routes_match"] for r in gate["paired"]):
        raise ValueError(f"Unverified strict cache for {row['case']}")
    for seed in SEEDS:
        cores = set()
        for arm in ARMS:
            with gzip.open(folder / f"{row['case']}_{seed}_{arm}.json.gz", "rt", encoding="utf-8") as fp:
                record = json.load(fp)
            if record["cap_s"] != 60 or any(record[k] != row[k] for k in ("case", "N", "mother", "source")):
                raise ValueError("Wrong input or clock")
            if record["seed"] != seed or record["arm"] != arm or len(record["core"]) != 1:
                raise ValueError("Wrong solver, seed or CPU")
            cores.update(record["core"])
            history, walk = record["history"], record.get("alns_walk", [])
            restart = record.get("restart_history", [])
            if arm == "cached_ALNS":
                if not walk or not record["search"]["cached_prices"] or history[0]["routes"] != row["initial_routes"]:
                    raise ValueError(f"Invalid cached ALNS execution for {row['case']}")
            if bool(restart) != (arm == "economic_candidate" and row["N"] == 100):
                raise ValueError(f"Wrong dual-start recipe for {row['case']}")
            if restart and (restart[0]["routes"] != row["initial_routes"] or restart[0]["elapsed_s"] < 29.95):
                raise ValueError(f"Wrong second initializer for {row['case']}")
            for track, events, monotone in (("states", history, True), ("walk_states", walk, False),
                                            ("restart_states", restart, True)):
                last_t, last_u = 0., -float("inf")
                for event in events:
                    score = task.evaluate(event["routes"], audit=True)
                    error = abs(score["net_benefit_U"] - event["U"])
                    if error > 1e-6 or not last_t <= event["elapsed_s"] <= 60 or (monotone and event["U"] <= last_u):
                        raise ValueError(f"Invalid {track} for {row['case']}, {arm}, {seed}")
                    last_t, last_u = event["elapsed_s"], event["U"]
                    metrics[track] += 1
                    metrics["routes"] += len(event["routes"])
                    metrics["maximum_error_U"] = max(error, metrics["maximum_error_U"])
            u45, u60 = [next(e["U"] for e in reversed(history) if e["elapsed_s"] <= t) for t in (45, 60)]
            if record["snapshots"]["45"] != u45 or record["snapshots"]["60"] != u60 or record["terminal_U"] != u60:
                raise ValueError(f"Reported endpoint differs for {row['case']}, {arm}, {seed}")
            end = task.evaluate(history[-1]["routes"], audit=True)
            for key in ("quality_loss_value_U", "refrigeration_cost_U", "distance_km", "used_vehicles"):
                if abs(end[key] - record["terminal_score"][key]) > 1e-6:
                    raise ValueError(f"Invalid terminal component {key}")
            output.append(dict(case=row["case"], source=row["source"], mother=row["mother"], N=row["N"], seed=seed,
                               arm=arm, core=record["core"][0], construct_s=record["construct_s"], wall_s=record["wall_s"],
                               U_init=history[0]["U"], U45=u45, U60=u60, quality_loss_U=end["quality_loss_value_U"],
                               refrigeration_U=end["refrigeration_cost_U"], vehicles=end["used_vehicles"],
                               distance_U=end["distance_km"] * row["config"]["money"]["distance_U_per_km"],
                               cache_calls=record["search"].get("cached_repair_calls"),
                               cache_prices=record["search"].get("cached_prices"), states=len(history), walk_states=len(walk)))
        if len(cores) != 1:
            raise ValueError(f"CPU block not paired: {row['case']}, {seed}")
    return output, metrics


def summarize(records):
    blocks = defaultdict(dict)
    for row in records:
        blocks[row["case"], row["seed"]][row["arm"]] = row
    detailed, effects = [], []
    for n in sorted({r["N"] for r in records}):
        rng = np.random.default_rng(73867)
        for t in (45, 60):
            paired = defaultdict(list)
            for arms in blocks.values():
                a, b = (arms[k] for k in ARMS)
                if a["N"] == n:
                    paired[a["source"], a["mother"]].append(a[f"U{t}"] - b[f"U{t}"])
            dd = {k: fmean(v) for k, v in paired.items()}
            for (source, mother), delta in dd.items():
                detailed.append(dict(N=n, seconds=t, source=source, mother=mother, candidate_minus_cached_U=delta))
            for source in ("all", "GH", "XLTW"):
                sources = ("GH", "XLTW") if source == "all" else (source,)
                ds = [v for (s, _), v in dd.items() if s in sources]
                draws = np.zeros(10000)
                for s in sources:
                    v = [delta for (dataset, _), delta in dd.items() if dataset == s]
                    draws += rng.choice(v, size=(len(draws), len(v))).mean(axis=1) / len(sources)
                lo, hi = np.percentile(draws, [2.5, 97.5])
                subset = [r for r in records if r["N"] == n and r["source"] in sources]
                av = {a:fmean(r[f"U{t}"] for r in subset if r["arm"] == a) for a in ARMS}
                ref_loss = fmean(r["U60"] + r["quality_loss_U"] + r["refrigeration_U"] + r["distance_U"] - r[f"U{t}"]
                                 for r in subset if r["arm"] == ARMS[1])
                effects.append(dict(N=n, seconds=t, source=source, candidate_U=av[ARMS[0]], cached_ALNS_U=av[ARMS[1]],
                                    delta_U=fmean(ds), median_U=median(ds), lo_U=lo, hi_U=hi, mothers=len(ds),
                                    percent_of_reference_net=100 * fmean(ds) / av[ARMS[1]],
                                    percent_of_reference_loss_saved=100 * fmean(ds) / ref_loss,
                                    wins=sum(v > .01 for v in ds), ties=sum(abs(v) <= .01 for v in ds),
                                    losses=sum(v < -.01 for v in ds)))
    return detailed, effects


def components(records):
    by_arm = {(r["case"], r["seed"], r["arm"]): r for r in records}
    rows = []
    for n in sorted({r["N"] for r in records}):
        for source in ("all", "GH", "XLTW"):
            candidates = [r for r in records if r["N"] == n and (source == "all" or source == r["source"]) and r["arm"] == ARMS[0]]
            pairs = [(a, by_arm[a["case"], a["seed"], ARMS[1]]) for a in candidates]
            def delta(field):
                return fmean(a[field] - b[field] for a, b in pairs)
            row = dict(N=n, source=source, quality_U=-delta("quality_loss_U"), distance_U=-delta("distance_U"),
                       refrigeration_U=-delta("refrigeration_U"), extra_vehicles=delta("vehicles"), delta_U=delta("U60"),
                       candidate_tail_U=fmean(a["U60"] - a["U45"] for a, b in pairs),
                       cached_tail_U=fmean(b["U60"] - b["U45"] for a, b in pairs))
            if abs(sum(row[k] for k in ("quality_U", "distance_U", "refrigeration_U")) - row["delta_U"]) > 1e-6:
                raise ValueError(f"Wrong objective accounting at {n}, {source}")
            rows.append(row)
    return rows


def historical_differences(records):
    with (V2 / "round163/candidate01/endpoints.csv").open(encoding="utf-8", newline="") as stream:
        previous = {(r["case"], int(r["seed"]), r["arm"]):float(r["U60"]) for r in csv.DictReader(stream)}
    rows = []
    for size in sorted({r["N"] for r in records}):
        for arm in ARMS:
            subset = [r for r in records if r["N"] == size and r["arm"] == arm]
            for reference in ("ALNS+", "v1", "current_v2", "economic_candidate"):
                per_mother = defaultdict(list)
                for r in subset:
                    per_mother[r["mother"]].append(r["U60"] - previous[r["case"], r["seed"], reference])
                ds = list(map(fmean, per_mother.values()))
                rows.append(dict(N=size, arm=arm, reference=reference, reference_batch="round163/candidate01",
                                 delta_U=fmean(ds), wins=sum(x > .01 for x in ds), ties=sum(abs(x) <= .01 for x in ds),
                                 losses=sum(x < -.01 for x in ds)))
    return rows


def main():
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument("--size", type=int, choices=(100, 500, 1000))
    args = parser.parse_args()
    folder = HERE / "main01"
    panel = json.loads((V2 / "external_scale01/panel.json").read_text(encoding="utf-8"))
    rows, counts = [], defaultdict(int)
    sizes = [args.size] if args.size else [100, 500, 1000]
    for size in sizes:
        cases = [r for r in panel if r["N"] == size]
        if len(list(folder.glob(f"*_p{size}_*.json.gz"))) != len(cases) * len(ARMS) * len(SEEDS):
            raise ValueError(f"Incomplete raw endpoint matrix for {size}")
        audit_file = folder / f"strict_replay_{size}.json"
        if audit_file.exists():
            replayed = json.loads(audit_file.read_text())
        else:
            with ProcessPoolExecutor(max_workers=3) as pool:
                replayed = []
                for entries, audit in pool.map(audit_case, ((r, folder) for r in cases)):
                    replayed.append((entries, audit))
                    print("replayed", entries[0]["case"], flush=True)
            audit_file.write_text(json.dumps(replayed), encoding="utf-8")
        for entries, audit in replayed:
            rows.extend(entries)
            for key, value in audit.items():
                if key == "maximum_error_U":
                    counts[key] = max(counts[key], value)
                else:
                    counts[key] += value
        counts["matched_repairs"] += 2 * len(cases)
    counts["endpoints"] = len(rows)
    details, effects = summarize(rows)
    if args.size:
        print(json.dumps(dict(counts=counts, effects=[r for r in effects if r["source"] == "all"])), flush=True)
        return
    cost_parts = components(rows)
    old = historical_differences(rows)
    write_table(folder / "endpoints.csv", rows)
    write_table(folder / "effects.csv", effects)
    write_table(folder / "mother_effects.csv", details)
    write_table(folder / "components.csv", cost_parts)
    write_table(folder / "historical_references.csv", old)
    (folder / "independent_audit.json").write_text(json.dumps(counts, indent=2), encoding="utf-8")
    lines = ["# 当前经济候选与严格缓存 ALNS", "",
             "八个开放母例、两个配对种子和单核 60 秒预算。候选与对照从原始实例分别构造严格可行车队。", "",
             "| 客户 | 时间 s | 经济候选 U | 缓存 ALNS U | 配对差 U | GH / XLTW 差 U | 母例胜/平/负 | 95% 描述区间 U |",
             "|---:|---:|---:|---:|---:|---:|---:|---:|"]
    for r in effects:
        if r["source"] == "all":
            sources = [g["delta_U"] for g in effects if g["N"] == r["N"] and g["seconds"] == r["seconds"] and g["source"] != "all"]
            lines.append(f"| {r['N']} | {r['seconds']} | {r['candidate_U']:,.2f} | {r['cached_ALNS_U']:,.2f} | "
                         f"{r['delta_U']:+,.2f} | {sources[0]:+,.2f} / {sources[1]:+,.2f} | "
                         f"{r['wins']}/{r['ties']}/{r['losses']} | [{r['lo_U']:+,.2f}, {r['hi_U']:+,.2f}] |")
    lines += ["", "## 与严格缓存 ALNS 的 60 秒差距构成", "", "正值表示经济候选降低了该项损失或成本。末段增益是各自 60 秒减去 45 秒净效益。", "",
              "| 规模 | 品质折损差 U | 距离成本差 U | 制冷成本差 U | 车辆数差 | 候选末段增益 U | 加强对照末段增益 U |",
              "|---:|---:|---:|---:|---:|---:|---:|"]
    for r in cost_parts:
        if r["source"] == "all":
            lines.append(f"| {r['N']} | {r['quality_U']:+,.2f} | {r['distance_U']:+,.2f} | {r['refrigeration_U']:+,.2f} | "
                         f"{r['extra_vehicles']:+.2f} | {r['candidate_tail_U']:+,.2f} | {r['cached_tail_U']:+,.2f} |")
    lines += ["", "## 历史版本定位", "",
              "两臂各自相对第 163 轮已存同母例、同种子端点的差额用于标明版本位置。这些对照来自另一批 60 秒运行。", "",
              "| 规模 | 本轮方法 | 对冻结 V1 ΔU | 对原生 V2 ΔU | 对登记 ALNS+ ΔU |",
              "|---:|---|---:|---:|---:|"]
    for n in (100, 500, 1000):
        for arm, label in zip(ARMS, ("经济候选", "严格缓存 ALNS")):
            diff = {r["reference"]: r["delta_U"] for r in old if r["N"] == n and r["arm"] == arm}
            lines.append(f"| {n} | {label} | {diff['v1']:+,.2f} | {diff['current_v2']:+,.2f} | {diff['ALNS+']:+,.2f} |")
    lines += ["", f"{counts['matched_repairs']} 对同父解贪心与 regret2 的缓存输出与原方法逐路线一致。"
              f"本机独立复算 {counts['endpoints']} 个端点、{counts['states']:,} 个最优状态、"
              f"{counts['walk_states']:,} 个 ALNS 接受游走状态、{counts['restart_states']:,} 个百客第二开局状态，"
              f"合计 {counts['routes']:,} 条路线，最大目标偏差 {counts['maximum_error_U']:.3g} U。", "",
              "计算配对差时先平均同母例的两种子，随后按母例等权。按 GH 和 XLTW 分层有放回抽取母例得到 95% 描述区间。"
              "八个母例均已用于开发，缓存 ALNS 为本项目面向相同冷链目标强化的参考实现。", "",
              "[实验协议](PROTOCOL.md) · [逐端点](main01/endpoints.csv) · [逐母例差](main01/mother_effects.csv) · "
              "[严格复算](main01/independent_audit.json)"]
    (HERE / "RESULTS.md").write_text("\n".join(lines) + "\n", encoding="utf-8")
    for r in effects:
        if r["source"] == "all" and r["seconds"] == 60:
            print(r, flush=True)


if __name__ == "__main__":
    main()
