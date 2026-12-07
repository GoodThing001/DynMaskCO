"""Rebuild tables from the recovered paired endpoints and the fixed-mask repairs."""

import csv
import datetime as dt
import json
import random
from collections import Counter
from pathlib import Path
from statistics import mean

from decisions import contrast


ROOT = Path(__file__).resolve().parent
OUT = ROOT / "recovered" / "out"


def read(path):
    return json.loads(path.read_text(encoding="utf-8"))


def ci_by_geometry(differences):
    """Percentile interval from whole-geometry resampling, keeping both seeds."""
    rng = random.Random(291119)
    n = len(differences)
    samples = sorted(mean(rng.choices(differences, k=n)) for _ in range(10000))
    return [samples[249], samples[9749]]


def mechanism_summary(blocks):
    scores = [(r["SLOT"]["score"], r["BASE"]["score"]) for r in blocks]
    if any(not s["independently_audited"] for pair in scores for s in pair):
        raise ValueError("Missing fixed-repair audit")
    diffs = [s["net_benefit_U"] - b["net_benefit_U"] for s, b in scores]
    counts = {a: sum((Counter(r[a]["counts"]) for r in blocks), Counter()) for a in ("BASE", "SLOT")}
    return dict(blocks=len(blocks), improved=sum(d>1e-7 for d in diffs),
                tied=sum(abs(d)<=1e-7 for d in diffs), worse=sum(d< -1e-7 for d in diffs),
                geometry_wins=sum(mean(d for b,d in zip(blocks,diffs) if b["case"]==c)>1e-7
                                  for c in {r["case"] for r in blocks}),
                mean_gain_U=mean(diffs), counts=counts,
                differences={k: mean(s[k] - b[k] for s,b in scores) for k in
                             ("quality_loss_value_U","distance_km","refrigeration_cost_U","used_vehicles")})


def audit_row(r):
    audit = r["endpoint_audit"]
    routes = r["routes"]
    if not (r["status"] == "AUDITED" and audit["independently_audited"]
            and abs(r["U"] - audit["net_benefit_U"]) < 1e-6 and 0 <= r["selected_s"] <= 60
            and r["timing"]["budget_s"] == 60 and 0 < len(routes) == audit["used_vehicles"] <= 100
            and audit["minimum_quality"] >= .8 - 1e-8
            and sorted(i for route in routes for i in route) == list(range(1,101))):
        raise ValueError(f"Invalid terminal: {r['case']} / {r['arm']} / {r['seed']}")
    cost = audit["quality_loss_value_U"] + audit["distance_km"] + audit["refrigeration_cost_U"]
    if abs(cost - audit["equivalent_loss_cost_U"]) > 1e-5:
        raise ValueError("Terminal costs do not reconstruct the frozen loss")


def arm_costs(rows):
    return dict(cells=len(rows), selected_positive=sum(r["U"] > 0 for r in rows),
                mean_U=mean(r["U"] for r in rows), mean_iterations=mean(r["iterations"] for r in rows),
                cpu_s=sum(r["cpu_s"] for r in rows), timed_s=sum(r["timing"]["total_measured_s"] for r in rows),
                forward_s=sum(r["forward_s"] for r in rows), recorded_forwards=sum(r["forwards"] for r in rows),
                route_cache_requests=sum(r["requests"] for r in rows), misses=sum(r["misses"] for r in rows),
                closing_audit_routes=sum(r["closing_audit_routes"] for r in rows))


