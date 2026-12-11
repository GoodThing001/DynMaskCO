"""Prepare original-case metadata and the admitted directed operating matrices."""
import json
from pathlib import Path
import sys

import numpy as np


HERE = Path(__file__).resolve().parent
V2 = HERE.parent
sys.path.insert(0,str(V2.parents[1]/"C-VRP_Cold-chainVehicleRoutingProblem/scripts/static_profit"))
sys.path.insert(0, str(V2/"round166_athens"))
from data import read_day, row_for
sys.path.insert(0, str(V2/"round153"))
sys.path.insert(0, str(V2/"round142"))
from native_size import ProjectionTask, sized_evaluator


def economics(model):
    return dict(rate=model.rate, minimum=model.minimum, price=model.price, cold=model.cold)


def main():
    original = V2/"round165/road"
    previous = V2/"final_external_20261210"
    rows = json.loads((previous/"panel.json").read_text(encoding="utf-8"))
    matrix = {}
    for r in rows:
        r["source_case"] = r["case"]
        r["K"] = min(int(r["condition"]["fleet_limit"]),r["N"])
        r["economy"] = economics(ProjectionTask(r).model)
    with np.load(original/"minutes.npz") as data:
        for r in json.loads((original/"panel.json").read_text(encoding="utf-8")):
            case=r["case"]
            r["economy"]=economics(ProjectionTask(r).model)
            r.update(case="road_"+case,source_case=case,group="Routific道路限车")
            r["condition"]["fleet_limit"]=r["K"]
            matrix[r["case"]+"_minutes"]=data[case]
            rows.append(r)
    for day in range(1,10):
        orders,data=read_day(day)
        r=row_for(day,4,orders)
        model,_=sized_evaluator(r["N"])
        ins=dict(name=r["case"],nodes=r["nodes"],distance=data["distance_matrix"])
        r["economy"]=economics(model(ins,r["config"],r["condition"]["profile"],r["condition"]["minimum_quality"]))
        r.update(case="road_"+r["case"],source_case=r["case"],group="雅典四车",volume_limit_m3=3.65)
        matrix[r["case"]+"_km"]=data["distance_matrix"]
        matrix[r["case"]+"_minutes"]=data["mostlikely"]
        rows.append(r)
    assert len(rows)==len({r["case"] for r in rows})==141
    (HERE/"panel.json").write_text(json.dumps(rows,ensure_ascii=False,allow_nan=False),encoding="utf-8")
    np.savez_compressed(HERE/"roads.npz",**matrix)
    print(f"Registered {len(rows)} cases and {len(matrix)} directed road arrays")


if __name__=="__main__":
    main()
