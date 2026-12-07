"""Paired development or confirmation decisions, aggregated over geometry."""
from statistics import mean


def contrast(rows,left,right,cases,seeds):
    indexed={(r["case"],r["seed"],r["arm"]):r for r in rows if r["arm"] in (left,right)}
    if len(indexed)!=sum(r["arm"] in (left,right) for r in rows) or set(indexed)!={(c,s,a) for c in cases for s in seeds for a in (left,right)}:
        raise ValueError("Incomplete or duplicate pair")
    paired={}
    values=[]
    for c in cases:
        for s in seeds:
            a,b=indexed[c,s,left],indexed[c,s,right]
            if any(r["status"]!="AUDITED" or not r["endpoint_audit"]["independently_audited"] or not 0<=r["selected_s"]<=60 for r in (a,b)):
                raise ValueError("Missing in-budget audited terminal")
            if a["initial_routes"]!=b["initial_routes"]:raise ValueError("Pair has different initializer")
            values.append(a["U"]);paired[c,s]=a["U"]-b["U"]
    by_geo={c:mean(paired[c,s] for s in seeds) for c in cases}
    worst=min(paired,key=paired.get)
    return dict(left=left,right=right,mean_U=mean(values),mean_delta_U=mean(by_geo.values()),baseline_mean_U=mean(indexed[c,s,right]["U"] for c in cases for s in seeds),
                positive_geometries=sum(v>1e-7 for v in by_geo.values()),total_geometries=len(cases),positive_cells=sum(v>0 for v in values),cells=len(values),
                by_geo=by_geo,by_seed={s:mean(paired[c,s] for c in cases) for s in seeds},
                worst_block=[*worst,paired[worst]],passed=mean(values)>0 and mean(by_geo.values())>0)

