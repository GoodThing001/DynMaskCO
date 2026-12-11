"""Re-evaluate all P0-1 endpoints and report mother-level paired contrasts."""
from argparse import ArgumentParser
from collections import Counter, defaultdict
import csv
import json
from statistics import mean, median

import numpy as np
from scipy.stats import wilcoxon

from campaign import HERE, ROOT, WEIGHTS, full_score, read, runtime, search_utility

KEYS = ("net_benefit_U", "equivalent_loss_cost_U", "quality_loss_value_U", "refrigeration_cost_U",
        "transport_cost_U", "distance_km", "used_vehicles", "minimum_quality")
NAMES = dict(A_FULL="完整目标", B_NO_SPOILAGE="去货损计价",
             C_NO_COOLING="去制冷计价", D_DISTANCE="仅里程计价")


def table(path, records):
    with path.open("w", newline="", encoding="utf-8-sig") as handle:
        writer = csv.DictWriter(handle, fieldnames=list(records[0]))
        writer.writeheader()
        writer.writerows(records)


def manifest():
    with (HERE.parent/"运行登记.csv").open(encoding="utf-8-sig", newline="") as f:
        return {x["cell_id"]: x for x in csv.DictReader(f) if x["experiment"] == "P0-1" and x["role"] == "NEW"}


def audit(folder):
    planned = manifest()
    results = [read(path) for path in sorted((folder/"cells").glob("*.json.gz"))]
    if (folder/"exit").read_text().strip() != "0" or len(planned) != 456 or len(results) != 456:
        raise ValueError("Formal endpoint matrix did not complete")
    if len({x["cell_id"] for x in results}) != 456 or {x["cell_id"] for x in results} != set(planned):
        raise ValueError("Endpoint identity mismatches the registered matrix")
    source = {r["case"]: r for r in read(ROOT/"all_panels_20261210/panel.json")}
    by_case = defaultdict(list)
    for row in results:
        by_case[row["case"]].append(row)
    trial, _, task_type, _ = runtime()
    endpoints = []
    paired = defaultdict(dict)
    for case, rows in sorted(by_case.items()):
        task = task_type(source[case])
        parent = read(folder/"parents"/f"{case}.json.gz")
        entry = full_score(task, parent["routes"])
        for row in rows:
            cell = planned[row["cell_id"]]
            arm = row["arm"]
            if (row["seed"] != int(cell["seed"]) or arm != cell["arm"] or row["order"] != int(cell["order_in_block"])
                    or row["cap_s"] != 60 or row["charged_construction_s"] != parent["construction_s"]):
                raise ValueError(f"Endpoint execution differs from plan: {row['cell_id']}")
            if abs(row["initial_U"]-entry["net_benefit_U"]) > 1e-6 or abs(
                    row["initial_search_U"]-search_utility(entry, arm)) > 1e-6:
                raise ValueError(f"Shared parent mismatch: {case}")
            score = full_score(task, row["routes"])
            if any(abs(score[k]-row["terminal"][k]) > 1e-6 for k in KEYS) or abs(
                    row["terminal_search_U"]-search_utility(score, arm)) > 1e-6:
                raise ValueError(f"Independent result mismatch: {row['cell_id']}")
            if not 0 < row["charged_construction_s"] <= row["last_s"] <= 60:
                raise ValueError(f"Outside registered search budget: {row['cell_id']}")
            trace = row["history"]
            if (trace[-1]["elapsed_s"] != row["last_s"] or
                any(not (a["elapsed_s"] <= b["elapsed_s"] <= 60 and a["U"] < b["U"])
                    for a, b in zip(trace,trace[1:]))):
                raise ValueError(f"Invalid incumbent trace: {row['cell_id']}")
            published = {k: row[k] for k in ("case", "mother", "N", "seed", "arm", "cpu", "order", "status",
                                              "charged_construction_s", "search_s", "audit_s", "initial_U",
                                              "initial_search_U", "last_s", "terminal_search_U")}
            published.update({k: score[k] for k in KEYS})
            published.update(local_calls=row["search"]["local_calls"], restart_calls=row["search"]["repair_calls"])
            endpoints.append(published)
            paired[row["case"],row["seed"]][arm] = published
    if len(by_case) != 38 or len(paired) != 114 or any(
            set(cells) != set(WEIGHTS) or len({x["cpu"] for x in cells.values()}) != 1
            for cells in paired.values()):
        raise ValueError("Insufficient complete same-core pair blocks")
    return endpoints, paired


