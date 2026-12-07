"""Publish the whole working tree to GitHub, in size-bounded chunks.

The tree is 536k files / 92 GiB, which cannot be pushed literally: GitHub
blocks any single file >100 MB, a single push >2 GB, and a repository is not
meant to exceed ~5 GB. Git compresses text (a 127 MB sample packed to 7.8%),
so the plan is:

  keep   every artifact that carries information: sources, results JSON/CSV,
         logs, documents, figures, PDF/DOCX/PPTX deliverables, < 20 MB each;
  drop   material that is re-creatable, duplicated or a weight blob:
         Python envs / site-packages / node_modules / mingw64 toolchain,
         `_bverify_pinned` nested shadow copies, and binary payloads
         (.pt/.ckpt/.pkl/.npz/.zip/.so/...), plus every >=20 MB file.

Usage:
    python -B tools/publish_full.py                 # dry run: sizes per group
    python -B tools/publish_full.py --apply         # add/commit/push in chunks
    python -B tools/publish_full.py --apply --only research
"""
from __future__ import annotations

import argparse
import os
import subprocess
import sys
from pathlib import Path

ROOT = Path(__file__).resolve().parent.parent

SKIP_DIR_PARTS = {
    ".git", "site-packages", "node_modules", "mingw64", "mingw32",
    "_bverify_pinned", "__pycache__", ".mypy_cache", ".pytest_cache",
    "snapshot_workspace",
}
# Byte-identical copies of the whole repository or of earlier work trees:
# they carry no information the published files do not already carry.
SKIP_REL_PREFIXES = (
    "archive/project_baseline_20261203/tree",
    "archive/project_baseline_20261203/current-branch.bundle",
)
SKIP_EXT = {
    ".pt", ".pth", ".ckpt", ".bin", ".pkl", ".pickle", ".npz", ".npy", ".h5",
    ".hdf5", ".onnx", ".so", ".dll", ".exe", ".lib", ".a", ".o", ".obj",
    ".zip", ".tar", ".gz", ".tgz", ".bz2", ".7z", ".rar", ".bundle", ".pack",
    ".idx", ".iso", ".whl", ".jar", ".class", ".pyc", ".msgpack", ".parquet",
    ".feather", ".db", ".sqlite", ".sqlite3", ".pdb", ".dmp", ".vcxproj.pdb",
}
SECRET_NAMES = {"sftp.json", "sftp.3080.json", ".env", "id_rsa", "id_ed25519",
                "credentials", "secrets.json", ".netrc", ".npmrc", ".pypirc"}
# Windows reserved device names cannot be staged (`git add` fails with
# "unable to stat 'CON'"): one stray 0-byte file named CON sits in the root.
RESERVED_NAMES = {"CON", "PRN", "AUX", "NUL"} | {"COM%d" % i for i in range(1, 10)} \
    | {"LPT%d" % i for i in range(1, 10)}
MAX_FILE = 20 * 1024 * 1024
CHUNK_BYTES = 1228 * 1024**2
CHUNK_FILES = 60_000
TOP_ORDER = ["C-VRP_Cold-chainVehicleRoutingProblem", "research", "CC_Compare",
             "MASKCO_code", "archive", "tools", "results", "tmp",
             "project_guide_zh_20261202", ".claude", ".cursor", ".vscode", "."]


def candidates() -> dict[str, list[tuple[str, int]]]:
    groups: dict[str, list[tuple[str, int]]] = {}
    for dirpath, dirnames, filenames in os.walk(ROOT):
        keep = []
        for d in dirnames:
            if d in SKIP_DIR_PARTS:
                continue
            keep.append(d)
        dirnames[:] = keep
        rel_dir = os.path.relpath(dirpath, ROOT)
        rel_posix = rel_dir.replace(os.sep, "/")
        if any(rel_posix == pre or rel_posix.startswith(pre + "/") for pre in SKIP_REL_PREFIXES):
            dirnames[:] = []
            continue
        top = "." if rel_dir == "." else rel_dir.split(os.sep)[0]
        for fn in filenames:
            low = fn.lower()
            if low in SECRET_NAMES or low == "_publish_list.txt":
                continue
            if fn.split(".")[0].upper() in RESERVED_NAMES or fn != fn.rstrip(" ."):
                continue
            if os.path.splitext(low)[1] in SKIP_EXT:
                continue
            p = Path(dirpath) / fn
            try:
                sz = p.stat().st_size
            except OSError:
                continue
            if sz >= MAX_FILE:
                continue
            rel = str(p.relative_to(ROOT)).replace("\\", "/")
            groups.setdefault(top, []).append((rel, sz))
    return groups


