"""Generate dev01 RESULTS.md from the recovered summary and paired tables.

Run after ``recover-existing`` has produced dev01/summary.json. Pure reporting:
reads only the recovered analysis artifacts and writes dev01/RESULTS.md. It does
not touch the worker, the server, or any numerical state.
"""
import csv
import json
from pathlib import Path
import sys

HERE = Path(__file__).resolve().parent


def rows(path):
    if not path.is_file():
        return []
    with path.open(encoding="utf-8") as stream:
        return list(csv.DictReader(stream))


def f(v):
    try:
        return float(v)
    except (TypeError, ValueError):
        return 0.0


def main(stage=None):
    stage = Path(stage) if stage else HERE / "dev01"
    summary = json.loads((stage / "summary.json").read_text(encoding="utf-8-sig"))
    out = [f"# FRAGMENT_RELOC {stage.name} 结果", ""]
    out.append(f"- 状态：**{summary['status']}**；业务判定：**{summary['decision']}**")
    out.append(f"- 有效单元：{summary['valid']}/{summary['cells']}；worker_exit={summary.get('worker_exit')}；accounting={summary.get('accounting')}")
    out.append(f"- checks：{json.dumps(summary.get('checks', {}), ensure_ascii=False)}")
    out.append(f"- 机制接受：{json.dumps(summary.get('mechanism_accepts', {}), ensure_ascii=False)}")
    out.append(f"- 有接受的几何：{summary.get('accept_geometries', [])}")
    out.append("")
    out.append("## 同批比较（XTW 几何等权，候选减比较臂）")
    out.append("")
    out.append("|比较臂|净效益均差 U|改善几何|最差几何 U|20k 几何整簇 bootstrap 95% 描述区间 U|")
    out.append("|---|---:|---:|---:|---|")
    for arm, v in summary.get("paired_external", {}).items():
        mean_u = v["mean"]["U"]
        lo, hi = v["ci95_descriptive_U"]
        out.append(f"|{arm}|{mean_u:+.3f}|{v['improved']}|{v['worst']:+.3f}|[{lo:+.3f}, {hi:+.3f}]|")
    out.append("")
    old = summary.get("old_geometries", {})
    if old:
        out.append("## 原几何保护（R/RC 空间族）")
        out.append("")
        out.append("|族|比较臂|均差 U|")
        out.append("|---|---|---:|")
        for family, comps in old.items():
            for arm, v in comps.items():
                out.append(f"|{family}|{arm}|{v['U']:+.3f}|")
        out.append("")
    geo = rows(stage / "paired_by_geometry.csv")
    if geo:
        out.append("## 逐几何端点差")
        out.append("")
        comps = sorted({r["comparator"] for r in geo})
        out.append("|几何|" + "|".join(comps) + "|")
        out.append("|---|" + "|".join("---:" for _ in comps) + "|")
        geoms = sorted({r["geometry"] for r in geo})
        for g in geoms:
            cells = {r["comparator"]: r["U"] for r in geo if r["geometry"] == g}
            out.append("|" + g + "|" + "|".join(f(cells.get(c, "")) and f"{f(cells.get(c, 0)):+.3f}"
                                                for c in comps) + "|")
        out.append("")
    mech = rows(stage / "mechanism.csv")
    if mech:
        keys = sorted({k for r in mech for k in r if k not in ("geometry", "arm")})
        out.append("## 机制计数（逐几何，片段臂）")
        out.append("")
        out.append("|几何|臂|" + "|".join(keys) + "|")
        out.append("|---|---|" + "|".join("---:" for _ in keys) + "|")
        for r in mech:
            out.append("|" + r["geometry"] + "|" + r["arm"] + "|" + "|".join(r.get(k, "") for k in keys) + "|")
        out.append("")
    out.append("## 说明")
    out.append("")
    out.append("- 若机制接受为 0，跨臂端点差不得归因于新增片段步骤（与 depot_cover 的零接受同口径）。")
    out.append("- 新几何确认未运行，总目标中的“新几何稳定优势”仍无证据；预训练重叠 UNKNOWN。")
    out.append("- 原 STOP、METHOD_FINAL、12 终点、基础 16/5/4/4 保持；正式测试/统一比较/周期监控/提交推送关闭。")
    (stage / "RESULTS.md").write_text("\n".join(out) + "\n", encoding="utf-8")
    print("wrote", stage / "RESULTS.md")


if __name__ == "__main__":
    main(sys.argv[1] if len(sys.argv) > 1 else None)
