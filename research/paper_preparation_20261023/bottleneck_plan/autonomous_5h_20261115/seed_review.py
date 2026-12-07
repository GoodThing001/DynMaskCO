"""Describe seed sensitivity from completed online terminal records."""
import datetime as dt
import gzip
import json
from collections import defaultdict
from pathlib import Path
from statistics import mean

ROOT = Path(__file__).resolve().parent
STAGES = {
    "dev": "C55＋经济SWAP",
    "alns_labelled_online/dev": "ALNS55＋经济尾段",
    "alns58_online/dev": "ALNS58＋经济尾段",
    "long_tail_online/dev": "ALNS58＋长路线补充",
}


def main():
    output = {}
    for stage, title in STAGES.items():
        folder = ROOT / stage
        plan = json.loads((folder / "plan.json").read_text(encoding="utf8"))
        summary = json.loads((folder / "summary.json").read_text(encoding="utf8"))
        pairs = defaultdict(dict)
        for cell in plan["cells"]:
            if not cell["geometry"].startswith("XTW-") or cell["arm"] not in {"ALNS", "EJECTION"}:
                continue
            path = folder / "recovered/outputs/cells" / cell["id"] / "terminal.json.gz"
            terminal = json.loads(gzip.decompress(path.read_bytes()))
            assert terminal["final"]["independently_audited"], cell["id"]
            pairs[(cell["geometry"], cell["block_seed"])][cell["arm"]] = terminal["final"]["net_benefit_U"]
        by_seed, by_geometry = defaultdict(dict), defaultdict(dict)
        for (geometry, seed), arms in pairs.items():
            assert set(arms) == {"ALNS", "EJECTION"}, (stage, geometry, seed)
            delta = arms["EJECTION"] - arms["ALNS"]
            by_seed[seed][geometry] = delta
            by_geometry[geometry][seed] = delta
        geometric_means = {g: mean(values.values()) for g, values in by_geometry.items()}
        reconstructed = mean(geometric_means.values())
        assert abs(reconstructed - summary["comparisons"]["ALNS"]["mean"]["U"]) < 1e-7, stage
        output[stage] = dict(
            title=title, mean_U=reconstructed, registered_decision=summary["decision"],
            seed_count=len(by_seed),
            by_seed={seed: dict(mean_U=mean(values.values()),
                               improved=sum(x > 1e-7 for x in values.values()),
                               tied=sum(abs(x) <= 1e-7 for x in values.values()),
                               worsened=sum(x < -1e-7 for x in values.values()),
                               worst_U=min(values.values()), paired_deltas_U=values)
                     for seed, values in sorted(by_seed.items())},
            by_geometry=by_geometry,
            improved_in_all_observed_seeds=[g for g, values in by_geometry.items()
                                            if all(x > 1e-7 for x in values.values())],
            changed_sign_across_seeds=[g for g, values in by_geometry.items()
                                       if min(values.values()) < -1e-7 and max(values.values()) > 1e-7],
        )
    report = dict(created_utc=dt.datetime.now(dt.timezone.utc).isoformat(),
                  analysis_type="DESCRIPTIVE_DEVELOPMENT_ONLY", stages=output,
                  route_evaluations=0, numerical_search_starts=0)
    (ROOT / "online_seed_review.json").write_text(json.dumps(report, ensure_ascii=False, indent=2)+"\n", encoding="utf8")
    lines = ["# 在线候选逐种子复核", "",
             "仅解析已完成的在线配对终点；不重新评价路线，不追加搜索。每个种子先对11个XTW几何等权。复算均值与各阶段原summary.json一致。不同配方、不同种子的结果分别报告，不能把跨行差额当作方法升级的因果效应。", "",
             "| 配方 | 配对种子标签 | 均差 U | 改善／持平／恶化 | 最差 U |",
             "|---|---:|---:|---|---:|"]
    for stage in output.values():
        for seed, row in stage["by_seed"].items():
            lines.append(f"| {stage['title']} | {seed} | {row['mean_U']:+.6f} | {row['improved']}/{row['tied']}/{row['worsened']} | {row['worst_U']:+.6f} |")
    lines.extend(["", "## 同配方重复的覆盖情况", ""])
    for stage in output.values():
        if stage["seed_count"] < 2:
            lines.append(f"{stage['title']}只有1个种子，跨种子稳定性未检验。")
        else:
            stable = stage["improved_in_all_observed_seeds"]
            changed = stage["changed_sign_across_seeds"]
            lines.append(f"{stage['title']}在全部{stage['seed_count']}个已观测种子中均改善的几何为{len(stable)}/11：{'、'.join(stable) or '无'}。正负号跨种子翻转为{len(changed)}/11：{'、'.join(changed) or '无'}。")
        lines.append("")
    lines.extend(["## n115与n125", "", "| 配方 | 几何 | 各种子候选−ALNS U |", "|---|---|---|"])
    for stage in output.values():
        for geometry in ("XTW-n115", "XTW-n125"):
            values = stage["by_geometry"][geometry]
            detail = "；".join(f"{seed}: {value:+.6f}" for seed, value in sorted(values.items()))
            lines.append(f"| {stage['title']} | {geometry} | {detail} |")
    lines.extend(["", "## 结论范围", "",
                  "各候选仍保留原STOP_DEVELOPMENT判定。逐种子拆分是描述性复核，不替代预登记的几何平均门槛，也不构成独立确认。单一种子候选不能因正均值或正区间而被标记为跨种子稳定。下一轮应在同配方固定重复种子下先检验收益覆盖，再锁版进入独立几何；本轮保留几何没有因此被读取或用于调参。", ""])
    (ROOT / "在线种子稳定性复核.md").write_text("\n".join(lines), encoding="utf8")
    print("\n".join(lines))


if __name__ == "__main__":
    main()
