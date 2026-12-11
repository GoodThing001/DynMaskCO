"""Prepare paired cross-scale development projections from published routing instances."""
import json
from pathlib import Path
import subprocess
import sys
from zipfile import ZipFile

HERE = Path(__file__).resolve().parent
V2 = HERE.parent
STUDIES = V2.parent / "paper_preparation_20261023/bottleneck_plan"
sys.path[:0] = [str(V2/"round153"),str(V2/"round142"),
                str(V2.parents[1]/"C-VRP_Cold-chainVehicleRoutingProblem/scripts/static_profit"),
                str(STUDIES/"maskco_heatmap_calibration_20261119")]
from native_size import ProjectionTask, specialize
from prepare_holdouts import gh, xtw
from profit_core import nearest_neighbour_witness
from publication_model_v1_strict import load_config

def mothers():
    with ZipFile(STUDIES/"unified_external_20261120/new_panel/raw/homberger1000.zip") as archive:
        names = {Path(p).name.upper():p for p in archive.namelist()}
        for family in ("C1","R1","RC1","R2"):
            member = names[f"{family}_10_1.TXT"]
            yield "GH",Path(member).stem, *gh(archive.read(member))
    for dim in (1421,1468,1514,1561):
        member = f"XLTW-Test-n{dim}.vrp"
        raw = subprocess.check_output(["tar","-xOf",str(V2/"confirmation500_01/XLTW-Test.7z"),member])
        name,capacity,rows = xtw(raw)
        yield "XLTW",name,capacity,rows

def main():
    panel = []
    for source,mother,cap,rows in mothers():
        if len(rows)<1001 or [r[0] for r in rows]!=list(range(len(rows))):
            raise ValueError(mother)
        scale = 1440/rows[0][5]
        for n in (100,500,1000):
            nodes = [[i,r[1]*scale,r[2]*scale,20000*r[3]/cap,r[4]*scale,r[5]*scale,r[6]*scale]
                     for i,r in enumerate(rows[:n+1])]
            row = dict(case=f"{mother}_p{n}",mother=mother,source=source,N=n,nodes=nodes,config=load_config(),
                       condition=dict(profile="main_Product1",minimum_quality=.8,value_multiplier=1,
                                      customer_count=n,fleet_limit=n),raw_customer_count=len(rows)-1)
            task = ProjectionTask(row)
            witness = specialize(nearest_neighbour_witness,[("range(1, 101)",f"range(1, {n+1})")],
                                 nearest_neighbour_witness.__globals__.copy())
            row["initial_routes"] = [r.route for r in witness(task.model,True)]
            row["initial_U"] = task.evaluate(row["initial_routes"],audit=True)["net_benefit_U"]
            panel.append(row)
            print(row["case"],len(row["initial_routes"]),flush=True)
    (HERE/"panel.json").write_text(json.dumps(panel,allow_nan=False),encoding="utf8")

if __name__=="__main__":
    main()
