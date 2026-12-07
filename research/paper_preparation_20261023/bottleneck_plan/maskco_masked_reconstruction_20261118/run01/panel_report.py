"""Evaluate complete geometry-paired panels. A missing or failed run has no score."""
from statistics import mean


def paired_summary(rows, cases, seeds, arms):
    indexed={(r["case"],r["seed"],r["arm"]):r for r in rows}
    expected={(c,s,a) for c in cases for s in seeds for a in arms}
    if (set(indexed)!=expected or len(rows)!=len(expected) or
        any(r.get("status")!="AUDITED" for r in rows)):
        raise ValueError("Incomplete panel")
    for case in cases:
        for seed in seeds:
            if len({round(indexed[case,seed,a]["initial_U"],7) for a in arms})!=1:
                raise ValueError("Paired initial scores differ")
    def delta(a,b):
        obs={(c,s):indexed[c,s,a]["U"]-indexed[c,s,b]["U"] for c in cases for s in seeds}
        geom={c:mean(obs[c,s] for s in seeds) for c in cases}
        worst=min(obs,key=obs.get)
        return dict(mean_U=mean(geom.values()),positive=sum(v>1e-7 for v in geom.values()),
                    geometries=geom,seeds={s:mean(obs[c,s] for c in cases) for s in seeds},
                    worst_geometry=min(geom,key=geom.get),worst_block=[*worst,obs[worst]])
    pairs={"BALANCED-BASE":delta("BALANCED","BASE")}
    if "DIST" in arms:
        pairs["BALANCED-DIST"]=delta("BALANCED","DIST")
        pairs["BASE-DIST"]=delta("BASE","DIST")
    base=pairs["BALANCED-BASE"]
    passed=base["mean_U"]>=25 and base["positive"]>=7
    if "DIST" in arms:
        passed=passed and pairs["BALANCED-DIST"]["mean_U"]>0
    else:
        passed=passed and min(base["seeds"].values())>0
    return dict(status="COMPLETE",pass_gate=passed,cells=len(rows),pairs=pairs,
                arm_means={a:{k:mean(r[k] for r in rows if r["arm"]==a)
                           for k in ("U","iterations","forward_s","cpu_s","requests","misses")} for a in arms})

