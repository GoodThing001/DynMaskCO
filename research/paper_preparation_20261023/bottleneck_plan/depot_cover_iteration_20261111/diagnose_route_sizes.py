"""Describe the route-size domain in saved trajectories and endpoint records."""
from collections import Counter, defaultdict
import csv
import gzip
from itertools import combinations
import json
from pathlib import Path
from statistics import fmean
import sys
import time


def profile(routes):
    sizes = [len(route) for route in routes]
    return dict(vehicles=len(sizes), short_routes=sum(n <= 3 for n in sizes),
                minimum_route_size=min(sizes), maximum_route_size=max(sizes),
                route_size_counts=dict(sorted(Counter(sizes).items())),
                pairs_with_at_most_13_customers=sum(a + b <= 13 for a, b in combinations(sizes, 2)),
                all_pairs=len(sizes) * (len(sizes) - 1) // 2)


def diagnose(directory):
    start = time.perf_counter()
    plan = json.loads((directory / "plan.json").read_text(encoding="utf-8"))
    grouped, records = defaultdict(list), []
    for cell in plan["cells"]:
        if not cell["geometry"].startswith("XTW") or cell["arm"] not in ("TAIL_DEPOT_COVER", "ALNS"):
            continue
        path = directory / "recovered" / "outputs" / "cells" / cell["id"] / "terminal.json.gz"
        with gzip.open(path, "rt", encoding="utf-8") as stream:
            terminal = json.load(stream)
        row = dict(id=cell["id"], geometry=cell["geometry"], arm=cell["arm"],
                   final=profile(terminal["routes"]))
        if cell["arm"] == "TAIL_DEPOT_COVER":
            tail = terminal["tail"]
            before = [h for h in terminal["history"] if h["elapsed_s"] < tail["actual_start_s"]]
            matched = bool(before) and abs(before[-1]["score"]["net_benefit_U"] - tail["base_net_benefit_U"]) <= 1e-7
            row.update(base_C55=profile(before[-1]["routes"]) if matched else None,
                       base_C55_status="MATCHED_RECORDED_SCORE" if matched else "UNKNOWN",
                       labelled_tail_gain_U=tail["gain_U"],
                       addon_accepted_moves=sum("changed_receivers" in h for h in tail["history"]),
                       native=dict(tail["native"]))
        records.append(row)
        grouped[cell["geometry"], cell["arm"]].append(row)
    summary = []
    for (geometry, arm), rows in grouped.items():
        result = dict(geometry=geometry, arm=arm, cells=len(rows))
        for key in ("vehicles", "short_routes", "minimum_route_size", "maximum_route_size",
                    "pairs_with_at_most_13_customers", "all_pairs"):
            result["mean_" + key] = fmean(r["final"][key] for r in rows)
        result["cells_without_short_route"] = sum(r["final"]["short_routes"] == 0 for r in rows)
        if arm == "TAIL_DEPOT_COVER":
            result["base_C55_matched"] = sum(r["base_C55_status"] == "MATCHED_RECORDED_SCORE" for r in rows)
            result["mean_labelled_tail_gain_U"] = fmean(r["labelled_tail_gain_U"] for r in rows)
            result["addon_accepted_moves"] = sum(r["addon_accepted_moves"] for r in rows)
            result["native_groups"] = sum(r["native"].get("native_groups", 0) for r in rows)
            result["native_truncated_groups"] = sum(r["native"].get("native_truncated", 0) for r in rows)
        summary.append(result)
    output = dict(scope="Saved route sizes and recorded scores only; no route evaluation or candidate generation",
                  pair_count_meaning="All unordered length pairs passing the size test; nearest-neighbor filtering is not applied",
                  elapsed_s=time.perf_counter() - start, summary=summary, records=records)
    with (directory / "route_size_diagnostic.json").open("x", encoding="utf-8") as stream:
        json.dump(output, stream, ensure_ascii=False, indent=2)
        stream.write("\n")
    with (directory / "route_size_by_geometry.csv").open("x", encoding="utf-8", newline="") as stream:
        writer = csv.DictWriter(stream, fieldnames=list(dict.fromkeys(k for row in summary for k in row)))
        writer.writeheader()
        writer.writerows(summary)
    print(json.dumps(dict(elapsed_s=output["elapsed_s"], summary=summary), ensure_ascii=False, indent=2))


if __name__ == "__main__":
    diagnose(Path(sys.argv[1]))
