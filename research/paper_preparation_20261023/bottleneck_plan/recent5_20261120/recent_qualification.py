"""Accept the technical run only when every new solver actually generated a route set."""
from collections import defaultdict
from pathlib import Path
import json
import sys

HERE=Path(__file__).resolve().parent
read=lambda p:json.loads(p.read_text(encoding="utf8"))
ARMS={"RouteFinder","CaDA","MVMoE","RRNCO","PyVRP","ORDER_SPLIT"}


def main(phases):
    matched={}
    for phase in phases:
        cfg=read(HERE/f"{phase}.json")
        root=HERE/"results"/phase
        status=read(root/"status.json")
        if not status["end"] or status["failed"] or status["complete"]!=len(cfg["blocks"]):
            raise ValueError("Incomplete host acceptance")
        for j,b in enumerate(cfg["blocks"]):
            for m in b["methods"]:
                r=read(root/f"out/{j}_{m}.json")
                matched[b["case"],m]=(phase,r,cfg["seconds"])
    bycase=defaultdict(dict);stats=[]
    for (case,arm),(phase,r,budget) in matched.items():
        ext=r.get("adapter",{})
        n=ext.get("strict_feasible",ext.get("audited_in_time",ext.get("decoded_fleets",r.get("forwards",0))))
        if not (r["case"]==case and r["method"]==arm and n>0 and r["selected_s"]<=budget and
                r["status"]=="AUDITED" and r["endpoint"]["independently_audited"] and len(r["cpu"])==1):
            raise ValueError((phase,case,arm,n,r["status"]))
        bycase[case][arm]=(r["initial_routes"],r["initial_U"])
        stats.append(dict(case=case,method=arm,phase=phase,proposals_or_maskco_forwards=n))
    if len(bycase)!=3 or any(set(group)!=ARMS or len({json.dumps(v) for v in group.values()})!=1 for group in bycase.values()):
        raise ValueError("Unmatched technical comparison")
    summary=dict(status="PASS",methods=6,development_cases=3,cells=len(stats),rows=stats)
    (HERE/"qualification.json").write_text(json.dumps(summary,indent=2),encoding="utf8")
    print(summary["status"],len(stats))


if __name__=="__main__":main(sys.argv[1:])
