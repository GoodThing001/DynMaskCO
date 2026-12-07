"""Summarize immutable endpoint and tail records without calling an evaluator."""
from collections import Counter
import csv
import gzip
import json
from pathlib import Path
from statistics import mean


HERE = Path(__file__).resolve().parent
OLD = HERE.parent / "tail_labelled_xtw_multigeometry_20261111"


def main():
    with (OLD / "paired_by_geometry.csv").open(encoding="utf-8-sig") as stream:
        rows = {r["geometry"]: r for r in csv.DictReader(stream) if r["comparator"] == "ALNS"}
    by_geometry = {}
    totals = Counter()
    for geometry, row in sorted(rows.items()):
        counters = Counter()
        shape = {arm: [] for arm in ("TAIL_LABELLED", "ALNS")}
        for seed in range(9000, 9005):
            for arm, sizes in shape.items():
                name = f"XTWM_{geometry.replace('-', '_')}_{seed}_{arm}"
                file = OLD / "recovered" / "outputs" / "cells" / name / "terminal.json.gz"
                with gzip.open(file, "rt", encoding="utf-8") as stream:
                    result = json.load(stream)
                sizes.append(Counter(map(len, result["routes"])))
                if arm != "TAIL_LABELLED":
                    continue
                tail = result["tail"]
                native = tail["native"]
                capped = native.get("native_prefixes", 0) == 500_000
                eight_accepts = len(tail["history"]) == 8
                counters["cells"] += 1
                counters["prefix_cap_reached"] += capped
                counters["eight_accepted_iterations"] += eight_accepts
                counters["neither_hard_count_reached_exit_unknown"] += not (capped or eight_accepts)
                counters["cells_with_truncated_groups"] += native.get("native_truncated", 0) > 0
                counters["truncated_groups"] += native.get("native_truncated", 0)
                counters["solved_groups"] += native.get("native_groups", 0)
                counters["memo_hits"] += native.get("group_cache_hits", 0)
                counters["tail_seconds"] += tail["actual_wall_s"]
        totals.update(counters)
        by_geometry[geometry] = {
            "delta_labelled_alns": {k: float(row[k]) for k in (
                "net_benefit_U", "quality_loss_U", "distance_fee_U", "refrigeration_U",
                "vehicles", "depot_km", "internal_km"
            )},
            "route_size_count_by_arm": {
                arm: {n: mean(c[n] for c in sizes) for n in sorted({n for c in sizes for n in c})}
                for arm, sizes in shape.items()
            },
            "tail": dict(counters),
        }
    output = dict(geometry=by_geometry, tail=dict(totals))
    with (HERE / "archive_diagnostic.json").open("w", encoding="utf-8", newline="\n") as stream:
        json.dump(output, stream, indent=2)
        stream.write("\n")
    print(json.dumps(dict(tail=totals, n125=by_geometry["XTW-n125"])))


if __name__ == "__main__":
    main()
