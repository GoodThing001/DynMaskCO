"""Recompute endpoints and compare full paired blocks at the geometry level."""
from collections import defaultdict
import csv
import json
from pathlib import Path
from statistics import mean
import sys

HERE=Path(__file__).resolve().parent
ROOT=next(p for p in HERE.parents if (p/"CC_Compare").is_dir())
M=json.loads((HERE/"matrix.json").read_text(encoding="utf8"))
EPS=1e-6
SEEDS=M["seeds"]
RANKED=M["ranked"]
METHODS=RANKED+M["ablations"]
SOURCES=["VRPTWQ-C2","XTW-p100","GH-p100"]

def validate(directory):
    sys.path.insert(0,str(ROOT/"C-VRP_Cold-chainVehicleRoutingProblem/scripts/static_profit"))
    sys.path.insert(0,str(HERE.parent/"current_state_economic_plan_20261117/B"))
    import profit_core as core
    import xtw_adapter
    import experiment_scope as scope
    xtw_adapter.install(dict(M,paths=dict(workspace=str(HERE))))
    status=json.loads((directory/"status.json").read_text())
    grid={(c,s,m) for c in M["cases"] for s in SEEDS for m in METHODS}
    if status["failed"] or not status["end"] or status["completed"]!=len(grid):
        raise ValueError("Incomplete primary matrix")
    rows={}
    for f in (directory/"cells").glob("*.json"):
        row=json.loads(f.read_text(encoding="utf8"))
        key=(row["case"],row["seed"],row["method"])
        if key not in grid or key in rows or row["status"]!="AUDITED" or row["timing"]["budget_s"]!=60 or not (0<=row["selected_s"]<=60):
            raise ValueError(str(f))
        rows[key]=row
    if set(rows)!=grid:raise ValueError("Missing endpoints")
    for case in M["cases"]:
        with scope.restricted_scope(scope.Scope("local-replay",frozenset([(0,"validation",case)]),frozenset(["initialize"]))):
            task=core.ProfitTask(case,fold=0,role="validation")
            initial=[list(r) for r in task.initial()]
            for seed in SEEDS:
                if len({tuple(rows[case,seed,m]["cpu"]) for m in METHODS})!=1:raise ValueError("Unpaired CPU")
                for m in METHODS:
                    r=rows[case,seed,m]
                    audited=task.evaluate(r["routes"],audit=True)
                    if r["initial_routes"]!=initial or abs(r["U"]-audited["net_benefit_U"])>EPS or not r["endpoint"]["independently_audited"]:
                        raise ValueError(f"Route or initializer mismatch: {case} {seed} {m}")
                    for k in ("quality_loss_value_U","distance_km","refrigeration_cost_U","used_vehicles","minimum_quality"):
                        if abs(r["endpoint"][k]-audited[k])>EPS:raise ValueError("Economic component mismatch")
    return rows,status

def describe(values,seed=261119):
    by_geo=defaultdict(list);by_case=defaultdict(list)
    for (c,s),v in values.items():
        by_geo[M["cases"][c]["geometry"]].append(v);by_case[c].append(v)
    gs={g:mean(d) for g,d in by_geo.items()}
    seeds={s:mean(mean(v for (c,k),v in values.items() if k==s and M["cases"][c]["geometry"]==g) for g in gs) for s in SEEDS}
    ci=None
    if len(gs)>1:
        import numpy as np
        rng=np.random.default_rng(seed);x=np.array(list(gs.values()))
        ci=np.quantile(x[rng.integers(len(x),size=(10000,len(x)))].mean(axis=1),[.025,.975]).tolist()
    worst=min(by_case,key=lambda c:mean(by_case[c]))
    return dict(mean=mean(gs.values()),geometries=len(gs),by_geometry=gs,by_seed=seeds,
                wins=sum(x>EPS for x in gs.values()),ties=sum(abs(x)<=EPS for x in gs.values()),ci95=ci,
                worst_case=[worst,mean(by_case[worst])],by_case={c:mean(v) for c,v in by_case.items()})

