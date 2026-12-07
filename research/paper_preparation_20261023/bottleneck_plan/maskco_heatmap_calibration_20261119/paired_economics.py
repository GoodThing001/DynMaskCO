"""Decompose locked route differences into the three terms of the profit objective."""
from pathlib import Path
import json
from statistics import mean

from mechanism_summary import source_means

HERE=Path(__file__).resolve().parent
def read(path):
    return json.loads(path.read_text(encoding="utf8"))

def main():
    folder=HERE/"results/confirm01"
    audit=read(folder/"independent_audit.json")
    if audit["endpoints"]!=891 or audit["status"]!="PASS":
        raise ValueError("Complete independent audit required")
    method=read(HERE/"locked_method.json")["candidate"]
    plan=read(HERE/"confirm01.json")
    meta=read(HERE/"heldout_sources.json")["cases"]
    pairs={}
    for i,b in enumerate(plan["blocks"]):
        arms=read(folder/"out"/f"{i}.json")["arms"]
        h,d=arms[method]["endpoint"],arms[method+"_D"]["endpoint"]
        def distance_cost(r):
            return r["equivalent_loss_cost_U"]-r["quality_loss_value_U"]-r["refrigeration_cost_U"]
        delta=dict(profit=h["net_benefit_U"]-d["net_benefit_U"],
                   quality=d["quality_loss_value_U"]-h["quality_loss_value_U"],
                   distance=distance_cost(d)-distance_cost(h),
                   cooling=d["refrigeration_cost_U"]-h["refrigeration_cost_U"],
                   vehicles=h["used_vehicles"]-d["used_vehicles"])
        if abs(delta["profit"]-delta["quality"]-delta["distance"]-delta["cooling"])>1e-6:
            raise ValueError("Pairwise profit identity differs")
        pairs[b["case"],b["seed"]]=delta
    cases={c:{k:mean(v[k] for (a,_),v in pairs.items() if a==c) for k in next(iter(pairs.values()))}
           for c in meta}
    outcomes={}
    for ds in {m["dataset"] for m in meta.values()}:
        candidates={p:v for p,v in pairs.items() if meta[p[0]]["dataset"]==ds}
        worst=min(candidates,key=lambda p:candidates[p]["profit"])
        outcomes[ds]=dict(case=worst[0],seed=worst[1],**candidates[worst])
    output=dict(sources=source_means(cases,meta),worst=outcomes,c1_variants={c:v for c,v in cases.items() if c.startswith("c1")})
    (folder/"paired_economics.json").write_text(json.dumps(output,indent=2),encoding="utf8")
    print(json.dumps(output,indent=2))
if __name__=="__main__":main()