def bootstrap(diff, mothers, n, rng):
    m = np.asarray([int(x.rsplit("-n", 1)[1]) for x in mothers])
    strata = (m < 5000, (m >= 5000) & (m < 7000), m >= 7000) if n == 500 else (m >= 0,)
    boot = np.zeros(10000)
    for keep in strata:
        values = np.asarray(diff)[keep]
        samples = rng.choice(values, size=(len(boot), len(values)), replace=True)
        boot += samples.sum(axis=1)
    return map(float, np.quantile(boot/len(diff), [.025,.975]))


def aggregate(records, pairs):
    mother = defaultdict(list)
    for row in records:
        mother[row["N"],row["mother"],row["arm"]].append(row)
    groups = [{**dict(N=n,mother=name,arm=arm,n_seeds=len(rows)),
                **{k:mean(r[k] for r in rows) for k in KEYS}}
              for (n,name,arm), rows in sorted(mother.items())]
    means, comparisons = [], []
    rng = np.random.default_rng(75201)
    for n in (500,1000):
        for arm in WEIGHTS:
            block = [r for r in groups if (r["N"],r["arm"]) == (n,arm)]
            means.append(dict(N=n,arm=arm,mothers=len(block),feasible=3*len(block),trials=3*len(block),
                              **{k:mean(r[k] for r in block) for k in KEYS}))
        by_arm = {(r["mother"],r["arm"]):r for r in groups if r["N"] == n}
        mothers = sorted({r["mother"] for r in groups if r["N"] == n})
        for arm in list(WEIGHTS)[1:]:
            total = np.array([by_arm[m,"A_FULL"]["net_benefit_U"]-by_arm[m,arm]["net_benefit_U"] for m in mothers])
            lo,hi = bootstrap(total,mothers,n,rng)
            p = float(wilcoxon(total, method="auto").pvalue) if np.any(total != 0) else 1.
            favors = Counter("win" if d > .01 else "loss" if d < -.01 else "tie" for d in total)
            difference = dict(N=n, against=arm, paired_mothers=len(mothers), delta_U=float(total.mean()),
                              delta_U_median=float(np.median(total)), delta_U_sd=float(total.std(ddof=1)),
                              delta_U_min=float(total.min()), delta_U_max=float(total.max()),
                              low95=lo,high95=hi,wins=favors["win"],ties=favors["tie"],losses=favors["loss"],
                              wilcoxon_p=p)
            difference["economic_loss_saved_pct"] = float(mean(
                100*(by_arm[m,arm]["equivalent_loss_cost_U"]-by_arm[m,"A_FULL"]["equivalent_loss_cost_U"])
                /by_arm[m,arm]["equivalent_loss_cost_U"] for m in mothers))
            for k in ("quality_loss_value_U", "refrigeration_cost_U", "transport_cost_U"):
                difference["saved_"+k] = mean(by_arm[m,arm][k]-by_arm[m,"A_FULL"][k] for m in mothers)
            if abs(difference["delta_U"]-sum(v for k,v in difference.items() if k.startswith("saved_"))) > 1e-6:
                raise ValueError("Paired economic component differences do not balance")
            comparisons.append(difference)
    previous = 0.
    for i,r in enumerate(sorted(comparisons,key=lambda row: row["wilcoxon_p"])):
        previous = max(previous,min(1.,(len(comparisons)-i)*r["wilcoxon_p"]))
        r["holm_p"] = previous
    return groups, means, comparisons


