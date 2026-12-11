"""Verify V2 traces and rank the new endpoints against the archived P4 matrix."""
import csv
from pathlib import Path
from statistics import fmean

from panel import HERE, ProjectionTask, read

EPS = 1e-6
CONTROLS = ("ORDER_SPLIT", "ORDER_SPLIT_D", "ALNS")

def save_csv(name, rows):
    with (HERE / name).open("w", encoding="utf-8-sig", newline="") as f:
        w = csv.DictWriter(f, fieldnames=tuple(rows[0]))
        w.writeheader()
        w.writerows(rows)

def main():
    wins = []
    endpoints = []
    states = 0
    for i, row in enumerate(read(HERE / "panel.json")):
        entry = read(HERE / "out" / f"{i}.json")
        r = entry["result"]
        if entry["block"] != dict(case=row["case"], seed=row["seed"], key=str(i), cpu=row["cpu"], N=100, seconds=60):
            raise ValueError(f"Block mismatch: {i}")
        if (r["case"], r["seed"], r["cpu_affinity"], r["budget_s"], r["online_budget_s"], r["initial_routes"]) != (
                row["case"], row["seed"], [row["cpu"]], 60, 60, row["initial_routes"]):
            raise ValueError(f"Run mismatch: {i}")
        hist = r["history"]
        if (hist[0]["routes"] != row["initial_routes"] or abs(hist[0]["U"] - row["initial_U"]) > EPS
                or hist[-1]["routes"] != r["routes"] or hist[-1]["elapsed_s"] != r["selected_s"] or hist[-1]["U"] != r["U"]):
            raise ValueError(f"Endpoint mismatch: {i}")
        task = ProjectionTask(row)
        last, u0 = -1.0, float("-inf")
        for h in hist:
            v = task.evaluate(h["routes"], audit=True)["net_benefit_U"]
            if not last <= h["elapsed_s"] <= 60 or abs(h["U"] - v) > EPS or h["U"] < u0 - EPS:
                raise ValueError(f"Trace failed independent pricing: {i}")
            last, u0 = h["elapsed_s"], h["U"]
        states += len(hist)
        u = dict(row["historical_U"], V2=r["U"])
        endpoints.append(dict(panel=row["source"], case=row["case"], seed=row["seed"], cpu=row["cpu"],
                              V2=u["V2"], V1=u["ORDER_SPLIT"], pure_distance=u["ORDER_SPLIT_D"], ALNS=u["ALNS"],
                              selected_s=r["selected_s"], graph_accepted=r["midpoint"]["graph_accepted"]))
        wins.append((row["source"], row["case"], u))
    if len(endpoints) != 27:
        raise ValueError("Incomplete V2 endpoints")
    save_csv("endpoints.csv", endpoints)
    ranks = []
    summaries = []
    for group in ("C1", "C2"):
        cases = sorted({c for p, c, _ in wins if p == group})
        methods = list(wins[0][2])
        by_case = {c: {m: fmean(u[m] for p, k, u in wins if k == c) for m in methods} for c in cases}
        means = {m: fmean(by_case[c][m] for c in cases) for m in methods}
        def rank(m, competitors):
            return sum(means[k] >= means[m]-EPS for k in competitors)
        external_only = [m for m in methods if m not in ("ORDER_SPLIT", "ORDER_SPLIT_D", "DIST", "DIST_SLOT", "MASK", "SLOT")]
        for m in sorted(methods, key=lambda k: (-means[k], k)):
            ranks.append(dict(panel=group, method=m, mean_U=means[m], rank19=rank(m, methods),
                              rank13=rank(m, external_only) if m in external_only else ""))
        info = dict(panel=group, cases=len(cases), V2_U=means["V2"], rank19=rank("V2", methods),
                    rank13=rank("V2", external_only))
        for m in CONTROLS:
            delta = [by_case[c]["V2"] - by_case[c][m] for c in cases]
            info[m] = dict(delta_U=fmean(delta), wins=sum(d>EPS for d in delta),
                           ties=sum(abs(d)<=EPS for d in delta), losses=sum(d < -EPS for d in delta),
                           rank19=rank(m, methods))
        summaries.append(info)
    save_csv("ranking.csv", ranks)
    cpus = {r["cpu"] for r in endpoints}
    resources = read(HERE / "resources01.json")
    loaded = sum(r["cpu"] in cpus and r["max_sibling_load"] >= 40 for r in resources["cores"])
    lines = ["# Solomon 百客四近邻 V2 补测", "",
             f"四近邻 V2 的 27 个单核 CPU、60 秒在线端点，以及 {states:,} 项接受状态，经本机独立复算。"
             "历史 P4 的 486 个端点亦经复算。每区组沿用原实例、初解、种子 67001–67003 和原物理核。"
             "排名先平均实例内三个种子，再在 C1 与 C2 分组等权汇总。V2 为新增批次，其余 18 法成绩来自原 P4 批次。", "",
             "| 面板 | V2 平均 U | 全部名次 | 与 12 外部法比较 | 对冻结 V1 ΔU | 对纯距离 ΔU | 对 ALNS ΔU |",
             "|---|---:|---:|---:|---:|---:|---:|"]
    for s in summaries:
        delta = " | ".join(f"{s[m]['delta_U']:+.2f}" for m in CONTROLS)
        lines.append(f"| {s['panel']}（{s['cases']} 例） | {s['V2_U']:,.2f} | {s['rank19']}/19 | {s['rank13']}/13 | {delta} |")
    lines += ["", "C1 对应 c105–c109，C2 对应 c205–c208。两组各共享同一主要空间几何。"
              f"启动前采样记录到 {loaded}/{len(cpus)} 个原物理核有至少一个逻辑线程负载达到 40%。"
              "独立批次的共享负载可影响固定墙钟下的搜索步数。", "",
              "[19 法完整排名](ranking.csv) · [27 端点](endpoints.csv)"]
    (HERE / "RESULTS.md").write_text("\n".join(lines)+"\n", encoding="utf-8")
    print(*summaries, f"accepted_states={states}", sep="\n")

if __name__ == "__main__":
    main()
