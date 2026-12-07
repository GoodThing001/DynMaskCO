"""Measure customer coordinate reuse across source-matched development and test geometries."""
from collections import Counter
import json
from pathlib import Path
import sys
from zipfile import ZipFile

import prepare_holdouts as sources

HERE = Path(__file__).resolve().parent
EXT = HERE.parents[3] / "C-VRP_Cold-chainVehicleRoutingProblem"
def locations(nodes):
    return Counter(tuple(float(x) for x in r[1:3]) for r in nodes[1:101])

def overlap(previous, heldout):
    out = {}
    for case, coords in heldout.items():
        shared, other = max((sum((coords & old).values()), name) for name, old in previous.items())
        out[case] = dict(most_similar=other, shared_customers=shared)
    return out

def main():
    sys.path.insert(0,str(EXT/"scripts/static_profit"))
    import profit_core as core
    model = core.load_config()
    fold = core.fold_definition(0)
    def local(case):
        return locations(core.load_original(case,model)["nodes"])
    panels = {}
    panels["VRPTWQ-C1"] = overlap({c:local(c) for c in fold["train"]+fold["validation"]},
                                    {c:local(c) for c in fold["test"]})
    prev = {}
    for path in sources.B.glob("**/originals/XTW-n*.vrp"):
        name,_,nodes=sources.xtw(path.read_bytes())
        prev[name]=locations(nodes)
    new = {}
    for path in (HERE/"validation_sources").glob("XTW-n*.vrp"):
        name,_,nodes=sources.xtw(path.read_bytes())
        new[name]=locations(nodes)
    panels["XTW-p100"] = overlap(prev,new)
    with ZipFile(sources.OLD/"sources/homberger200.zip") as z:
        prev={f"{g}_2_{i}":locations(sources.gh(z.read(f"{g}_2_{i}.TXT"))[1]) for g in sources.GROUPS for i in (1,2)}
    new={p.stem:locations(sources.gh(p.read_bytes())[1]) for p in (HERE/"validation_sources").glob("*.TXT")}
    panels["GH-p100"] = overlap(prev,new)
    if [len(panels[k]) for k in ("VRPTWQ-C1","XTW-p100","GH-p100")] != [5,10,12]:
        raise ValueError("Unexpected number of held-out case sources")
    (HERE/"coordinate_overlap.json").write_text(json.dumps(panels,indent=2),encoding="utf8")
    print({k:(min(x["shared_customers"] for x in v.values()),max(x["shared_customers"] for x in v.values())) for k,v in panels.items()})

if __name__=="__main__":main()
