"""Build the machine-readable file index published at the repository root.

Why
---
GitHub cannot hand out this repository's full tree in one call: the recursive
tree API response exceeds the 7 MB cap (it comes back truncated), and four
result directories hold more than 1,000 files each, which is the hard limit of
both the web directory view and `GET /repos/{owner}/{repo}/contents/{path}`.
A reader that only has the web UI or the REST API therefore sees a partial
tree, and a full clone costs ~1.1 GiB of pack data.

This script flattens the committed tree into one small CSV so that anybody can
enumerate every published path — with its exact byte size and blob SHA-1 —
without cloning, and can then fetch only the files they need.

Output (both committed):
    REPO_FILE_INDEX.csv   path,bytes,blob_sha1,top_level
    REPO_FILE_INDEX.md    counts per top level + how to use the CSV

Usage:
    python -B -X utf8 tools/build_repo_index.py
"""
from __future__ import annotations

import csv
import subprocess
from collections import Counter
from pathlib import Path

ROOT = Path(__file__).resolve().parent.parent
CSV_PATH = ROOT / "REPO_FILE_INDEX.csv"
MD_PATH = ROOT / "REPO_FILE_INDEX.md"


def head_entries() -> list[tuple[str, int, str]]:
    out = subprocess.run(
        ["git", "ls-tree", "-r", "-l", "-z", "HEAD"],
        cwd=ROOT, capture_output=True, check=True,
    ).stdout
    rows: list[tuple[str, int, str]] = []
    for raw in out.split(b"\0"):
        if not raw:
            continue
        meta, path = raw.split(b"\t", 1)
        parts = meta.split()
        mode, kind, sha, size = parts[0], parts[1], parts[2], parts[3]
        if kind != b"blob":
            continue
        rows.append((path.decode("utf-8"), int(size or 0), sha.decode("ascii")))
    rows.sort(key=lambda r: r[0])
    return rows


def main() -> int:
    rows = head_entries()
    total = sum(r[1] for r in rows)
    with CSV_PATH.open("w", encoding="utf-8", newline="") as fh:
        writer = csv.writer(fh)
        writer.writerow(["path", "bytes", "blob_sha1", "top_level"])
        for path, size, sha in rows:
            writer.writerow([path, size, sha, path.split("/", 1)[0]])

    per_top = Counter(p.split("/", 1)[0] for p, _, _ in rows)
    per_top_bytes = Counter()
    for path, size, _ in rows:
        per_top_bytes[path.split("/", 1)[0]] += size

    lines = [
        "# 仓库文件索引（自动生成）",
        "",
        "本文件由 `tools/build_repo_index.py` 从 `HEAD` 生成，是 GitHub 上**唯一完整**的",
        "文件清单：共 %d 个文件、%.1f MB。`REPO_FILE_INDEX.csv` 每行给出"
        % (len(rows), total / 1024 / 1024),
        "`path,bytes,blob_sha1,top_level`，可用于不克隆而逐文件定位与核对。",
        "",
        "## 为什么需要它",
        "",
        "GitHub 无法一次性交出本仓的文件树：`GET /git/trees/{sha}?recursive=1` 的响应超过",
        "7 MB 上限会被截断；有 4 个端点目录各含 1,000 个以上文件，而网页目录视图与",
        "`GET /contents/{path}` 都硬性截到 1,000 项。因此“子目录打不开／文件树不完整”",
        "是访问方式的上限，不是仓库缺文件。",
        "",
        "## 各顶层目录",
        "",
        "| 顶层 | 文件数 | 大小 |",
        "| --- | ---: | ---: |",
    ]
    for top, count in per_top.most_common():
        lines.append("| `%s` | %d | %.1f MB |" % (top, count, per_top_bytes[top] / 1024 / 1024))
    lines += [
        "",
        "## 用法",
        "",
        "```bash",
        "# 1) 只列出全部路径（不下载内容）",
        "git clone --depth 1 --filter=blob:none --no-checkout https://github.com/GoodThing001/DynMaskCO.git",
        "cd DynMaskCO && git ls-tree -r --name-only HEAD",
        "",
        "# 2) 按需取一个子树",
        "git sparse-checkout init --cone",
        "git sparse-checkout set research/paper_preparation_20261023/bottleneck_plan/final_paper_experiments/P5_standard_vrp_v2",
        "git checkout",
        "```",
        "",
        "内容获取与长路径、超大目录的完整说明见仓库根目录 `READING_GUIDE.md`。",
        "",
    ]
    MD_PATH.write_text("\n".join(lines), encoding="utf-8")
    print("files=%d bytes=%d csv=%.2fMB" % (len(rows), total, CSV_PATH.stat().st_size / 1e6))
    return 0


if __name__ == "__main__":
    raise SystemExit(main())
