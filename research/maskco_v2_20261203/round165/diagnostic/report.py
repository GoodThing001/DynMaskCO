"""Replay all saved fleets and summarize predeclared candidate policies by mother."""
import csv
import gzip
import json
from pathlib import Path
from statistics import mean
import sys

HERE = Path(__file__).resolve().parent
V2 = HERE.parents[1]
sys.path[:0] = [str(V2 / "round142"), str(V2 / "round153"),
                str(V2.parents[1] / "C-VRP_Cold-chainVehicleRoutingProblem/scripts/static_profit")]
from native_size import ProjectionTask


def table(rows, path):
    with path.open("w", encoding="utf-8", newline="") as stream:
        writer = csv.DictWriter(stream, rows[0].keys())
        writer.writeheader()
        writer.writerows(rows)


def main():
    panel = {r["case"]:r for r in json.loads((V2 / "external_scale01/panel.json").read_text()) if r["N"] == 500}
    entries, blocks, mothers = [], [], []
    keys = None
    seen_states = set()
    unique_parents = 0
    max_error = 0.
    for case, row in sorted(panel.items()):
        record = json.load(gzip.open(HERE / "batch01" / f"{case}.json.gz", "rt"))
        task = ProjectionTask(row)
        def audit(routes, value):
            nonlocal max_error
            validated = task.evaluate(routes, audit=True)["net_benefit_U"]
            max_error = max(max_error, abs(validated-value))
            if abs(validated-value) > 1e-6:
                raise ValueError(f"Score mismatch for {case}")
        distinct = set()
        these = []
        parents = record["parents"]
        if len(parents) != 4:
            raise ValueError("Each mother needs two seeds at both cutoffs")
        for p in parents:
            state = tuple(map(tuple,p["routes"]))
            distinct.add(state)
            audit(state, p["U"])
            source = V2 / "round163/candidate01" / p["source_file"]
            hist = json.load(gzip.open(source, "rt"))["history"]
            h = next(x for x in reversed(hist) if x["elapsed_s"] <= p["cutoff_s"])
            if h["routes"] != p["routes"] or h["elapsed_s"] != p["elapsed_s"]:
                raise ValueError("Unexpected parent identity")
            groups = p["groups"]
            if len(groups) != 8 or len({g["ids"][0] for g in groups}) != 8:
                raise ValueError("The candidate pool must contain eight distinct anchors")
            base = p["U"]
            block = dict(case=case, source=row["source"], mother=row["mother"], seed=p["seed"], cutoff_s=p["cutoff_s"])
            chosen = max(groups, key=lambda g:g["distance_score"])["group"]
            triples = []
            for g in groups:
                if len(set(g["ids"])) != 7:
                    raise ValueError("Each group must contain seven customers")
                audit(g["repaired_routes"], g["repaired_U"])
                audit(g["final_routes"], g["final_U"])
                repair = g["repaired_U"] - base
                end = g["final_U"] - base
                gain = max(0., end)
                triples.append((repair,end,gain))
                entries.append(dict(**block, group=g["group"], ids=" ".join(map(str, g["ids"])),
                                    distance_score=g["distance_score"], parent_U=base, delta_repair_U=repair,
                                    delta_end_U=end, retained_gain_U=gain, steps=g["steps"], distance_chosen=int(g["group"]==chosen)))
            vals = {}
            for idx, stage in enumerate(("repair","end","retained")):
                values = [v[idx] for v in triples]
                for name, value in (("first",values[0]),("distance",values[chosen]),
                                    ("uniform",mean(values)),("oracle",max(values))):
                    vals[f"{stage}_{name}"] = value
                vals[f"{stage}_distance_minus_uniform"] = values[chosen] - mean(values)
                vals[f"{stage}_oracle_minus_uniform"] = max(values) - mean(values)
                vals[f"{stage}_distance_minus_first"] = values[chosen] - values[0]
            keys = list(vals)
            blocks.append(dict(**block, **vals))
            these.append(vals)
            seen_states.add((case, p["seed"], p["cutoff_s"]))
        unique_parents += len(distinct)
        mothers.append(dict(case=case, source=row["source"], mother=row["mother"],
                            **{k:mean(v[k] for v in these) for k in keys}))
    if len(seen_states) != 32 or len(entries) != 256:
        raise ValueError("Incomplete paired design")
    for records, file in ((entries, "candidates.csv"),(blocks,"parents.csv"),(mothers,"mothers.csv")):
        table(records, HERE / file)
    aggregates = {}
    for source in ("GH","XLTW","all"):
        subset = [m for m in mothers if m["source"]==source or source=="all"]
        aggregates[source] = {k:mean(m[k] for m in subset) for k in keys}
    positive = {source: {key:sum(m[key]>1e-7 for m in mothers if source in ("all",m["source"]))
                         for key in ("retained_distance_minus_uniform","retained_oracle_minus_uniform")}
                for source in ("GH","XLTW","all")}
    decision = dict(opportunity=all(positive[s]["retained_oracle_minus_uniform"]>=3 for s in ("GH","XLTW")),
                    distance=all(aggregates[s]["retained_distance_minus_uniform"]>0 for s in ("GH","XLTW"))
                             and positive["all"]["retained_distance_minus_uniform"]>=5)
    result = dict(mothers=len(mothers), parents=len(blocks), distinct_parent_fleets=unique_parents,
                  candidates=len(entries), independently_replayed_fleets=len(blocks)+2*len(entries),
                  max_abs_error_U=max_error, positive_mothers=positive, aggregates=aggregates, decision=decision)
    (HERE / "summary.json").write_text(json.dumps(result, indent=2),encoding="utf-8")
    print(json.dumps(dict(decision=decision, positive=positive, unique_parents=unique_parents,
                          source_means={s:{k:round(v,3) for k,v in a.items() if k.startswith("retained_")}
                                        for s,a in aggregates.items()})))


if __name__ == "__main__":
    main()
