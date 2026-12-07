"""Summarize generator use, forward cost and development-only feasibility probes."""
import json
from collections import defaultdict
from pathlib import Path
from statistics import mean

HERE = Path(__file__).resolve().parent
OLD = HERE.parent / "maskco_cross_dataset_20261119"

def read(path):
    return json.loads(path.read_text(encoding="utf8"))

def source_means(by_case, metadata):
    by_source = defaultdict(lambda: defaultdict(list))
    for case, values in by_case.items():
        spec = metadata[case]
        by_source[spec["dataset"]][spec["geometry"]].append(values)
    return {source: {key: mean(mean(row[key] for row in group) for group in groups.values())
                     for key in next(iter(groups.values()))[0]}
            for source, groups in by_source.items()}

def use_of_heat(phase):
    plan = read(HERE / (phase + ".json"))
    method = read(HERE / "locked_method.json")["candidate"]
    metadata = read(HERE / "heldout_sources.json" if phase == "confirm01" else OLD / "matrix.json")["cases"]
    raw = defaultdict(list)
    for i, b in enumerate(plan["blocks"]):
        record = read(HERE / "results" / phase / "out" / f"{i}.json")["arms"]
        h, d = record[method], record[method + "_D"]
        ranks = h["ranking_counts"]
        choices = sum(ranks)
        raw[b["case"]].append(dict(forward_s=h["forward_s"], forwards=h["forwards"],
                                   learned_percent=100 * (ranks[1]+ranks[2]) / choices,
                                   regret_percent=100 * h["regret_epochs"] / choices,
                                   h_iterations=h["iterations"], d_iterations=d["iterations"]))
    return source_means({case: {k:mean(r[k] for r in runs) for k in runs[0]}
                         for case,runs in raw.items()}, metadata)

def directional_screen():
    phase = "direction01"
    plan = read(HERE / (phase + ".json"))
    state = read(HERE / "results" / phase / "status.json")
    if state["complete"] != len(plan["blocks"]) or state["failed"]:
        raise ValueError("Incomplete common-mask direction probe")
    raw = {}
    count = 0
    for i,b in enumerate(plan["blocks"]):
        row = read(HERE / "results" / phase / "out" / f"{i}.json")
        if row["case"] != b["case"] or row["slots"] != 144 or row["forwards"] != 12:
            raise ValueError("Mismatched probe or opportunity count")
        raw[b["case"]] = {f"{kind}_{arm}_{metric}":row["means"][kind][arm][j]
                          for kind in ("raw","filtered") for arm in ("learned","distance")
                          for j,metric in enumerate(("regret","incompatible"))}
        count += row["slots"]
    return dict(opportunities=count, sources=source_means(raw, read(OLD/"matrix.json")["cases"]))

if __name__ == "__main__":
    phase = read(HERE / "locked_method.json")["development_phase"]
    result = dict(development=use_of_heat(phase), direction=directional_screen())
    if (HERE/"results/confirm01/independent_audit.json").is_file():
        result["validation"] = use_of_heat("confirm01")
    (HERE/"mechanism_summary.json").write_text(json.dumps(result,ensure_ascii=False,indent=2),encoding="utf8")
    print(json.dumps(result,ensure_ascii=False,indent=2))
