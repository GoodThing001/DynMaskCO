"""Geometry-balanced recall of ALNS-only customer links."""
from pathlib import Path
import json
from statistics import mean
from collections import defaultdict

HERE=Path(__file__).resolve().parent
def read(p):return json.loads(p.read_text())
def main():
    directory=HERE/"results/pairdiag01"
    run=read(directory/"status.json")
    if run["failed"] or run["complete"]!=26:raise ValueError("Incomplete edge panel")
    data=read(HERE.parent/"maskco_cross_dataset_20261119/matrix.json")["cases"]
    rows=[read(directory/"out"/f"{i}.json") for i in range(26)]
    out={}
    for ds in sorted({m["dataset"] for m in data.values()}):
        out[ds]={}
        for anchor in ("initial","distance_endpoint"):
            geo=defaultdict(list);n=0
            for rec in rows:
                m=data[rec["case"]]
                if m["dataset"]!=ds:continue
                available=[r for r in rec["observations"] if r["anchor"]==anchor]
                n+=len(available)
                if available:
                    geo[m["geometry"]].append([mean(r[method][k] for r in available) for method in ("learned","distance") for k in range(3)])
            if not geo:
                out[ds][anchor]=dict(opportunities=n);continue
            averages=[mean(mean(r[k] for r in g) for g in geo.values()) for k in range(6)]
            out[ds][anchor]=dict(learned=averages[:3],distance=averages[3:],opportunities=n,geometries=len(geo))
    (HERE/"pair_diagnosis.json").write_text(json.dumps(out,indent=2))
    for ds,v in out.items():
        print(ds,[(a,r["opportunities"],[round(x,3) for x in r.get("learned",[])],[round(x,3) for x in r.get("distance",[])]) for a,r in v.items()])
if __name__=="__main__":main()