def build():
    cfg, close = read(ROOT/"protocol.json"), read(OUT/"close.json")
    if (ROOT/"recovered/run.exit").read_text().strip() != "0":
        raise ValueError("Worker exit incomplete")
    rows = [read(p) for p in sorted((OUT/"cells").glob("*.json"))]
    if len(rows) != close["cells"] or set(r["stage"] for r in rows) != set(close["stages"]):
        raise ValueError("Terminal count or stage mismatch")
    for r in rows:
        audit_row(r)
    blocks=read(OUT/"mechanism.json")
    if {(int(r["case"].split("_")[1][1:]),r["seed"]) for r in blocks} != {(c,s) for c in cfg["dev"] for s in cfg["dev_seeds"]} or len(blocks)!=22:
        raise ValueError("Fixed repair panel membership")
    mechanism=mechanism_summary(blocks)
    result = dict(decision=close["decision"], winner=close["selected"], mechanism=mechanism,
                  cells=len(rows), worker_cpu_s=close["cpu_s"], stages={})
    paired_table = []
    for stage in close["stages"]:
        summary = read(OUT/(stage+".json"))
        candidate = summary["candidate"]
        arm_rows = [r for r in rows if r["stage"]==stage]
        arms = sorted({r["arm"] for r in arm_rows})
        cases = sorted({r["case"] for r in arm_rows}, key=lambda c:int(c.split("_")[1][1:]))
        if stage.startswith("check_"):
            index=int(stage.split("_")[1])-1
            lock=read(OUT/f"lock_{index+1}.json")
            if (candidate != lock["candidate"] or not result["stages"][lock["trigger"]]["comparisons"]["DIST"]["passed"]
                    or cases != lock["confirm_cases"] or lock["seeds"] != cfg["confirm_seeds"][index]):
                raise ValueError("Invalid model lock or panel")
            expected=cfg["confirmation_panels"][index]
            seeds=cfg["confirm_seeds"][index]
            expected_arms=[candidate,"DIST","DIST_MATCHED"]
        else:
            expected=cfg["dev"]
            seeds=cfg["dev_seeds"]
            expected_arms=cfg["development_arms"][cfg["ordered_candidates"].index(candidate)]
        if [int(c.split("_")[1][1:]) for c in cases]!=expected or set(arms)!=set(expected_arms):
            raise ValueError("Unregistered panel or arms")
        ref_by_key={(r["case"],r["seed"],r["arm"]):r for r in arm_rows}
        comparisons={}
        for ref in arms:
            if ref==candidate:continue
            data=contrast(arm_rows,candidate,ref,cases,seeds)
            reported=summary["main"] if ref=="DIST" else summary["secondary"][ref]
            if json.loads(json.dumps(data)) != reported:
                raise ValueError("Primary and reconstructed comparisons differ")
            data["bootstrap95_U"]=ci_by_geometry(list(data["by_geo"].values()))
            data["delta_percent"]=100*data["mean_delta_U"]/data["baseline_mean_U"]
            terms=Counter()
            for case in cases:
                for seed in seeds:
                    a,b=(ref_by_key[case,seed,arm] for arm in (candidate,ref))
                    paired_table.append(dict(stage=stage,candidate=candidate,reference=ref,case=case,seed=seed,
                                             candidate_U=a["U"],reference_U=b["U"],delta_U=a["U"]-b["U"]))
                    for k in ("quality_loss_value_U","distance_km","refrigeration_cost_U"):
                        terms[k]+=(b["endpoint_audit"][k]-a["endpoint_audit"][k])/(len(cases)*len(seeds))
            if abs(sum(terms.values())-data["mean_delta_U"])>1e-5:
                raise ValueError("Paired economic components do not add to profit difference")
            data["profit_contributions_U"]=terms
            comparisons[ref]=data
        result["stages"][stage]=dict(candidate=candidate, comparisons=comparisons,
                                     accounting={a:arm_costs([r for r in arm_rows if r["arm"]==a]) for a in arms})
        if "DIST_MATCHED" in arms:
            slot=contrast(arm_rows,"DIST_MATCHED","DIST",cases,seeds)
            slot["bootstrap95_U"]=ci_by_geometry(list(slot["by_geo"].values()))
            result["stages"][stage]["distance_rule_effect"]=slot
    if close["selected"] and not (close["decision"]=="POSITIVE_OVER_DIST_CONFIRMED" and
            close["stages"][-1].startswith("check_") and result["stages"][close["stages"][-1]]["comparisons"]["DIST"]["passed"]):
        raise ValueError("Invalid positive close")
    result["accounting"]=arm_costs(rows)
    stop=dt.datetime.fromisoformat(close["closed_utc"])
    result.update(closed_utc=close["closed_utc"],
                  campaign_wall_s=(stop-dt.datetime.fromisoformat(cfg["start_utc"])).total_seconds(),
                  worker_wall_s=(stop-dt.datetime.fromisoformat((ROOT/"recovered/started.txt").read_text().strip())).total_seconds())
    if result["campaign_wall_s"]>cfg["wall_s"] or len(rows)>cfg["max_cells"]:
        raise ValueError("Campaign budget exceeded")
    with (ROOT/"paired.csv").open("w",newline="",encoding="utf-8-sig") as stream:
        writer=csv.DictWriter(stream,fieldnames=paired_table[0])
        writer.writeheader()
        writer.writerows(paired_table)
    (ROOT/"analysis.json").write_text(json.dumps(result,ensure_ascii=False,indent=2,allow_nan=False),encoding="utf-8")
    print(json.dumps(dict(cells=len(rows),decision=close["decision"],stages=close["stages"])))


if __name__=="__main__":
    build()
