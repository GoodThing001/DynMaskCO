"""Independently replay 60-second fleets and quantify retained construction gains."""
from collections import Counter
import gzip
import json
from pathlib import Path
import sys
import pandas as pd

HERE=Path(__file__).resolve().parent
V2=HERE.parents[1]
sys.path[:0]=list(map(str,(HERE.parent/"fresh",V2/"round163",V2/"round153",V2/"round142",
                           V2.parents[1]/"C-VRP_Cold-chainVehicleRoutingProblem/scripts/static_profit")))
from native_size import ProjectionTask
from report import effect


def main():
    out=HERE/"horizon01"
    config=json.loads((HERE/"online_methods.json").read_text())
    arms=config["arms"]
    panel=[r for r in json.loads((V2/"external_scale01/panel.json").read_text()) if r["N"]==500]
    if json.loads((out/"receipt.json").read_text())["exit"]!="0":
        raise ValueError("Missing a complete search batch")
    rows=[]
    audit=Counter()
    error=0.
    for r in panel:
        case=r["case"]
        task=ProjectionTask(r)
        for seed in (74061,74062):
            cores=set()
            for arm in arms:
                with gzip.open(out/f"{case}_{seed}_{arm}.json.gz","rt") as f:
                    rec=json.load(f)
                if (rec["arm"],rec["case"],rec["seed"],rec["cap_s"])!=(arm,case,seed,60):
                    raise ValueError("Run identity differs")
                h=rec["history"]
                if len(rec["core"])!=1:
                    raise ValueError("Run did not use one CPU")
                cores.add(rec["core"][0])
                previous_t,previous_U=0.,-float("inf")
                for e in h:
                    value=task.evaluate(e["routes"],audit=True)["net_benefit_U"]
                    err=abs(value-e["U"])
                    if err>1e-6 or not previous_t<=e["elapsed_s"]<=60 or value<=previous_U:
                        raise ValueError(f"Strict replay failed in {case}/{arm}")
                    previous_t,previous_U=e["elapsed_s"],value
                    error=max(error,err)
                    audit["states"]+=1
                    audit["routes"]+=len(e["routes"])
                check=next(e["U"] for e in reversed(h) if e["elapsed_s"]<=45)
                if (check,previous_U)!=(rec["snapshots"]["45"],rec["terminal_U"]):
                    raise ValueError("Accepted endpoint or 45-second snapshot differs")
                expected={"distance":"distance","analytic":"greedy","verify8":"oracle"}.get(arm)
                if expected:
                    f=(HERE.parent/"insertion/construct01" if expected=="distance" else HERE/"construct01")/f"{case}_{expected}.json.gz"
                    with gzip.open(f,"rt") as src:
                        if json.load(src)["routes"]!=h[0]["routes"]:
                            raise ValueError("Search received a different opening than the frozen constructor")
                rows.append(dict(N=500,source=r["source"],mother=r["mother"],case=case,seed=seed,arm=arm,kind="fixed",
                                 start_U=h[0]["U"],start_s=rec["construct_s"],U45=check,U60=previous_U,
                                 wall_s=rec["wall_s"],strict_prices=rec["construct_stats"]["candidates"],
                                 extra_prices=rec["construct_stats"].get("counterfactual_prices",0)))
            if len(cores)!=1:
                raise ValueError("Unpaired CPU assignments")
    a=pd.DataFrame(rows)
    a.to_csv(out/"endpoints.csv",index=False)
    effects=[]
    for arm in arms:
        for ref in arms:
            if arm!=ref:
                for field in ("start_U","U45","U60"):
                    effects.append(effect(a,(arm,"fixed"),(ref,"fixed"),field))
    b=pd.DataFrame(effects)
    b.to_csv(out/"effects.csv",index=False)
    relevant=b[(b.right=="distance/fixed")&(b.metric=="U60")]
    selected=relevant[(relevant.wins>=5)&(relevant.GH>0)&(relevant.XLTW>0)].left.str.replace("/fixed","",regex=False).tolist()
    (out/"audit.json").write_text(json.dumps(dict(endpoints=len(rows),max_error_U=error,**audit),indent=2))
    (out/"decision.json").write_text(json.dumps(dict(selected=selected),indent=2))
    print(relevant[["left","mean","GH","XLTW","wins"]].to_string(index=False),selected)


if __name__=="__main__":
    main()
