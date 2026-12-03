"""Deliver the local research deliverables into the Git index, explicitly.

Why this exists
---------------
`research/` is git-ignored by design: it holds 4,000+ MB of run outputs, per-cell
endpoints and archives that must not be pushed.  But the *documents* that state
the current project result (the project manual, the unified-comparison report,
the locked ORDER_SPLIT implementation) live inside that ignored tree, so they
never reach GitHub and the published repository drifts behind the manual.

This tool closes that gap with an explicit allowlist manifest instead of a
wholesale `git add`:

  * every published path comes from a `roots[].include` glob;
  * `EXCLUDE` wins over any include, so raw per-cell outputs, renders, logs,
    archives, weights and byte-code can never leak in by accident;
  * a file that would exceed `MAX_FILE_MB`, or whose path looks like a
    credential, aborts the run instead of being silently skipped;
  * the default mode is a dry run that only prints what it would do.

It never commits and never pushes.  Commit and push stay explicit, per
AGENTS.md rule 8/9.

Usage
-----
    python -B -X utf8 tools/git_deliver.py                # dry run, prints table
    python -B -X utf8 tools/git_deliver.py --apply         # git add -f the list
    python -B -X utf8 tools/git_deliver.py --check         # non-zero if drift
    python -B -X utf8 tools/git_deliver.py --print-manifest
"""
from __future__ import annotations

import argparse
import hashlib
import json
import re
import subprocess
import sys
from fnmatch import fnmatch
from pathlib import Path

ROOT = Path(__file__).resolve().parent.parent

MAX_FILE_MB = 8.0
# Safety bound, not a repo budget: it stops an include glob from dragging a whole
# multi-GB run tree in.  Raised 60 -> 64 MB on 2026-12-01 for the curated
# supplementary_20261127 reports (P6–P10) and masked reconstruction documents;
# raised 64 -> 72 MB on 2026-12-03 for the 2026-12-02 Chinese project guide
# (~7.6 MB: 36-page Markdown + PDF + Word + 29 figures + chart data), which is
# linked from two already-published documents and had been returning 404.
MAX_TOTAL_MB = 72.0
CHUNK = 200

# Paths that may never be published, no matter what an include glob says.
EXCLUDE = (
    "**/out/**", "**/outputs/**", "**/cells/**", "**/node_modules/**",
    "**/__pycache__/**", "**/manual_render/**", "**/script_render/**",
    "**/*.log", "**/*.zip", "**/*.npz", "**/*.npy", "**/*.pyc",
    "**/*.png.tmp", "**/originals.tar.gz",
)

# A path that matches any of these aborts the whole run.
SECRET = re.compile(
    r"(?i)(credential|secret|\.env$|token|password|passwd|"
    r"\.pem$|\.key$|\.pfx$|id_rsa|\.vscode/|sftp\.json|private_key)"
)

