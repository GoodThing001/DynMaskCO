"""Measure deletable categories in the working tree (no deletion here)."""
import os
from pathlib import Path

ROOT = Path(r"D:\PyCharm_\MASKCO-Main")
PATTERNS = {
    "site-packages": ("site-packages",),
    "node_modules": ("node_modules",),
    "mingw64_toolchain": ("mingw64", "mingw32"),
    "_bverify_pinned": ("_bverify_pinned",),
    "__pycache__": ("__pycache__",),
    "dot_caches": (".mypy_cache", ".pytest_cache", ".ruff_cache"),
}
buckets = {k: [0, 0] for k in PATTERNS}
tmp = [0, 0]
v2 = {}
for dirpath, dirnames, filenames in os.walk(ROOT):
    dirnames[:] = [d for d in dirnames if d != ".git"]
    rel_dir = os.path.relpath(dirpath, ROOT).replace("\\", "/")
    low = rel_dir.lower()
    hit = None
    for name, pats in PATTERNS.items():
        if any(("/" + p + "/") in ("/" + low + "/") for p in pats):
            hit = name
            break
    if hit:
        dirnames[:] = []
        n = b = 0
        for d2, _, fs in os.walk(dirpath):
            for f in fs:
                try:
                    sz = (Path(d2) / f).stat().st_size
                except OSError:
                    continue
                n += 1
                b += sz
        buckets[hit][0] += n
        buckets[hit][1] += b
        continue
    if low == "tmp" or low.startswith("tmp/"):
        for f in filenames:
            try:
                tmp[1] += (Path(dirpath) / f).stat().st_size
            except OSError:
                pass
            tmp[0] += 1
    if rel_dir.startswith("research/maskco_v2_20261203/round"):
        key = rel_dir.split("/")[2]
        agg = v2.setdefault(key, [0, 0])
        for f in filenames:
            try:
                sz = (Path(dirpath) / f).stat().st_size
            except OSError:
                continue
            agg[0] += 1
            agg[1] += sz

print("== deletable (regenerable/duplicate) ==")
tot_n = tot_b = 0
for k, (n, b) in buckets.items():
    tot_n += n
    tot_b += b
    print("%-20s %9d files %9.2f GiB" % (k, n, b / 1024**3))
print("%-20s %9d files %9.2f GiB" % ("tmp/", tmp[0], tmp[1] / 1024**3))
print("TOTAL %d files %.2f GiB" % (tot_n + tmp[0], (tot_b + tmp[1]) / 1024**3))
print("\n== maskco_v2 rounds (files, GiB) ==")
for k in sorted(v2):
    n, b = v2[k]
    print("%-10s %7d files %8.2f GiB" % (k, n, b / 1024**3))
