"""Check that the online selection code reproduces each measured eighteen-customer removal."""
import gzip
import importlib.util
import json
from pathlib import Path
import sys
from types import SimpleNamespace

import numpy as np

HERE = Path(__file__).resolve().parent
V2 = HERE.parents[1]
sys.path[:0] = [str(V2 / "round142"),str(V2 / "round153"),str(V2 / "round163"),
                str(V2.parents[1] / "C-VRP_Cold-chainVehicleRoutingProblem/scripts/static_profit")]
from native_size import ProjectionTask

definition = importlib.util.spec_from_file_location("route_group_online", HERE / "run.py")
online = importlib.util.module_from_spec(definition)
definition.loader.exec_module(online)


def main():
    rows = {r["case"]:r for r in json.loads((V2 / "external_scale01/panel.json").read_text()) if r["N"]==500}
    checked = 0
    for path in sorted((HERE.parent / "route_groups/batch02").glob("*.json.gz")):
        batch = json.load(gzip.open(path,"rt"))
        task = ProjectionTask(rows[batch["case"]])
        distance = np.asarray(task.ins["distance"],np.float64)
        near = np.argsort(distance,axis=1,kind="stable")
        choices = {m:online.Choice(m+"18") for m in ("route","spatial")}
        for p in batch["parents"]:
            for g in p["groups"]:
                anchor = g["ids"][0]
                rng = SimpleNamespace(integers=lambda low,high:anchor)
                generated = choices[g["mode"]](rng,near,None,distance,p["routes"])
                if generated!=g["ids"]:
                    raise ValueError(f"Online and diagnostic group order differ in {batch['case']}")
                checked += 1
    if checked!=512:
        raise ValueError("Missing group replay")
    print(f"{checked} online group memberships and orders match the fixed-parent diagnostic.")


if __name__=="__main__":
    main()