MANIFEST = {
    "groups": [
        {
            "name": "manual_20261121",
            "note": "完整模型与项目手册（2026-11-21）+ 汇报稿",
            "root": "research/paper_preparation_20261023/bottleneck_plan/model_documentation_20261121",
            "include": ("README.md", "build/*.md", "build/*.json", "build/figures/*.png",
                        "figures/*.png", "output/*.md", "output/*.pdf", "output/*.docx"),
        },
        {
            "name": "manual_20261120",
            "note": "上一版项目手册，保留版本链",
            "root": "research/paper_preparation_20261023/bottleneck_plan/model_documentation_20261120",
            "include": ("README.md", "build/*.md", "build/figures/*.png",
                        "figures/*.png", "output/*.md", "output/*.pdf", "output/*.docx"),
        },
        {
            "name": "presentation_20261121",
            "note": "21 日汇报的取数脚本与证据快照",
            "root": "research/paper_preparation_20261023/bottleneck_plan/presentation_20261121",
            "include": ("build/*.py", "build/*.md", "build/*.json", "output/*.md", "output/*.pdf"),
        },
        {
            "name": "unified_external_20261120",
            "note": "最新统一 16 法比较：报告、端点表、配对表、界与脚本",
            "root": "research/paper_preparation_20261023/bottleneck_plan/unified_external_20261120",
            "include": ("*.py", "*.md", "*.json", "*.csv",
                        "**/RESULTS.md", "**/endpoints.csv", "**/paired*.csv",
                        "**/summary*.json", "**/independent_audit.json",
                        "**/*.py", "**/*.md", "**/*.csv"),
        },
        {
            "name": "order_split_impl",
            "note": "锁版 ORDER_SPLIT 实现、Split 求解器与锁版配置",
            "root": "research/paper_preparation_20261023/bottleneck_plan/maskco_perishable_external_20261119",
            "include": ("reserved_validation/*.py", "reserved_validation/*.json",
                        "reserved_validation/solver/*", "reserved_validation/harness/*",
                        "*.py", "*.md", "*.json",
                        "**/RESULTS.md", "**/locked_method.json", "**/endpoints.csv",
                        "**/paired*.csv", "**/summary*.json", "**/independent_audit.json",
                        "**/*.py"),
        },
        {
            "name": "followup_reports_20261119_21",
            "note": "同期的探针、校热图、跨数据集、距离插位、近五法扩展与补充同步报告",
            "root": "research/paper_preparation_20261023/bottleneck_plan",
            "include": ("maskco_followup_dev_20261120/*.py",
                        "maskco_followup_dev_20261120/*.md",
                        "maskco_followup_dev_20261120/**/RESULTS.md",
                        "maskco_followup_dev_20261120/**/analysis.json",
                        "maskco_followup_dev_20261120/**/paired.csv",
                        "supplement_sync_20261120/*.py",
                        "supplement_sync_20261120/*.md",
                        "supplement_sync_20261120/*.json",
                        "supplement_sync_20261120/**/endpoints.csv",
                        "supplement_sync_20261120/**/independent_audit.json",
                        "recent5_20261120/**/RESULTS.md",
                        "recent5_20261120/**/endpoints.csv",
                        "recent5_20261120/**/paired*.csv",
                        "maskco_cross_dataset_20261119/**/RESULTS.md",
                        "maskco_cross_dataset_20261119/**/*.csv",
                        "maskco_distance_slot_20261119/**/RESULTS.md",
                        "maskco_distance_slot_20261119/**/*.csv",
                        "maskco_heatmap_calibration_20261119/**/RESULTS.md",
                        "maskco_heatmap_calibration_20261119/**/*.csv"),
        },
        {
            "name": "final_paper_experiments",
            "note": "论文撰写前最终补充实验（P0–P3）：审计、统一18法表1–10、科研图与全部脚本",
            "root": "research/paper_preparation_20261023/bottleneck_plan/final_paper_experiments",
            "include": ("*.md",
                        "P0_audit/*.md", "P0_audit/*.csv",
                        "P1_original_baselines/*.md", "P1_original_baselines/*.py",
                        "P1_original_baselines/*.json",
                        "P2_retail_analysis/*.md", "P2_retail_analysis/*.py",
                        "P2_retail_analysis/*.json", "P2_retail_analysis/*.csv",
                        "P3_factorial_ablation/*.md", "P3_factorial_ablation/*.py",
                        "P3_factorial_ablation/*.json", "P3_factorial_ablation/*.csv",
                        "tables/*.md", "tables/*.csv", "tables/*.tex", "tables/*.xlsx",
                        "figures/*.pdf", "figures/*.svg", "figures/*.png",
                        "scripts/*.py",
                        "audit/*.json", "audit/*.py", "audit/*.md",
                        "audit/batch_registries/*.json"),
        },
        {
            "name": "p4_solomon_coldchain",
            "note": "P4 Solomon 冷链统一18法：预登记、调度器、轨迹工作器、矩阵与 486 端点收据",
            "root": "research/paper_preparation_20261023/bottleneck_plan/final_paper_experiments/P4_solomon_coldchain",
            "include": ("*.md", "*.py", "*.json", "endpoints/*.json",
                        "results/endpoints/*.json", "results_smoke/endpoints/*.json"),
        },
        {
            "name": "p5_standard_vrp_v2",
            "note": "P5-V2 标准任务源码纠错/机制恢复/公平性审计/受控复验：报告、协议、"
                    "审计证据、V2 求解器与测试、开发/正式/外部/诊断端点、表 V2-1…V2-10、图 F01–F12",
            "root": "research/paper_preparation_20261023/bottleneck_plan/final_paper_experiments/P5_standard_vrp_v2",
            "include": ("*.md", "scripts/*.py", "standard_vrp/core/*.py", "standard_vrp/core/*.json",
                        "standard_vrp/solver/*.py", "standard_vrp/adapters/*.py",
                        "standard_vrp/tests/*.py",
                        "configs/*.json", "manifests/*.json", "audit/*.md", "audit/*.json",
                        "audit/*.csv",
                        "development/manifest.json", "development/instances/*.vrp",
                        "development_results/*/phase.json", "development_results/*/status.json",
                        "development_results/*/tables_dev.md",
                        "development_results/*/analysis_dev.json",
                        "development_results/*/audit_dev.json",
                        "development_results/*/out/*.json",
                        "formal_results/*/phase.json", "formal_results/*/status.json",
                        "formal_results/*/audit.json",
                        "formal_results/*/endpoints/*.json", "formal_results/*/out/*.json",
                        "external_results/*/phase.json", "external_results/*/audit_ext.json",
                        "external_results/*/run*/*.json", "external_results/*/run*/**/*.json",
                        "external_results/*/endpoints/*.json",
                        "diagnostics/*/status.json", "diagnostics/*/out/*.json",
                        "tables/*.csv", "tables/*.json", "tables/*.xlsx",
                        "tables/md/*.md", "tables/latex/*.tex",
                        "figures/*.png", "figures/*.pdf",
                        "data/bks_derived.json", "data/solomon_bks_derived.json"),
        },
        {
            "name": "p5_standard_vrp",
            "note": "P5 标准任务：预登记协议、标准评价器/搜索/经典基线/作者模型适配、阶段注册与端点收据",
            "root": "research/paper_preparation_20261023/bottleneck_plan/final_paper_experiments/P5_standard_vrp",
            "include": ("*.md", "*.py", "*.json",
                        "standard_vrp/core/*.py", "standard_vrp/solver/*.py",
                        "standard_vrp/tests/*.py",
                        "methods/*.py", "methods/*.md",
                        "results_*/status.json", "results_*/phase.json",
                        "results_*/endpoints/*.json"),
        },
        {
            "name": "supplementary_20261127",
            "note": "P6–P10 补充实验（2026-11-27…30）：最终报告、消融复核、协议、"
                    "逐阶段 RESULTS 与取数脚本、准入与排序预算表；原始端点/日志不入库",
            "root": "research/paper_preparation_20261023/bottleneck_plan/supplementary_20261127",
            "include": ("*.md", "*.py", "*.csv", "*.json",
                        "*/RESULTS.md", "*/PROTOCOL.md", "*/ADMISSION.md",
                        "*/FIGURE_CAPTION.md", "*/summary.csv", "*/summary*.json"),
        },
        {
            "name": "masked_reconstruction_20261118",
            "note": "MASKCO 掩码重构两轮试验（2026-11-18）：结论、目标与预算、主线说明、"
                    "取数脚本与配对几何图；run01/run02 原始端点不入库",
            "root": "research/paper_preparation_20261023/bottleneck_plan/maskco_masked_reconstruction_20261118",
            "include": ("*.md", "*.py", "*.json", "*.png"),
        },
        {
            "name": "manuscript_cie_20261130",
            "note": "CIE 投稿整合稿（2026-12-01）：英文匿名正文 PDF、方法冻结与整合计划、"
                    "Overleaf 可编译源码、复现脚本与审计后端点表；预览截图与 ZIP 不入库",
            "root": "research/paper_preparation_20261023/manuscript_cie_20261130",
            "include": ("*.md", "*.pdf", "Graphical_abstract_preview.png",
                        "overleaf/*.tex", "overleaf/*.bib", "overleaf/*.bst",
                        "overleaf/*.cls", "overleaf/*.md", "overleaf/*.txt",
                        "overleaf/figures/*.pdf", "overleaf/figures/*.md",
                        "overleaf/figures/*.png",
                        "reproducibility/*.py", "reproducibility/*.md",
                        "reproducibility/data/*.csv", "reproducibility/data/*.json"),
        },
        {
            "name": "project_guide_zh_20261202",
            "note": "中文项目完整说明（2026-12-02）：36 页 Markdown 源、PDF 与可编辑 Word、"
                    "全部 29 幅图的 PNG/SVG、图表数据与生成脚本；逐页复核截图与打包 ZIP 不入库",
            "root": "research/paper_preparation_20261023/project_guide_zh_20261202",
            "include": ("README.md", "*.md", "*.pdf", "*.docx", "*.json", "*.csv",
                        "*.py", "*.ps1",
                        "figures/*.png", "figures/*.svg", "figures/*.pdf",
                        "data/*.json", "data/*.csv",
                        "data/**/*.json", "data/**/*.csv"),
        },
        {
            "name": "nav_referenced_20261203",
            "note": "导航文档以本地绝对路径引用、但此前未入库的目标（文档/脚本/取数 JSON）："
                    "69 个引用中 4 个已在其他组发布，本组新发布 65 个（0.48 MB）；"
                    "清单见 tools/nav_referenced_20261203.json",
            "root": ".",
            "paths_file": "tools/nav_referenced_20261203.json",
        },
    ],
}


