"""Project nested cold-chain sizes from the same admitted XTW source files."""
import json
import math
from pathlib import Path
import sys

from prepare_p8 import read

HERE = Path(__file__).resolve().parent
PANEL = HERE.parent/"unified_external_20261120/new_panel"
SIZES = (50,100,200,500)


def main():
    root = next(p for p in HERE.parents if (p/"CC_Compare/configs/methods.json").is_file())
    ext = root/"C-VRP_Cold-chainVehicleRoutingProblem"
    sys.path[:0] = [str(PANEL),str(ext/"comparisons/static_coldchain/adapters")]
    import build_panel
    from publication_model_v1_strict import PublicationModel, load_config

    config = load_config()
    phases = read(HERE/"wall01/wall_panel.json")
    cases = [item["case"] for item in phases if item["source"]=="XTW"]
    records = []
    for case in cases:
        n = int(case.split("_")[1][1:])
        file = f"XTW-n{n}.vrp"
        name, cap, rows = build_panel.panel.archives.xtw((PANEL/"raw"/file).read_bytes())
        if [v[0] for v in rows] != list(range(n)) or name != f"XTW-n{n}":
            raise ValueError(f"Unexpected raw XTW identity {file}")
        for size in SIZES:
            _,_,nodes,geometry,url = build_panel.projection(
                case.replace("p100",f"p{size}"),"XTW",cap,rows[0],rows[1:size+1],build_panel.URLS[file])
            if size==100 and nodes!=read(PANEL/"inputs"/f"{case}.json")["nodes"]:
                raise ValueError(f"100-customer nodes differ from locked comparison {case}")
            unavailable = []
            for start in range(1,size+1,100):
                local = [[index,*row[1:]] for index,row in enumerate([nodes[0],*nodes[start:min(size+1,start+100)]])]
                dist = [[math.dist(a[1:3],b[1:3]) for b in local] for a in local]
                model = PublicationModel(dict(nodes=local,distance=dist),config,"main_Product1",.8)
                unavailable.extend(start+j-1 for j in range(1,len(local)) if not model.route((j,)).feasible)
            records.append(dict(parent=case,customer_count=size,source=file,url=url,nodes=nodes,
                                geometry=geometry,unserviceable_customers=unavailable))
            print(case,size,len(unavailable),flush=True)
    with (HERE/"p10_nested_xtw.json").open("x",encoding="utf8") as stream:
        json.dump(records,stream,allow_nan=False)


if __name__ == "__main__":
    main()
