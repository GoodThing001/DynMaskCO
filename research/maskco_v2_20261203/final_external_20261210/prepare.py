"""Compose the already registered benchmark instances without altering their data."""
import json
from pathlib import Path
import sys


HERE = Path(__file__).resolve().parent
V2 = HERE.parent
ROUND = V2 / "round165"
sys.path.insert(0, str(V2 / "round169_solomon_full"))
from full_panel import panel


def main():
    keys = ("case", "source", "mother", "N", "config", "nodes", "condition")
    rows = []
    for name, group in (("fresh", "XLTW"), ("field", "Routific几何"), ("extended", "XLTW独立500")):
        raw = json.loads((ROUND / name / "panel.json").read_text(encoding="utf-8"))
        rows.extend(dict({k: r[k] for k in keys}, group=group) for r in raw)
    rows.extend(dict({k: r[k] for k in keys}, group="Solomon", family=r["mother"],
                     geometry=r["geometry"], fold0_training=r["fold0_training"], fold0_validation=r["fold0_validation"])
                for r in panel())
    assert len(rows) == len(set(r["case"] for r in rows)) == 121
    path = HERE / "panel.json"
    path.write_text(json.dumps(rows, allow_nan=False, ensure_ascii=False), encoding="utf-8")
    print(f"{len(rows)} cases, {path.stat().st_size:,} bytes")


if __name__ == "__main__":
    main()