def ordered(groups: dict[str, list[tuple[str, int]]]) -> list[tuple[str, list]]:
    out = [(t, groups.pop(t)) for t in TOP_ORDER if t in groups]
    out += sorted(groups.items(), key=lambda kv: -sum(s for _, s in kv[1]))
    return out


def git(args: list[str], check: bool = True) -> subprocess.CompletedProcess:
    return subprocess.run(["git", "-c", "core.quotepath=false",
                           "-c", "core.longpaths=true",
                           "-c", "core.compression=1",
                           "-c", "core.fsync=none",
                           "-c", "core.fsyncObjectFiles=false",
                           "-c", "core.preloadindex=true"] + args,
                          cwd=ROOT, capture_output=True, text=True,
                          encoding="utf-8", errors="replace", check=False)


def chunks(files: list[tuple[str, int]]) -> list[list[tuple[str, int]]]:
    out, cur, cur_b, cur_n = [], [], 0, 0
    for rel, sz in files:
        if cur and (cur_b + sz > CHUNK_BYTES or cur_n + 1 > CHUNK_FILES):
            out.append(cur)
            cur, cur_b, cur_n = [], 0, 0
        cur.append((rel, sz))
        cur_b += sz
        cur_n += 1
    if cur:
        out.append(cur)
    return out


def main() -> int:
    ap = argparse.ArgumentParser()
    ap.add_argument("--apply", action="store_true")
    ap.add_argument("--only", default=None)
    ap.add_argument("--push", action="store_true", default=True)
    args = ap.parse_args()

    groups = candidates()
    tracked = set()
    tree = git(["ls-tree", "-r", "--name-only", "-z", "HEAD"])
    if tree.returncode == 0:
        tracked = {x for x in tree.stdout.split("\0") if x}
    if tracked:
        groups = {t: [(r, s) for r, s in v if r not in tracked] for t, v in groups.items()}
        groups = {t: v for t, v in groups.items() if v}
    ordered_groups = ordered(groups)
    total_n = sum(len(v) for _, v in ordered_groups)
    total_b = sum(s for _, v in ordered_groups for _, s in v)
    print("candidates: %d files, %.2f GiB raw" % (total_n, total_b / 1024**3))
    for top, files in ordered_groups:
        print("  %-42s %8d files %8.2f GiB" % (top, len(files), sum(s for _, s in files) / 1024**3))
    if not args.apply:
        return 0

    work = [(t, f) for t, f in ordered_groups if not args.only or t == args.only]
    if not work:
        print("no group selected", file=sys.stderr)
        return 2

    for top, files in work:
        for i, part in enumerate(chunks(files), 1):
            lst = ROOT / "tools" / "_publish_list.txt"
            lst.parent.mkdir(exist_ok=True)
            lst.write_text("\n".join(r for r, _ in part) + "\n", encoding="utf-8")
            r = git(["add", "-f", "--pathspec-from-file", str(lst)])
            if r.returncode != 0:
                print("add failed:", r.stderr[-2000:], file=sys.stderr)
                return 1
            msg = "全量发布 %s 第 %d 批（%d 文件，%.2f GiB）" % (
                top, i, len(part), sum(s for _, s in part) / 1024**3)
            r = git(["commit", "-q", "-m", msg, "-m",
                     "按 tools/publish_full.py 的发布规则：保留全部可读产物，排除环境依赖、嵌套副本、"
                     "二进制权重与 >=20MB 单文件；>100MB 单文件 GitHub 硬性拒绝。"],
                    )
            if r.returncode != 0 and "nothing to commit" not in (r.stdout + r.stderr):
                print("commit failed:", (r.stdout + r.stderr)[-2000:], file=sys.stderr)
                return 1
            print("committed %s batch %d: %s" % (top, i, msg))
            if args.push:
                r = git(["-c", "credential.helper=wincred", "push", "origin",
                         "HEAD:codex/o0cc-cal-phys"])
                if r.returncode != 0:
                    print("push failed:", (r.stderr or r.stdout)[-3000:], file=sys.stderr)
                    return 1
                r = git(["-c", "credential.helper=wincred", "push", "origin", "HEAD:main"])
                if r.returncode != 0:
                    print("push main failed:", (r.stderr or r.stdout)[-3000:], file=sys.stderr)
                    return 1
                print("  pushed to both refs")
    return 0


if __name__ == "__main__":
    raise SystemExit(main())
