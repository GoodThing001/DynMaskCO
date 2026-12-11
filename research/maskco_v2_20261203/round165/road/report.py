"""Rebuild road matrices from the author files and audit strictly vehicle-capped incumbents."""
import csv
from functools import lru_cache
import gzip
import json
from pathlib import Path
import sys
import numpy as np
import pandas as pd

HERE=Path(__file__).resolve().parent
sys.path.insert(0,str(HERE.parent/"field"))
from road_time import matrices,road_model,score_fleet,ProjectionTask


def main(name):
    folder=HERE/name
    pilot=name.startswith("pilot") or name=="cap_gate01"
    capped=name.startswith("cap_")
    ablation=name=="cap_ablation01"
    panel={r["case"]:r for r in json.loads((HERE/"panel.json").read_text())}
    records=[]
    sources={}
    states=route_count=0
    error=0.
    for path in sorted(folder.glob("*.json.gz")):
        with gzip.open(path,"rt") as f:
            raw=json.load(f)
        row=panel[raw["case"]]
        if row["case"] not in sources:
            mins,k=matrices(row)
            road=road_model(row,mins)
            road.route=lru_cache(maxsize=16000)(road.route)
            sources[row["case"]]=road,ProjectionTask(row),k
        road,geom,k=sources[row["case"]]
        if k!=row["K"] or raw["source_vehicle_limit"]!=k:
            raise ValueError("Vehicle count differs from the source file")
        history=raw["history"]
        least=raw["least_vehicles_state"]
        previous_u,previous_t=-float("inf"),0.
        for i,event in enumerate(history+([least] if least else [])):
            routes=event["routes"]
            if sorted(v for route in routes for v in route)!=list(range(1,row["N"]+1)):
                raise ValueError("Mandatory road coverage differs")
            scored=score_fleet(routes,road,geom)
            if not scored["fleet_feasible"] or event["elapsed_s"]>raw["cap_s"] or event["used_vehicles"]!=len(routes):
                raise ValueError("Returned road fleet fails time or route feasibility")
            delta=abs(scored["road_time_with_geometric_distance_U"]-event["U"])
            error=max(error,delta)
            per_route=[road.route(tuple(line)) for line in routes]
            if (delta>1e-6 or abs(scored["geom_km"]-event["distance_km"])>1e-6 or
                    abs(scored["moving_minutes"]-event["road_minutes"])>1e-6 or
                    abs(sum(r.quality_loss_value for r in per_route)-event["quality_loss_value_U"])>1e-6 or
                    abs(sum(r.refrigeration_cost for r in per_route)-event["refrigeration_cost_U"])>1e-6):
                raise ValueError("Road score or kilometres disagree")
            if i<len(history):
                if len(routes)>k or event["U"]<=previous_u or event["elapsed_s"]<previous_t:
                    raise ValueError("Ineligible submission")
                previous_u,previous_t=event["U"],event["elapsed_s"]
            states+=1
            route_count+=len(routes)
        end=history[-1] if history else {}
        r={key:raw[key] for key in ("N","source","case","mother","seed","arm","construct_s","construct_U",
                                     "construct_vehicles","cap_s","wall_s","source_vehicle_limit")}
        r.update(core=raw["core"][0],eligible=bool(history),accepted=len(history),end_U=end.get("U"),
                 end_vehicles=end.get("used_vehicles"),min_vehicles=least.get("used_vehicles") if least else None,
                 first_feasible_s=history[0]["elapsed_s"] if history else None,km=end.get("distance_km"),
                 drive_min=end.get("road_minutes"),cold_U=end.get("refrigeration_cost_U"),quality_loss_U=end.get("quality_loss_value_U"))
        for t in (15,30,45,60):
            if t<=raw["cap_s"]:
                r[f"U{t}"]=next((v["U"] for v in reversed(history) if v["elapsed_s"]<=t),None)
        records.append(r|raw["search"])
        if capped:
            for opening in raw["openings"]:
                for key in ("U","vehicles","elapsed_s"):
                    records[-1][f"{opening['origin']}_{key}"]=opening[key]
            records[-1]["opening_selected"]=raw["opening_selected"]
    frame=pd.DataFrame(records)
    sizes={100,500,1000}
    expected={(r["case"],s,a) for r in panel.values()
              if not pilot or r["mother"]=="pb-0068"
              for s in ((74121,) if pilot else (74131,74132))
              for a in (("dual_open",) if ablation else ("K_V2",) if capped else ("V2","cached_ALNS"))}
    keys={(r["case"],r["seed"],r["arm"]) for r in records}
    if keys!=expected or len(frame)!=len(expected) or set(frame.N)!=sizes:
        raise ValueError("Incomplete road benchmark")
    if frame.groupby(["case","seed"]).core.nunique().max()!=1:
        raise ValueError("Road arms used different CPUs")
    frame.to_csv(folder/"endpoints.csv",index=False)
    if capped:
        baseline=pd.read_csv(HERE/("pilot01" if pilot else "main01")/"endpoints.csv")
        frame=pd.concat([frame,baseline],ignore_index=True)
        if ablation:
            bound=pd.read_csv(HERE/"cap_main01/endpoints.csv")
            opening_columns=[f"{opening}_{key}" for opening in ("nearest","economic") for key in ("U","vehicles")]
            keys=["case","seed"]
            recorded=frame[frame.arm=="dual_open"].set_index(keys).sort_index()
            expected_openings=bound.set_index(keys).sort_index()
            if (np.abs(recorded[opening_columns]-expected_openings[opening_columns]).max().max()>1e-6 or
                    not (recorded.opening_selected==expected_openings.opening_selected).all()):
                raise ValueError("Compared searches received different candidate openings")
            frame=pd.concat([frame,bound],ignore_index=True)
        if not pilot and frame.groupby(["case","seed"]).core.nunique().max()!=1:
            raise ValueError("Capped search used a different physical CPU")
    effects=[]
    groups=[("all",frame)]
    if capped and not pilot:
        groups.extend([("development",frame[frame.mother=="pb-0068"]),
                       ("independent",frame[frame.mother!="pb-0068"])])
    comparisons=([("K_V2","dual_open"),("dual_open","V2"),("dual_open","cached_ALNS")] if ablation else
                 [("K_V2","V2"),("K_V2","cached_ALNS")] if capped else [("V2","cached_ALNS")])
    for scope,subset in groups:
        for n,g in subset.groupby("N"):
            for t in ((30,) if pilot else (45,60)):
                wide=g.pivot(index=["mother","seed"],columns="arm",values=f"U{t}")
                for arm,ref in comparisons:
                    d=(wide[arm]-wide[ref]).dropna()
                    m=d.groupby("mother").mean()
                    complete=m[d.groupby("mother").count()==(1 if pilot else 2)]
                    effects.append(dict(scope=scope,N=n,t=t,arm=arm,reference=ref,blocks=len(wide),
                                        arm_feasible=int(wide[arm].count()),reference_feasible=int(wide[ref].count()),
                                        paired=len(d),complete_mothers=len(complete),mean_delta_U=complete.mean(),
                                        wins=(complete>.01).sum(),ties=(complete.abs()<=.01).sum(),losses=(complete<-.01).sum()))
    pd.DataFrame(effects).to_csv(folder/"effects.csv",index=False)
    audit=dict(endpoints=len(records),states=states,route_occurrences=route_count,max_U_error=error,
               independent_source_matrices=len(sources))
    (folder/"audit.json").write_text(json.dumps(audit,indent=2))
    print(json.dumps(audit),flush=True)
    print(pd.DataFrame(effects).to_string(index=False),flush=True)


if __name__=="__main__":
    main(sys.argv[1])
