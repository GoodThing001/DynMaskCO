"""Summarize recovered endpoints and receipts without evaluating new routes."""
from collections import Counter, defaultdict
import csv
import gzip
import json
from pathlib import Path
from statistics import fmean
import sys


def read(path):
    return json.loads(path.read_text(encoding="utf-8"))


def diagnose(directory):
    plan = read(directory / "plan.json")
    out = directory / "recovered" / "outputs"
    rows, timing = [], defaultdict(list)
    native, audit = Counter(), Counter()
    for cell in plan["cells"]:
        cid, arm = cell["id"], cell["arm"]
        with gzip.open(out / "cells" / cid / "terminal.json.gz", "rt", encoding="utf-8") as stream:
            terminal = json.load(stream)
        timing[arm].append(terminal["timing"]["search_finished_s"])
        receipt = read(out / "audit" / (cid + "_receipt.json"))
        audit["states"] += receipt["states"]
        audit["independent_routes"] += receipt["counts"]["independent_route_recomputations"]
        audit["maximum_absolute_error_U"] = max(audit["maximum_absolute_error_U"], receipt["maximum_absolute_error"])
        tail = terminal.get("tail") or {}
        native.update(tail.get("native", {}))
        if "depot_cover" not in tail:
            continue
        addon = tail["depot_cover"]
        accepted = [h for h in tail["history"] if "changed_receivers" in h]
        rows.append(dict(
            id=cid, geometry=cell["geometry"], arm=arm,
            block_seed=cell["block_seed"], exit=addon["exit"],
            accepted_moves=len(accepted),
            accepted_gain_U=sum(h["gain_U"] for h in accepted),
            final_short_routes=sum(len(r) <= 3 for r in terminal["routes"]),
            search_finished_s=terminal["timing"]["search_finished_s"],
            **addon["counts"],
        ))
    grouped = {}
    for scope in ("all", "XTW"):
        for arm in ("TAIL_DEPOT_SINGLE", "TAIL_DEPOT_COVER"):
            selected = [r for r in rows if r["arm"] == arm
                        and (scope == "all" or r["geometry"].startswith("XTW"))]
            counters = Counter()
            keys = ("accepted_moves", "accepted_gain_U", "route_requests", "donor_complete",
                    "donor_feasible_cover", "donor_no_feasible_cover", "donor_domain_too_large",
                    "complete_with_unvisited_receivers", "multi_receiver_accepts",
                    "cell_domain_remaining_insufficient", "donor_time_cut", "late")
            for row in selected:
                counters.update({key: row.get(key, 0) for key in keys})
            grouped[scope + "/" + arm] = dict(
                cells=len(selected), totals=dict(counters),
                exits=dict(Counter(r["exit"] for r in selected)),
                cells_with_complete_domain=sum(r.get("donor_complete", 0) > 0 for r in selected),
                cells_without_short_final_route=sum(r["final_short_routes"] == 0 for r in selected),
                cells_without_route_requests=sum(r.get("route_requests", 0) == 0 for r in selected),
                mean_search_finished_s=fmean(r["search_finished_s"] for r in selected),
                max_search_finished_s=max(r["search_finished_s"] for r in selected),
            )
    accounting = read(directory / "accounting_reconstruction.json")
    request_counts = Counter()
    for record in accounting["records"]:
        request_counts.update(record["counts"])
    result = dict(
        source="Recovered terminal histories and receipts; no new route evaluation or search",
        addon=grouped, native=dict(native), post_audit=dict(audit),
        receipt_count=len(accounting["records"]), receipt_counters=dict(request_counts),
        timing_by_arm={arm: dict(cells=len(values), mean_search_finished_s=fmean(values),
                                max_search_finished_s=max(values)) for arm, values in timing.items()},
    )
    with (directory / "endpoint_diagnostic.json").open("x", encoding="utf-8") as stream:
        json.dump(result, stream, ensure_ascii=False, indent=2)
        stream.write("\n")
    with (directory / "depot_cover_cells.csv").open("x", encoding="utf-8", newline="") as stream:
        writer = csv.DictWriter(stream, fieldnames=list(dict.fromkeys(k for row in rows for k in row)))
        writer.writeheader()
        writer.writerows(rows)
    return result


if __name__ == "__main__":
    print(json.dumps(diagnose(Path(sys.argv[1])), ensure_ascii=False, indent=2))
