"""Certify upper bounds for the strict Euclidean, constant-speed cold-chain objective."""
import argparse
import csv
import gzip
from itertools import permutations
import json
import math
from pathlib import Path
import sys
from time import perf_counter
import numpy as np
from scipy.optimize import linear_sum_assignment

HERE = Path(__file__).resolve().parent
V2 = HERE.parents[1]
sys.path[:0] = list(map(str,(V2 / "round153", V2 / "round142", V2.parents[1] / "C-VRP_Cold-chainVehicleRoutingProblem/scripts/static_profit")))
from native_size import ProjectionTask


def savings_problem(row):
    task = ProjectionTask(row)
    m, c = task.model, task.c
    nodes = np.asarray(row["nodes"])
    d = np.asarray(task.ins["distance"])
    t = d / c["routing"]["speed_km_per_min"]
    a, b, s = nodes[:,4], nodes[:,5], nodes[:,6].copy()
    s[0] = 0
    n = len(s) - 1
    travel_cost = c["money"]["distance_U_per_km"] * d + m.cold * t
    minimum_travel = t[0,:,None] + s[:,None] + t[:,1:] + s[None,1:]
    unavoidable_wait = np.maximum(0., a[None,1:] - b[:,None] - s[:,None] - t[:,1:])
    latest = np.minimum(b[0], (b - t[0])[:,None])
    latest = np.minimum(latest, b[None,1:] - minimum_travel + s[None,1:])
    latest = np.minimum(latest, b[0] - minimum_travel - t[1:,0])
    age = np.maximum(minimum_travel + unavoidable_wait, a[None,1:] + s[None,1:] - latest)
    edge = travel_cost[:,1:] + m.cold * unavoidable_wait + m.price * m.rate * nodes[None,1:,3] * age
    base = float(edge[0].sum() + travel_cost[1:,0].sum() + m.cold * s[1:].sum())
    savings = np.maximum(0., travel_cost[1:,0,None] + edge[0,None,:] - edge[1:])
    over_capacity = nodes[1:,None,3] + nodes[None,1:,3] > c["routing"]["capacity_kg"] + 1e-7
    early_j = np.maximum(a[1:], a[0] + t[0,1:]) + s[1:]
    too_late = early_j[:,None] + t[1:,1:] > b[None,1:] + 1e-7
    savings[over_capacity | too_late] = 0
    np.fill_diagonal(savings, 0)
    unit = 1_000_000
    w = np.ceil(savings * unit).astype(np.int64)
    nominal = m.price * math.fsum(nodes[1:,3])
    return unit, w, base, nominal


def certify(row):
    started = perf_counter()
    unit, w, base, nominal = savings_problem(row)
    n = len(w)
    idx, perm = linear_sum_assignment(w, maximize=True)
    matched = w[idx, perm]
    col = np.zeros(n, dtype=np.int64)
    # Longest-path potentials for the optimal assignment's difference constraints.
    gap = w - matched[:,None]
    for _ in range(n):
        update = np.maximum(col, (col[perm,None] + gap).max(axis=0))
        if np.array_equal(col, update):
            break
        col = update
    left = (w - col).max(axis=1)
    dual = int(left.sum() + col.sum())
    if dual != int(matched.sum()) or np.any(left[:,None] + col < w):
        raise ValueError("Assignment primal and dual do not certify the same savings")
    lower = (math.floor(base * unit) - dual) / unit - n * 1e-7
    upper = nominal - lower
    certificate = dict(case=row["case"], scale_U=unit, assignment=perm.tolist(), row_potential=left.tolist(),
                       column_potential=col.tolist(), maximum_integer_savings=dual, base_arc_loss=base)
    summary = dict(case=row["case"], mother=row["mother"], source=row["source"], N=n, nominal_U=nominal,
                   loss_lower_U=lower, benefit_upper_U=upper, wall_s=perf_counter()-started)
    return summary, certificate


def tiny(row):
    # Exhaust every feasible ordered route, then solve exact set partitioning over the first seven customers.
    row = dict(row, N=7, nodes=row["nodes"][:8])
    task = ProjectionTask(row)
    best = np.full(128, -np.inf)
    best[0] = 0.
    for k in range(1,8):
        for route in permutations(range(1,8), k):
            r = task.route(route)
            if r.feasible:
                mask = sum(1 << (i-1) for i in route)
                best[mask] = max(best[mask], r.net_benefit)
    for mask in range(1,128):
        sub = (mask-1) & mask
        while sub:
            best[mask] = max(best[mask], best[sub] + best[mask ^ sub])
            sub = (sub-1) & mask
    upper = certify(row)[0]["benefit_upper_U"]
    if upper + 1e-6 < best[-1]:
        raise ValueError("Certified upper bound below exhaustive feasible optimum")
    return dict(mother=row["mother"], exact_7_U=float(best[-1]), upper_7_U=upper)


def main(which):
    panel = V2 / "external_scale01/panel.json" if which == "open" else HERE.parent / which / "panel.json"
    raw = json.loads(panel.read_text())
    tests = [tiny(r) for r in raw if r["N"] == 100] if which == "open" else []
    rows, certs = [], []
    for r in raw:
        result, certificate = certify(r)
        if which == "open":
            f = V2 / "round163/candidate01" / f"{r['case']}_73811_economic_candidate.json.gz"
            with gzip.open(f,"rt") as stream:
                known = json.load(stream)["terminal_U"]
            if known > result["benefit_upper_U"] + 1e-6:
                raise ValueError("Observed feasible solution exceeds assignment bound")
            result["prior_feasible_U"] = known
        rows.append(result)
        certs.append(certificate)
    with (HERE / f"{which}.csv").open("w",newline="") as out:
        writer = csv.DictWriter(out,fieldnames=rows[0]); writer.writeheader(); writer.writerows(rows)
    with gzip.open(HERE / f"{which}_certificates.json.gz","wt",encoding="utf-8") as out:
        json.dump(certs,out)
    if tests:
        (HERE / "exhaustive.json").write_text(json.dumps(tests,indent=2))
    print(which, len(rows), sum(r["wall_s"] for r in rows))


if __name__ == "__main__":
    parser=argparse.ArgumentParser()
    parser.add_argument("panel",choices=("open","fresh","field"))
    main(parser.parse_args().panel)
