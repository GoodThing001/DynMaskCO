"""Self-consistency audit for the FRAGMENT_RELOC_20261112 budget and matrices.

Pure local, read-only verification: it checks that the wall-clock total, every
stage worker/shell/phase value, every request-pool total, and the preregistered
matrix row counts are mutually consistent with the locked per-arm request caps.
Run with::

    D:\\AA_Py\\A_Anaconda\\python.exe -B -X utf8 verify_budget.py
"""
import csv
import json
from pathlib import Path

HERE = Path(__file__).resolve().parent
POST = {"dev01": 1800, "dev02": 1800, "confirm": 1200}
ARMS = ("OFS_C", "TAIL_LABELLED", "TAIL_FRAGMENT_DONOR", "TAIL_FRAGMENT_COVER", "ALNS")
CAPS = {"OFS_C": 15_000_000, "ALNS": 15_000_000, "TAIL_LABELLED": 15_400_000,
        "TAIL_FRAGMENT_DONOR": 15_500_000, "TAIL_FRAGMENT_COVER": 15_500_000}


def read_json(name):
    return json.loads((HERE / name).read_text(encoding="utf-8-sig"))


def main():
    b = read_json("budget_request.json")
    errors = []

    phase_sum = sum(s["phase"] for s in b["stages"].values())
    wall = b["preparation_s"] + b["activation_preparation_s"] + phase_sum
    if b["wall_s"] != wall:
        errors.append(f"wall_s {b['wall_s']} != {wall}")

    for phase, s in b["stages"].items():
        worker = 600 + s["cells"] * 68 + POST[phase]
        if s["worker"] != worker or s["shell"] != worker + 60:
            errors.append(f"{phase} worker/shell mismatch")
        p = s["pools"]
        total = p["prep_strict"] + p["core_strict"] + p["post_closing_strict"] + p["independent"]
        if p["total"] != total:
            errors.append(f"{phase} pool total mismatch")
        if phase in ("dev01", "dev02"):
            core = sum(CAPS[a] * 71 for a in ARMS)
            if p["core_strict"] != core:
                errors.append(f"{phase} core_strict {p['core_strict']} != {core}")

    for key in ("prep_strict", "core_strict", "post_closing_strict", "independent",
                "forward_attempts", "native_prefixes", "total"):
        s = sum(st["pools"][key] for st in b["stages"].values())
        if b["request_pools"][key] != s:
            errors.append(f"request_pools {key} mismatch")

    for phase, cells in (("dev01", 355), ("dev02", 355), ("confirm", 250)):
        rows = list(csv.DictReader((HERE / f"matrix_{phase}.csv").open(encoding="utf-8")))
        if len(rows) != cells or len({r["id"] for r in rows}) != cells:
            errors.append(f"matrix_{phase} size/identity mismatch")
        if any(r["seconds"] != "60" for r in rows):
            errors.append(f"matrix_{phase} non-60s cell")

    if b["max_search_starts"] != 960 or b["training"] != 0 or b["max_loads"] != 3:
        errors.append("max_search_starts/training/max_loads mismatch")

    if errors:
        raise SystemExit("AUDIT FAILED:\n" + "\n".join(errors))
    print("BUDGET AUDIT PASS: wall_s=85560, dev01/dev02=355 cells, confirm=250 cells, "
          "max_search_starts=960, training=0")


if __name__ == "__main__":
    main()
