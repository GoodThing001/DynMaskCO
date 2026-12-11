"""Recompute selected manuscript statistics from the original evidence zip."""
import argparse
from collections import Counter, defaultdict
import csv
import gzip
import io
import json
from math import dist, isclose
from pathlib import Path
from statistics import mean
from zipfile import ZipFile


def read_csv(archive, name):
    return list(csv.DictReader(io.StringIO(archive.read(name).decode("utf-8-sig"))))


def close(actual, expected):
    if not isclose(actual, expected, rel_tol=0, abs_tol=0.005001):
        raise ValueError(f"Expected {expected}, calculated {actual}")


def load_cells(archive):
    index = read_csv(archive, "summary/运行收据索引.csv")
    plan = {r["cell_id"]: r for r in read_csv(archive, "运行登记.csv")}
    if len(index) != 2947 or len({r["cell_id"] for r in index}) != len(index):
        raise ValueError("Unexpected registered cell count")
    history = json.loads(archive.read("历史引用_342端点.json"))
    logged = {}
    for r in index:
        if any(plan[r["cell_id"]][k] != r[k] for k in plan[r["cell_id"]]):
            raise ValueError(r["cell_id"])
        ref = r["receipt"]
        if r["role"] == "HISTORICAL":
            raw = history[ref]
        else:
            if ref not in logged:
                logged[ref] = json.loads(gzip.decompress(archive.read(ref)))
            raw = logged[ref]
            if raw["cell_id"] != (r["reference"] if r["role"] == "SHARED" else r["cell_id"]):
                raise ValueError(r["cell_id"])
        if raw["status"] != r["verified_status"]:
            raise ValueError(r["cell_id"])
        yield r, raw


def grouped(cells, selector):
    result = defaultdict(dict)
    for r, record in cells:
        if selector(r):
            key = (record["N"], r["case_id"], r["seed"])
            result[key][r["arm"]] = record.get("terminal") or record["terminal_score"]
    return result


def mean_by_mother(records, f):
    mothers = defaultdict(list)
    for (size, case, _), arms in records.items():
        mothers[size, case].append(f(arms))
    sizes = defaultdict(list)
    for (size, _), values in mothers.items():
        sizes[size].append(mean(values))
    return sizes


def difference(arms, method, comparator):
    return arms[method]["net_benefit_U"] - arms[comparator]["net_benefit_U"]


def main(zip_file):
    with ZipFile(zip_file) as archive:
        cells = list(load_cells(archive))
        panel = {r["case"]: r for r in json.loads(archive.read("source/all_panels_20261210/panel.json"))}

    roles = Counter(r["role"] for r, _ in cells)
    if roles != {"NEW": 2491, "SHARED": 114, "HISTORICAL": 342}:
        raise ValueError(roles)

    objective = grouped(cells, lambda r: r["experiment"] == "P0-1")
    means = mean_by_mother(objective, lambda a: difference(a, "A_FULL", "D_DISTANCE"))
    objective_mothers = defaultdict(list)
    for (size, case, _), arms in objective.items():
        objective_mothers[size, case].append(arms)
    rates = defaultdict(list)
    for (size, _), paired in objective_mothers.items():
        delta = mean(difference(a, "A_FULL", "D_DISTANCE") for a in paired)
        comparator_loss = mean(a["D_DISTANCE"]["equivalent_loss_cost_U"] for a in paired)
        rates[size].append(100 * delta / comparator_loss)
    for n, expected_delta, expected_pct in ((500, 12060.54, 13.16), (1000, 42359.61, 21.60)):
        close(mean(means[n]), expected_delta)
        close(mean(rates[n]), expected_pct)

    factor = grouped(cells, lambda r: r["experiment"] == "P0-3")
    deltas = {
        "R": lambda a: (difference(a, "R1S0", "R0S0") + difference(a, "R1S1", "R0S1")) / 2,
        "S": lambda a: (difference(a, "R0S1", "R0S0") + difference(a, "R1S1", "R1S0")) / 2,
        "RS": lambda a: difference(a, "R1S1", "R0S1") - difference(a, "R1S0", "R0S0"),
        "full": lambda a: difference(a, "R1S1", "R0S0"),
    }
    for name, values in zip(deltas, ((95.88, 605.93), (804.01, 1725.70), (-47.01, 91.18), (899.89, 2331.62))):
        by_size = mean_by_mother(factor, deltas[name])
        for n, expected in zip((500, 1000), values):
            close(mean(by_size[n]), expected)

    seed_panel = grouped(cells, lambda r: r["experiment"] == "P0-4" and r["scenario"] == "CORE")
    seeds = mean_by_mother(seed_panel, lambda a: difference(a, "MASKCO_V2", "ALNS_cached"))
    for n, mothers, delta in ((500, 30, 1539.58), (1000, 8, 4033.20)):
        if len(seeds[n]) != mothers or min(seeds[n]) <= 0:
            raise ValueError(f"Invalid core seed results for {n}")
        close(mean(seeds[n]), delta)

    witnesses = {}
    for r, raw in cells:
        if r["experiment"] != "P1-2" or r["verified_status"] != "PROVED_INFEASIBLE":
            continue
        case = panel[r["case_id"]]
        if r["scenario"] != "TW_TIGHT" or case["K"] != case["N"]:
            raise ValueError(r["case_id"])
        nodes = case["nodes"]
        depot = nodes[0]
        speed = case["config"]["routing"]["speed_km_per_min"]
        recorded = {item["customer"] for item in raw["admission"]["customers"]}
        infeasible = {}
        for i, node in enumerate(nodes[1:], 1):
            travel = dist(node[1:3], depot[1:3]) / speed
            end = node[4] + 0.9 * (node[5] - node[4])
            latest = min(end - travel, depot[5] - 2 * travel - node[6])
            if depot[4] - latest > 1e-7:
                infeasible[i] = depot[4] - latest
        if not infeasible or recorded != set(infeasible):
            raise ValueError(r["case_id"])
        witnesses[r["case_id"]] = (min(infeasible), infeasible[min(infeasible)], len(infeasible))
    if len(witnesses) != 4:
        raise ValueError(witnesses)

    deadline = [raw for r, raw in cells if r["experiment"] == "P1-3"]
    if len(deadline) != 76 or any(
        not d["killed_at_deadline"] or not 0 < d["first_s"] <= d["last_s"] <= d["budget_s"] for d in deadline
    ):
        raise ValueError("Invalid hard-deadline delivery")
    print("Registered cells: 2947. New: 2491. Shared: 114. Historical: 342.")
    print("Objective, factorial, core seeds and all 76 hard-deadline deliveries agree.")
    for case, (customer, slack, count) in sorted(witnesses.items()):
        print(f"{case}: customer {customer}, departure bound violated by {slack:.6f} min, "
              f"{count} recorded witnesses confirmed.")


if __name__ == "__main__":
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument("evidence_zip", type=Path)
    main(parser.parse_args().evidence_zip)
