"""Strictly replay the larger removals and summarize paired candidate families."""
import csv
import gzip
import json
from pathlib import Path
from statistics import mean, median
import sys

import numpy as np

HERE = Path(__file__).resolve().parent
V2 = HERE.parents[1]
sys.path[:0] = [str(V2 / "round142"), str(V2 / "round153"),
                str(V2.parents[1] / "C-VRP_Cold-chainVehicleRoutingProblem/scripts/static_profit")]
from native_size import ProjectionTask


def save_csv(rows,name):
    with (HERE / name).open("w",newline="",encoding="utf-8") as stream:
        writer = csv.DictWriter(stream,rows[0].keys())
        writer.writeheader()
        writer.writerows(rows)


def main():
    panel = {r["case"]:r for r in json.loads((V2 / "external_scale01/panel.json").read_text()) if r["N"]==500}
    original = HERE.parent / "diagnostic"
    earlier = json.loads((original / "summary.json").read_text())
    metrics = ("repair_uniform","end_uniform","uniform","first","oracle","headroom",
               "duplicate_groups","mean_form_ms","mean_repair_ms","share_step12","share_improved")
    cand, blocks, mothers = [], [], []
    equal_pairs = overlap = total_states = 0
    error = 0.
    for case, row in sorted(panel.items()):
        record = json.load(gzip.open(HERE / "batch02" / f"{case}.json.gz","rt"))
        old = json.load(gzip.open(original / "batch01" / f"{case}.json.gz","rt"))
        task = ProjectionTask(row)
        def replay(routes, value):
            nonlocal total_states,error
            total_states += 1
            x = task.evaluate(routes, audit=True)["net_benefit_U"]
            error = max(error,abs(x-value))
            if abs(x-value)>1e-6:
                raise ValueError(f"Invalid archived score for {case}")
        if len(record["parents"])!=4:
            raise ValueError("Incomplete parent series")
        these = []
        for p,q in zip(record["parents"],old["parents"]):
            if (p["routes"],p["seed"],p["cutoff_s"])!=(q["routes"],q["seed"],q["cutoff_s"]):
                raise ValueError("Parents differ between group sizes")
            replay(p["routes"],p["U"])
            identity = dict(case=case,source=row["source"],mother=row["mother"],seed=p["seed"],cutoff_s=p["cutoff_s"])
            by_mode = {}
            for mode in ("spatial","route"):
                groups = sorted((g for g in p["groups"] if g["mode"]==mode),key=lambda g:g["group"])
                if len(groups)!=8:
                    raise ValueError("Incomplete candidate pool")
                sizes = []
                for g,previous in zip(groups,q["groups"]):
                    ids = g["ids"]
                    if len(set(ids))!=18 or len(ids)!=18 or ids[0]!=previous["ids"][0]:
                        raise ValueError("Group size or anchor mismatch")
                    if mode=="spatial" and previous["ids"]!=ids[:7]:
                        raise ValueError("Spatial groups should be nested")
                    replay(g["repaired_routes"],g["repaired_U"])
                    replay(g["final_routes"],g["final_U"])
                    repair = g["repaired_U"]-p["U"]
                    end = g["final_U"]-p["U"]
                    retained = max(0.,end)
                    sizes.append(frozenset(ids))
                    cand.append(dict(**identity,mode=mode,group=g["group"],ids=" ".join(map(str,ids)),
                                     parent_U=p["U"],repair_delta_U=repair,end_delta_U=end,retained_U=retained,
                                     steps=g["steps"],form_ms=1000*g["form_s"],repair_ms=1000*g["repair_s"]))
                entries = cand[-8:]
                retained = [g["retained_U"] for g in entries]
                blk = dict(**identity,mode=mode,repair_uniform=mean(v["repair_delta_U"] for v in entries),
                           end_uniform=mean(v["end_delta_U"] for v in entries),uniform=mean(retained),
                           first=retained[0],oracle=max(retained),headroom=max(retained)-mean(retained),
                           duplicate_groups=8-len(set(sizes)),mean_form_ms=mean(v["form_ms"] for v in entries),
                           mean_repair_ms=mean(v["repair_ms"] for v in entries),
                           share_step12=mean(v["steps"]==12 for v in entries),
                           share_improved=mean(v["retained_U"]>1e-7 for v in entries))
                blocks.append(blk)
                these.append(blk)
                by_mode[mode] = sizes
            equal_pairs += sum(a==b for a,b in zip(by_mode["route"],by_mode["spatial"]))
            overlap += len(set(by_mode["route"]) & set(by_mode["spatial"]))
        for mode in ("route","spatial"):
            sample = [x for x in these if x["mode"]==mode]
            mothers.append(dict(case=case,source=row["source"],mother=row["mother"],mode=mode,
                                **{k:mean(x[k] for x in sample) for k in metrics}))
    if len(blocks)!=64 or len(cand)!=512 or total_states!=1056:
        raise ValueError("Incomplete experiment")
    save_csv(cand,"candidates.csv")
    save_csv(blocks,"parents.csv")
    save_csv(mothers,"mothers.csv")
    output = {}
    for mode in ("spatial","route"):
        summaries = {}
        for source in ("GH","XLTW","all"):
            selection = [x for x in mothers if x["mode"]==mode and source in (x["source"],"all")]
            rows = [x for x in cand if x["mode"]==mode and source in (x["source"],"all")]
            parents = [x for x in blocks if x["mode"]==mode and source in (x["source"],"all")]
            old_space = earlier["aggregates"][source]["retained_oracle_minus_uniform"]
            summaries[source] = dict(**{k:mean(x[k] for x in selection) for k in metrics},
                positive_mothers=sum(x["headroom"]>1e-7 for x in selection),
                positive_parents=sum(x["oracle"]>1e-7 for x in parents),
                improved_groups=sum(x["retained_U"]>1e-7 for x in rows),step_12_groups=sum(x["steps"]==12 for x in rows),
                duplicates=sum(x["duplicate_groups"] for x in parents),
                repair_median_ms=median(x["repair_ms"] for x in rows),
                repair_p95_ms=float(np.percentile([x["repair_ms"] for x in rows],95)),
                seven_customer_headroom=old_space,headroom_delta=mean(x["headroom"] for x in selection)-old_space)
        output[mode] = dict(by_source=summaries,eligible=all(
            summaries[s]["positive_mothers"]>=3 and summaries[s]["headroom_delta"]>0 for s in ("GH","XLTW")))
    delta = {s:output["route"]["by_source"][s]["uniform"]-output["spatial"]["by_source"][s]["uniform"]
             for s in ("GH","XLTW","all")}
    result = dict(mothers=8,parents=32,candidate_groups=len(cand),independently_replayed_fleets=total_states,
                  max_replay_error_U=error,same_anchor_equal_sets=equal_pairs,overlap_between_pools=overlap,
                  route_minus_spatial_uniform_U=delta,modes=output)
    (HERE / "summary.json").write_text(json.dumps(result,indent=2),encoding="utf-8")
    print(json.dumps({mode:{s:[round(output[mode]["by_source"][s][k],3) for k in
                          ("uniform","headroom","headroom_delta","positive_mothers","mean_repair_ms","share_step12")]
                          for s in ("GH","XLTW","all")} for mode in output}))


if __name__=="__main__":
    main()