def git(*args: str) -> str:
    out = subprocess.run(["git", *args], cwd=ROOT, capture_output=True, text=True,
                         encoding="utf-8", errors="replace")
    if out.returncode != 0:
        raise RuntimeError(f"git {' '.join(args)} failed: {out.stderr.strip()}")
    return out.stdout


def excluded(rel: str) -> bool:
    return any(fnmatch(rel, pattern) for pattern in EXCLUDE)


def collect() -> tuple[dict[str, list[Path]], list[str]]:
    """Return {group: [paths]} plus a list of human-readable guard failures."""
    found: dict[str, list[Path]] = {}
    problems: list[str] = []
    seen: set[str] = set()
    for group in MANIFEST["groups"]:
        base = ROOT / group["root"]
        if not base.is_dir():
            problems.append(f"missing root: {group['root']}")
            continue
        paths: list[Path] = []
        explicit = list(group.get("paths", ()))
        if group.get("paths_file"):
            payload = json.loads((ROOT / group["paths_file"]).read_text(encoding="utf-8"))
            explicit.extend(payload["paths"])
        for rel in explicit:
            path = ROOT / rel
            if not path.is_file():
                problems.append(f"missing path in {group['name']}: {rel}")
                continue
            relp = path.relative_to(ROOT).as_posix()
            if relp in seen or excluded(relp):
                continue
            seen.add(relp)
            paths.append(path)
        for pattern in group.get("include", ()):
            for path in sorted(base.glob(pattern)):
                if not path.is_file():
                    continue
                rel = path.relative_to(ROOT).as_posix()
                if rel in seen or excluded(rel):
                    continue
                seen.add(rel)
                paths.append(path)
        found[group["name"]] = paths
    return found, problems