def statistics(rows):
    data={}
    for dataset in SOURCES:
        pairs=[(c,s) for c,t in M["cases"].items() if t["dataset"]==dataset for s in SEEDS]
        def diff(weights):
            return describe({p:sum(w*rows[p+(m,)]["U"] for m,w in weights.items()) for p in pairs})
        scores={m:diff({m:1}) for m in METHODS}
        means={m:d["mean"] for m,d in scores.items()}
        ranks={m:1+sum(means[n]>=means[m]-EPS for n in RANKED if n!=m) for m in RANKED}
        comparisons={m:diff({"SLOT":1,m:-1}) for m in METHODS if m!="SLOT"}
        ablations={a:diff(w) for a,w in {"SLOT-MASK":{"SLOT":1,"MASK":-1},
                    "SLOT-DIST_SLOT":{"SLOT":1,"DIST_SLOT":-1},"DIST_SLOT-DIST":{"DIST_SLOT":1,"DIST":-1},
                    "MASK-DIST":{"MASK":1,"DIST":-1},"interaction":{"SLOT":1,"MASK":-1,"DIST_SLOT":-1,"DIST":1}}.items()}
        cost={}
        for m in METHODS:
            rr=[rows[p+(m,)] for p in pairs]
            cost[m]=dict(units=len(rr),initial_fallback=sum(r["source"]=="COMMON_ONLINE_INITIALIZER" for r in rr),
                iterations_mean=mean(r["iterations"] for r in rr),cpu_s=sum(r["cpu_s"] for r in rr),
                measured_s=sum(r["timing"]["total_measured_s"] for r in rr),setup_s=sum(r["setup_s"] for r in rr),
                requests=sum(r["requests"] for r in rr),misses=sum(r["cache_misses"] for r in rr))
        strongest=max(RANKED[1:6],key=means.get)
        geo_rank={g:1+sum(scores[m]["by_geometry"][g]>=v-EPS for m in RANKED if m!="SLOT")
                  for g,v in scores["SLOT"]["by_geometry"].items()}
        seed_rank={s:1+sum(scores[m]["by_seed"][s]>=v-EPS for m in RANKED if m!="SLOT")
                   for s,v in scores["SLOT"]["by_seed"].items()}
        sensitivity=dict(with_plain_distance=ranks["SLOT"]+int(means["DIST"]>=means["SLOT"]-EPS),
                         all_eleven=1+sum(v>=means["SLOT"]-EPS for k,v in means.items() if k!="SLOT"))
        data[dataset]=dict(cases=len(pairs)//len(SEEDS),means=means,ranks=ranks,strongest_neural=strongest,
                           sensitivity=sensitivity,
                           slot_geometry_ranks=geo_rank,slot_seed_ranks=seed_rank,
                           paired=comparisons,ablations=ablations,accounting=cost,neural_lead=means["SLOT"]>means[strongest]+EPS,
                           top3=ranks["SLOT"]<=3)
    return data

def export(directory):
    rows,status=validate(directory)
    data=statistics(rows)
    res=dict(datasets=data,complete=len(rows),all_neural=all(s["neural_lead"] for s in data.values()),
             all_top3=all(s["top3"] for s in data.values()),started=status["start"],ended=status["end"])
    (HERE/"analysis.json").write_text(json.dumps(res,ensure_ascii=False,indent=2),encoding="utf8")
    with (HERE/"endpoints.csv").open("w",encoding="utf-8-sig",newline="") as f:
        w=csv.writer(f);w.writerow(["dataset","geometry","case","seed","method","net_benefit_U","delta_to_SLOT_U","origin","elapsed_s","iterations","cpu_s","route_requests"])
        for (c,s,m),r in sorted(rows.items()):
            d=M["cases"][c];w.writerow([d["dataset"],d["geometry"],c,s,m,r["U"],r["U"]-rows[c,s,"SLOT"]["U"],r["source"],r["selected_s"],r["iterations"],r["cpu_s"],r["requests"]])
    print(res["all_neural"],res["all_top3"],[(d,v["ranks"]["SLOT"]) for d,v in data.items()])

if __name__=="__main__":
    export(HERE/"deliveries"/sys.argv[1])
