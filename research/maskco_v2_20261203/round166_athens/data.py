"""Load the original Athens order sheets and their matching directed road matrices."""
from io import BytesIO
import json
from pathlib import Path
from zipfile import ZipFile

import numpy as np
import pandas as pd

HERE = Path(__file__).resolve().parent
PREVIOUS = HERE.parent / "round165"
ARCHIVE = PREVIOUS / "data_scope/original/athens_15310106.zip"
CONFIG = HERE.parents[2] / "C-VRP_Cold-chainVehicleRoutingProblem/configs/static_delivery/publication_model_v1.json"
PAYLOAD_KG = 745.
VOLUME_M3 = 3.65


def read_day(day):
    with ZipFile(ARCHIVE) as archive:
        orders = pd.read_excel(BytesIO(archive.read("orders/orders.xlsx")),sheet_name=f"Day {day}")
        orders = orders.loc[orders.NODE_ID.notna()]
        ids = [0,*orders.NODE_ID.astype(int)]
        if ids != list(range(len(ids))):
            raise ValueError(f"Unexpected source node numbering on day {day}")
        arrays = {}
        for kind in ("distance_matrix","time_matrix_mostlikely","time_matrix_pessimistic","time_matrix_optimistic"):
            path = f"time_and_distance_matrices/day_{day}/{kind}_{day}.xlsx"
            raw = pd.read_excel(BytesIO(archive.read(path)),index_col=0).loc[ids,ids]
            arr = np.ascontiguousarray(raw,dtype=float)
            if not np.isfinite(arr).all() or arr.min()<0 or np.any(np.diag(arr)!=0):
                raise ValueError(f"Invalid road input in {path}")
            arrays[kind.removeprefix("time_matrix_")] = arr
    return orders,arrays


def row_for(day,limit,orders):
    config=json.loads(CONFIG.read_text(encoding="utf-8"))
    config["routing"]["capacity_kg"]=PAYLOAD_KG
    # The project node schema reserves two coordinate columns. Routing uses the author matrices.
    nodes=[[0,None,None,0.,0.,480.,0.]]
    for r in orders.itertuples(index=False):
        nodes.append([int(r.NODE_ID),None,None,float(r.WEIGHT),float(r.EAT),float(r.LAT),float(r.SERVICE_TIME)])
    return dict(case=f"athens_day_{day}",source="Athens_3PL",mother=f"day_{day}",K=limit,
                N=len(orders),nodes=nodes,volume=[0.,*orders.VOLUME.astype(float)],config=config,
                condition=dict(profile="main_Product1",minimum_quality=.8,fleet_limit=limit))
