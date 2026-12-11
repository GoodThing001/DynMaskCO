"""Project compatible single-depot delivery prefixes using the frozen cold-chain units."""
from collections import Counter
import gzip
import json
import math
from pathlib import Path
import sys

HERE = Path(__file__).resolve().parent
V2 = HERE.parents[1]
sys.path.insert(0, str(V2 / "round164"))
import panel as prior
from freight_admission import arc


def main():
    assets = HERE.parent / "data_scope"
    inventory = json.loads((assets / "source_files.json").read_text())
    cfg = prior.load_config()
    rows, details, regions, coords = [], [], [], {}
    for meta in inventory["cases"]:
        path = assets / "original" / Path(meta["member"]).name
        with gzip.open(path,"rt") as stream:
            data = json.load(stream)
        name = data["name"]
        depot = data["locations"][data["vehicles"][0]["start_location"]]
        hub = (depot["lat"],depot["lng"])
        count = len(data["visits"])
        region = next((label for label,other in regions if arc(hub,other)[0]<5), name)
        if region == name:
            regions.append((name,hub))
        shifts = meta["shifts"]
        cap = data["vehicles"][0]["capacity"]
        if len(shifts) != 1 or None in shifts[0]:
            details.append(dict(mother=name,status="excluded",reason="No common bounded depot shift"))
            continue
        if not isinstance(cap,dict) or len(cap)!=1 or min(cap.values())<=0:
            raise ValueError(f"Unsupported registered capacity field in {name}")
        key, capacity = next(iter(cap.items()))
        start, end = shifts[0]
        # Time is minutes since start-of-day for these source shifts.
        origin = math.floor(start/86400)*86400
        nodes = [[0,0.,0.,0.,(start-origin)/60,(end-origin)/60,0.]]
        located = []
        for i,visit in enumerate(data["visits"],1):
            place = data["locations"][visit["location"]]
            ll = place["lat"],place["lng"]
            located.append(ll)
            radius,bearing = arc(hub,ll)
            windows = visit["time_windows"]
            if len(windows)>1 or set(visit["demand"])!={key} or visit["demand"][key]<0:
                raise ValueError(f"Unsupported customer fields in {name}/{visit['id']}")
            w = windows[0] if windows else {}
            low = start if w.get("start") is None else w["start"]
            high = end if w.get("end") is None else w["end"]
            nodes.append([i, radius*math.sin(bearing),radius*math.cos(bearing),20000*visit["demand"][key]/capacity,
                          (low-origin)/60,(high-origin)/60,visit["duration"]/60])
        coords[name] = Counter(located)
        for n in (100,500,1000):
            if n > count:
                details.append(dict(mother=name,N=n,status="unavailable",reason="Fewer than N published visits"))
                continue
            provenance = dict(member=meta["member"], source_revision=inventory["commit"], raw_customers=count,
                              role="operational_transfer", depot_region=region, raw_capacity=cap, shift_s=shifts[0])
            try:
                row = prior.projection("Routific",name,nodes[:n+1],cfg,provenance)
            except ValueError as error:
                if "Infeasible mandatory singleton" not in str(error):
                    raise
                details.append(dict(mother=name,N=n,status="excluded",reason=str(error)))
                continue
            row["case"]=f"field_{name}_p{n}"
            rows.append(row)
            details.append(dict(mother=name, region=region,N=n,status="admitted",source_customers=count,
                                nominal_load_kg=sum(v[3] for v in nodes[1:n+1]),distinct_loads=len({v[3] for v in nodes[1:n+1]}),
                                initial_routes=len(row["initial_routes"]),initial_U=row["initial_U"]))
    overlaps = {f"{a}/{b}":sum((coords[a]&coords[b]).values()) for a in coords for b in coords if a<b}
    (HERE / "panel.json").write_text(json.dumps(rows,allow_nan=False),encoding="utf-8")
    (HERE / "admission.json").write_text(json.dumps(dict(cases=details,exact_coordinate_overlap=overlaps),indent=2))
    print([(r["mother"],r.get("N"),r["status"]) for r in details])


if __name__=="__main__":
    main()