def report(found: dict[str, list[Path]], problems: list[str]) -> tuple[int, float, int]:
    total_bytes = 0
    total_files = 0
    for group in MANIFEST["groups"]:
        paths = found.get(group["name"], [])
        size = sum(p.stat().st_size for p in paths)
        total_bytes += size
        total_files += len(paths)
        print(f"{group['name']:<34} files={len(paths):<6} {size / 1024 / 1024:8.2f} MB  {group['note']}")
    print("-" * 96)
    print(f"{'TOTAL':<34} files={total_files:<6} {total_bytes / 1024 / 1024:8.2f} MB")
    return total_files, total_bytes / 1024 / 1024, 0


def guard(found: dict[str, list[Path]]) -> list[str]:
    problems: list[str] = []
    for group, paths in found.items():
        for path in paths:
            rel = path.relative_to(ROOT).as_posix()
            if SECRET.search(rel):
                problems.append(f"secret-looking path in {group}: {rel}")
            size_mb = path.stat().st_size / 1024 / 1024
            if size_mb > MAX_FILE_MB:
                problems.append(f"oversize file in {group}: {rel} ({size_mb:.1f} MB > {MAX_FILE_MB})")
    return problems


def apply(found: dict[str, list[Path]]) -> None:
    paths = [p.relative_to(ROOT).as_posix() for group in found.values() for p in group]
    for start in range(0, len(paths), CHUNK):
        chunk = paths[start:start + CHUNK]
        git("add", "-f", "--", *chunk)
    print(f"staged {len(paths)} paths with git add -f (chunks of {CHUNK})")
    # Do not pass the whole path list back on one command line: Windows caps the
    # command line well below what 500+ paths need (WinError 206).
    staged = [line for line in git("diff", "--cached", "--name-only").splitlines() if line.strip()]
    print(f"index now holds {len(staged)} staged paths")
    for line in staged[:10]:
        print("  " + line)
    if len(staged) > 10:
        print(f"  ... and {len(staged) - 10} more")