def report(folder, means, comparisons, records):
    lines = [
        "# P0-1 冷链经济目标分项消融", "",
        "冻结 V2 的同一经济初解用于每例三种子和四种目标臂。各臂同机同物理核，每次独立搜索。"
        "共同构造时间按登记扣自 60 秒，每臂按本臂目标选择预算内终解，再用原完整目标和硬约束独立复算。", "",
        "**456 个登记端点全部完成，456 个终解及 38 个共同父解均通过独立严格复算。** "
        "种子为 75101、75102、75103。500 客来自 30 个独立 XLTW 母例，1000 客来自登记的 8 个 XLTW 母例。", "",
        "各项先在母例内平均种子，再按母例等权。成本和净效益均使用原完整评价器，单位 U。差值使用未舍入值计算。", "",
        "| 规模 | 搜索目标臂 | 严格可行 | 净效益 | 货损 | 制冷费 | 里程费 |",
        "|---:|---|---:|---:|---:|---:|---:|",
    ]
    for r in means:
        lines.append(f"| {r['N']} | {NAMES[r['arm']]} | {r['feasible']}/{r['trials']} | "
                     f"{r['net_benefit_U']:,.2f} | {r['quality_loss_value_U']:,.2f} | "
                     f"{r['refrigeration_cost_U']:,.2f} | {r['transport_cost_U']:,.2f} |")
    lines.extend(["", "## 完整目标与简化目标的配对差", "",
        "净效益差为完整目标臂减对照，成本节省为对照减完整目标臂。正的成本差表示完整目标臂成本更低。"
        "95% 区间以母例为单位，500 客保留原三层。六项 Wilcoxon 检验作 Holm 校正。", "",
        "| 规模 | 对照 | 净效益差（95% 区间） | 节省货损 | 节省制冷费 | 节省里程费 | 胜/平/负 |",
        "|---:|---|---:|---:|---:|---:|---:|"])
    for r in comparisons:
        lines.append(f"| {r['N']} | {NAMES[r['against']]} | {r['delta_U']:+,.2f} "
                     f"[{r['low95']:+,.2f}, {r['high95']:+,.2f}] | "
                     f"{r['saved_quality_loss_value_U']:+,.2f} | {r['saved_refrigeration_cost_U']:+,.2f} | "
                     f"{r['saved_transport_cost_U']:+,.2f} | {r['wins']}/{r['ties']}/{r['losses']} |")
    lines.extend(["", "## 经济结果"])
    for n in (500,1000):
        contrast = {r["against"]:r for r in comparisons if r["N"] == n}
        distance,cooling,spoilage = (contrast[k] for k in ("D_DISTANCE", "C_NO_COOLING", "B_NO_SPOILAGE"))
        lines.append(f"\n{n} 客中，完整目标相对仅里程计价多得 **{distance['delta_U']:,.2f} U**，"
                     f"货损少 {distance['saved_quality_loss_value_U']:,.2f} U，"
                     f"里程费多 {-distance['saved_transport_cost_U']:,.2f} U，"
                     f"等价损失逐例平均下降 {distance['economic_loss_saved_pct']:.2f}%。"
                     f"母例配对检验校正后 p={distance['holm_p']:.4g}。"
                     f"相对去货损计价，配对净效益差为 {spoilage['delta_U']:+,.2f} U"
                     f"（校正后 p={spoilage['holm_p']:.4g}）。"
                     f"相对去制冷计价，完整目标节省了 {cooling['saved_refrigeration_cost_U']:,.2f} U 制冷费，"
                     f"净效益差的 95% 区间为 [{cooling['low95']:+,.2f}, {cooling['high95']:+,.2f}] U。")
    for n in (500,1000):
        construction = [r["charged_construction_s"] for r in records if r["N"] == n and r["arm"] == "A_FULL"]
        lines.append(f"\n{n} 客共同构造时间中位数 {median(construction):.3f} 秒。"
                     f"最大构造计费 {max(construction):.3f} 秒。")
    lines.extend(["", "[运行明细](逐端点结果.csv) · [逐母例均值](逐母例结果.csv) · "
                      "[分规模均值](分规模四臂.csv) · [配对效应](配对差与统计.csv) · [执行登记](../../论文实验执行方案.md)"])
    (folder/"P0-1实验结果.md").write_text("\n".join(lines)+"\n",encoding="utf-8")


def main():
    parser = ArgumentParser(description=__doc__)
    parser.add_argument("attempt", default="run01", nargs="?")
    args = parser.parse_args()
    raw = HERE/args.attempt
    out = HERE/f"{args.attempt}_summary"
    out.mkdir(exist_ok=True)
    records,pairs = audit(raw)
    mothers,means,contrasts = aggregate(records,pairs)
    table(out/"逐端点结果.csv",records)
    table(out/"逐母例结果.csv",mothers)
    table(out/"分规模四臂.csv",means)
    table(out/"配对差与统计.csv",contrasts)
    report(out,means,contrasts,records)
    print(out/"P0-1实验结果.md")


if __name__ == "__main__":
    main()
