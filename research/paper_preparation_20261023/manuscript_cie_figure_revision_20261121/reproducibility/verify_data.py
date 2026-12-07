"""Recompute all plotted estimates and interval endpoints from retained solver endpoints."""
from collections import defaultdict
import csv
import json
from pathlib import Path

import numpy as np


HERE = Path(__file__).resolve().parent
SOURCES = ("VRPPDL-p100", "XTW-p100", "RWVRP-p100")
SEEDS = (65001, 65002, 65003)
PROPOSED = "ORDER_SPLIT"
MATCHED = "ORDER_SPLIT_D"
EXTERNAL = ("ALNS", "VNS", "NDS-Econ", "CaR", "DeepACO", "POMO", "AttentionModel",
            "RouteFinder", "CaDA", "MVMoE", "RRNCO", "PyVRP")
DRAWS, BOOT_SEED = 20000, 20261120


def compare(computed, published, label):
    np.testing.assert_allclose(computed, published, rtol=0, atol=1e-7,
                               err_msg=f"Value mismatch for {label}")


def main():
    figures = json.loads((HERE / "data" / "figure_values.json").read_text("utf-8"))
    with (HERE / "data" / "audited_endpoints.csv").open(encoding="utf-8", newline="") as f:
        rows = list(csv.DictReader(f))
    if len(rows) != 1248:
        raise ValueError("Expected 26 units × 3 seeds × 16 methods")
    endpoint = {}
    units = defaultdict(set)
    city_labels = {}
    for row in rows:
        source, unit, method, seed = row["source"], row["unit"], row["method"], int(row["seed"])
        key = source, unit, seed, method
        if key in endpoint:
            raise ValueError(f"Repeated endpoint {key}")
        endpoint[key] = float(row["net_benefit_U"])
        units[source].add(unit)
        if source == "RWVRP-p100":
            city_labels[unit] = row["unit_name"]
    methods = (PROPOSED, MATCHED, "DIST", "DIST_SLOT", *EXTERNAL)
    pooled = defaultdict(dict)
    city_values = {r["city"]: r for r in figures["cities"]}
    bootstrap = np.random.default_rng(BOOT_SEED)
    for source, count in zip(SOURCES, (10, 8, 8)):
        names = sorted(units[source])
        if len(names) != count:
            raise ValueError(f"Unexpected unit count for {source}")
        values = {m: np.array([[endpoint[source, unit, seed, m] for seed in SEEDS]
                               for unit in names]) for m in methods}
        published = figures["panels"][source]
        totals = {m: values[m].mean() for m in (PROPOSED, *EXTERNAL)}
        best = max(EXTERNAL, key=totals.get)
        ranks = {m: 1 + sum(u >= v-1e-6 for other, u in totals.items() if other != m)
                 for m, v in totals.items()}
        if best != published["strongest_external"] or ranks != published["external_plus_candidate_ranks"]:
            raise ValueError(f"Source ranking mismatch for {source}")
        if source == "RWVRP-p100":
            # The retail batch used the same bootstrap seed in a separate run.
            bootstrap = np.random.default_rng(BOOT_SEED)
        draw = bootstrap.integers(count, size=(DRAWS, count))
        for m in methods[1:]:
            delta = (values[PROPOSED] - values[m]).mean(axis=1)
            pooled[m][source] = delta
            if m not in published["contrasts"]:
                continue
            refs = published["contrasts"][m]
            compare(delta, [refs["by_geometry"][u] for u in names], (source, m, "units"))
            compare(delta.mean(), refs["mean"], (source, m, "mean"))
            ci = np.quantile(delta[draw].mean(axis=1), (.025, .975))
            compare(ci, refs["ci95"], (source, m, "interval"))
            if source == "RWVRP-p100":
                field = "delta_matched" if m == MATCHED else "delta_panel_best"
                for unit, value in zip(names, delta):
                    compare(value, float(city_values[city_labels[unit]][field]), (unit, "city effects"))
    # All three sources shared one independent draw sequence for the equal-source estimates.
    bootstrap = np.random.default_rng(BOOT_SEED)
    ix = {s: bootstrap.integers(len(units[s]), size=(DRAWS, len(units[s]))) for s in SOURCES}
    for m, record in figures["equal_source"].items():
        samples = [pooled[m][s][ix[s]].mean(axis=1) for s in SOURCES]
        ci = np.quantile(np.mean(samples, axis=0), (.025, .975))
        compare(ci, record["interval_U"], (m, "equal-source interval"))
        compare(np.mean([pooled[m][s].mean() for s in SOURCES]), record["mean_U"],
                (m, "equal-source mean"))
    example = json.loads((HERE/"data"/"route_example.json").read_text("utf-8"))
    subset = {r["method"]:r for r in rows if r["case"]==example["case"] and int(r["seed"])==example["seed"]}
    focus = example["selected_customer"]
    focus_routes = []
    for method, fleet in example["fleets"].items():
        item = subset[method]
        for name in ("net_benefit_U","distance_km","quality_loss_U","refrigeration_U"):
            compare(fleet[name],float(item[name]),(method,name))
        routes = fleet["routes"]
        if sorted(v for route in routes for v in route) != list(range(1,101)):
            raise ValueError(f"Route-example customer set differs for {method}")
        compare(len(routes),int(item["vehicles"]),(method,"vehicles"))
        focus_routes.append(next(route for route in routes if focus in route))
    if focus_routes[0] != focus_routes[1]:
        raise ValueError("The highlighted pair does not share a directed route")
    print("Verified 1,248 endpoints, three source rankings, source effects and intervals, "
          "eight city contrasts, 15 equal-source comparisons and the two mapped fleets.")


if __name__ == "__main__":
    main()