def check(found: dict[str, list[Path]]) -> int:
    paths = [p.relative_to(ROOT).as_posix() for group in found.values() for p in group]
    missing: list[str] = []
    for start in range(0, len(paths), CHUNK):
        chunk = paths[start:start + CHUNK]
        out = subprocess.run(["git", "ls-files", "--error-unmatch", "--", *chunk],
                             cwd=ROOT, capture_output=True, text=True,
                             encoding="utf-8", errors="replace")
        if out.returncode != 0:
            text = (out.stderr or "") + (out.stdout or "")
            missing.extend(line for line in text.splitlines() if line.strip())
    if missing:
        print(f"DRIFT: {len(missing)} manifest paths are not tracked")
        for line in missing[:40]:
            print("  " + line)
        return 1
    print(f"IN SYNC: all {len(paths)} manifest paths are tracked")
    digests = {}
    for group in MANIFEST["groups"]:
        for path in found.get(group["name"], []):
            if path.suffix in (".md", ".json", ".py"):
                rel = path.relative_to(ROOT).as_posix()
                digests[rel] = hashlib.sha256(path.read_bytes()).hexdigest()[:16]
    print(json.dumps({"documents": digests}, ensure_ascii=False, indent=2, sort_keys=True)[:4000])
    return 0


def main() -> int:
    parser = argparse.ArgumentParser(description=__doc__.splitlines()[0])
    mode = parser.add_mutually_exclusive_group()
    mode.add_argument("--apply", action="store_true", help="git add -f the manifest")
    mode.add_argument("--check", action="store_true", help="fail if the manifest drifted from HEAD")
    mode.add_argument("--print-manifest", action="store_true", help="print the manifest as JSON")
    args = parser.parse_args()

    if args.print_manifest:
        print(json.dumps(MANIFEST, ensure_ascii=False, indent=2))
        return 0

    found, problems = collect()
    files, total_mb, _ = report(found, problems)
    problems += guard(found)
    if total_mb > MAX_TOTAL_MB:
        problems.append(f"total {total_mb:.1f} MB exceeds MAX_TOTAL_MB={MAX_TOTAL_MB}")
    if problems:
        print("\nGUARD FAILURES")
        for line in problems:
            print("  " + line)
        return 2
    if files == 0:
        print("\nnothing to deliver")
        return 2
    if args.check:
        return check(found)
    if args.apply:
        apply(found)
        return 0
    print("\ndry run: pass --apply to stage, then commit and push explicitly")
    return 0


if __name__ == "__main__":
    raise SystemExit(main())
