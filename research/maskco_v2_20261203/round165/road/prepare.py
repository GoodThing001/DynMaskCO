"""Admit only the registered field projections and map the original OSRM arcs."""
import json
from pathlib import Path
import sys
import numpy as np

HERE = Path(__file__).resolve().parent
FIELD = HERE.parent / "field"
sys.path.insert(0, str(FIELD))
from road_time import matrices


if __name__ == "__main__":
    rows = json.loads((FIELD / "panel.json").read_text())
    data, panel = {}, []
    for r in rows:
        travel, cap = matrices(r)
        if not np.isfinite(travel).all() or np.any(travel < 0):
            raise ValueError("Nonfinite or negative operating travel time")
        data[r["case"]] = travel
        panel.append({k:r[k] for k in ("case","mother","N","nodes","condition","config","source")} | {"K":cap})
    np.savez_compressed(HERE / "minutes.npz", **data)
    (HERE / "panel.json").write_text(json.dumps(panel,separators=(",",":")))
    print([(r["case"],r["K"]) for r in panel])
