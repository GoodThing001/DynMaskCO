"""Aggregate equal-work and masked opportunity effects by source geometry."""
import json
from pathlib import Path
from statistics import mean

HERE = Path(__file__).resolve().parent
OLD = HERE.parent / "maskco_cross_dataset_20261119"

def read(path):
    return json.loads(path.read_text(encoding="utf8"))

def summarize():
    phase = read(HERE / "diag01.json")
    folder = HERE / "results/diag01"
    status = read(folder / "status.json")
    if status["failed"] or status["complete"] != len(phase["blocks"]) or not status["end"]:
        raise ValueError("Incomplete equal-work replay")
    matrix = read(OLD / "matrix.json")
    rows = [read(folder / "out" / f"{i}.json") for i in range(len(phase["blocks"]))]
    for row, block in zip(rows, phase["blocks"]):
        if (row["case"], row["seed"]) != (block["case"], block["seed"]):
            raise ValueError("Pairing mismatch")
        if abs(row["original_gap"] - row["equal_work_gain"] + row["distance_extra"]) > 1e-6:
            raise ValueError("Decomposition mismatch")
    results = {}
    for dataset in dict.fromkeys(v["dataset"] for v in matrix["cases"].values()):
        current = [r for r in rows if matrix["cases"][r["case"]]["dataset"] == dataset]
        geometries = {matrix["cases"][r["case"]]["geometry"] for r in current}
        def macro(fn):
            return mean(mean(fn(r) for r in current if matrix["cases"][r["case"]]["geometry"] == g) for g in geometries)
        entry = {k: macro(lambda r:r[k]) for k in ("original_gap", "equal_work_gain", "distance_extra", "forward_time", "neural_time", "count", "dist_count")}
        entry["positive_equal_work_blocks"] = sum(r["equal_work_gain"] > 1e-6 for r in current)
        entry["equal_work_lower"] = macro(lambda r:r["equal_work_gain"]-r["ambiguous_extra_step_U"])
        entry["forward_percent"] = 100*entry["forward_time"]/entry["neural_time"]
        entry["blocks"] = len(current)
        entry["opportunities"] = {}
        for anchor in ("initial", "distance_terminal", "neural_terminal"):
            entry["opportunities"][anchor] = {}
            for method in ("SLOT", "DIST_SLOT"):
                entry["opportunities"][anchor][method] = {k:macro(lambda r:mean(m[method][k] for m in r["common_masks"] if m["anchor"] == anchor))
                                                       for k in ("regret", "hits", "raw_gain", "retained_gain")}
        results[dataset] = entry
    out = dict(datasets=results, paired_blocks=len(rows), checked_full_distance=sum(r["distance_replay_checked"] for r in rows),
               max_boundary_ambiguity_U=max(r["ambiguous_extra_step_U"] for r in rows), run=status)
    (HERE / "diagnosis.json").write_text(json.dumps(out,indent=2,ensure_ascii=False),encoding="utf8")
    lines = ["# 相同工作量与相同掩码的诊断", "", "学习臂与距离臂均用 SLOT 插位规则。差值单位为车队净效益 U，逐几何等权。", "",
             "| 数据来源 | 60 秒差 | 等重构数差（末步保守值） | 距离多迭代的收益 | 等工作量重放中前向占比 | 热图/距离重构数 |",
             "|---|---:|---:|---:|---:|---:|"]
    for d,r in results.items():
        lines.append(f"| {d} | {r['original_gap']:+.2f} | {r['equal_work_gain']:+.2f}（{r['equal_work_lower']:+.2f}） | {r['distance_extra']:+.2f} | {r['forward_percent']:.1f}% | {r['count']:.0f} / {r['dist_count']:.0f} |")
    lines += ["", f"{len(rows)} 条神经轨迹与历史终点一致，{out['checked_full_distance']} 条距离长轨迹核对终点。末次迭代歧义对距离截点的最大影响 {out['max_boundary_ambiguity_U']:.4f} U。", "",
              "| 来源 | 相同起点 | 单客短名单遗憾 神经 / 距离 | 整次重构净改善 神经 / 距离（只接受正收益） |", "|---|---|---:|---:|"]
    for d,r in results.items():
        for anchor,data in r["opportunities"].items():
            a,b=data["SLOT"],data["DIST_SLOT"]
            lines.append(f"| {d} | {anchor} | {a['regret']:.3f} / {b['regret']:.3f} | {a['retained_gain']:.2f} / {b['retained_gain']:.2f} |")
    (HERE / "DIAGNOSIS.md").write_text("\n".join(lines)+"\n",encoding="utf8")
    print("\n".join(lines))
if __name__ == "__main__":
    summarize()
