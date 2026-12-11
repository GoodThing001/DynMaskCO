"""Expand the paper protocol into its registered cases and timed units."""
from collections import Counter, defaultdict
import csv
import gzip
import json
from pathlib import Path
from random import Random

HERE = Path(__file__).resolve().parent
V2 = HERE.parent
PANEL = V2 / "all_panels_20261210/panel.json"
OLD = V2 / "budget_validation_20261210/production60_receipts.json.gz"
AUDIT = V2 / "audit_20261210/逐实例对照_严格缓存ALNS.csv"

V2_ARM = "MASKCO_V2"
CACHE = "ALNS_cached"
PLUS = "ALNS_plus"
METHODS = (V2_ARM, CACHE, PLUS)
OBJECTIVE_ARMS = ("A_FULL", "B_NO_SPOILAGE", "C_NO_COOLING", "D_DISTANCE")
FACTOR_ARMS = ("R0S0", "R1S0", "R0S1", "R1S1")
FIXED_SEEDS = (75101, 75102, 75103)
OLD_SEEDS = (74701, 74711, 74712)
NEW_MAIN_SEEDS = (75121, 75122)
LOSS_SEEDS = (75131, 75132, 75133, 75134, 75135)
SENSITIVITY = ("BASE", "CD_080", "CD_120", "CR_080", "CR_120",
               "CS_080", "CS_120", "K_SLOW", "K_FAST")
PRESSURE = ("BASE", "TW_WIDE", "TW_TIGHT", "CAP_WIDE", "CAP_TIGHT", "Q_WIDE", "Q_TIGHT")
EXACT_CAPS = {10: 60, 15: 300, 20: 600}
ORDER_SEED = 75100


def read_cases():
    raw = json.loads(PANEL.read_text(encoding="utf-8"))
    return {row["case"]: row for row in raw}


def by_size(rows, group, n):
    return sorted((row for row in rows.values() if (row["group"], row["N"]) == (group, n)),
                  key=lambda row: row["case"])


def numbered(cases, positions):
    return [cases[i] for i in positions]


def source_panels(rows):
    e500 = by_size(rows, "XLTW独立500", 500)
    t1000 = by_size(rows, "XLTW", 1000)
    t100 = by_size(rows, "XLTW", 100)
    routific = by_size(rows, "Routific几何", 1000)
    strata = defaultdict(list)
    for row in e500:
        n = int(row["mother"].rsplit("-n", 1)[1])
        strata[0 if n < 5000 else 1 if n < 7000 else 2].append(row)
    for group in strata.values():
        group.sort(key=lambda row: int(row["mother"].rsplit("-n", 1)[1]))
    if sorted(map(len, strata.values())) != [10, 10, 10]:
        raise ValueError("The published 500-customer strata must each have ten mothers")
    middle = [row for group in sorted(strata) for row in numbered(strata[group], (1, 3, 6, 8))]
    latency = [row for group in sorted(strata) for row in numbered(strata[group], (2, 7))]
    with AUDIT.open(encoding="utf-8-sig", newline="") as src:
        regressions = [rows[row["case"]] for row in csv.DictReader(src) if row["verdict"] == "负"]
    pressure = [rows[key] for key in ("c105", "c205", "r101", "rc101")] \
        + numbered(middle, (0, 4, 7, 10)) + numbered(t1000, (1, 3, 5, 7))
    exact = [rows[key] for key in (
        "c105", "r101", "rc101", "fresh_xltw-test-n1748_p100", "fresh_xltw-test-n1888_p100",
        "fresh_xltw-test-n2401_p100", "road_athens_day_4", "road_athens_day_7")]
    deadline = numbered(t100, (0, 2, 4, 6)) + latency + numbered(t1000, (0, 1, 2, 4, 5, 7)) + routific
    if (len(e500), len(t1000), len(regressions), len(exact), len(pressure), len(deadline)) != (30, 8, 11, 8, 12, 19):
        raise ValueError("An experiment panel differs from its registered size")
    return dict(E500=e500, T1000=t1000, S20=middle+t1000, L11=regressions, Q8=exact, C12=pressure, H19=deadline)


def historical_endpoints():
    with gzip.open(OLD, "rt", encoding="utf-8") as src:
        records = json.load(src)["endpoints"]
    chosen = {}
    for offset, row in enumerate(records):
        if row["budget_s"] != 60 or row["seed"] not in OLD_SEEDS:
            continue
        key = row["case"], row["seed"], row["arm"]
        if key in chosen:
            raise ValueError(f"Duplicate historical result {key}")
        if row["status"] == "FEASIBLE":
            chosen[key] = (offset, row["cpu"])
    return chosen


def case_manifest(panels):
    result = []
    for panel, rows in panels.items():
        for row in rows:
            for n in EXACT_CAPS if panel == "Q8" else (row["N"],):
                case = f'{row["case"]}_first{n}' if panel == "Q8" else row["case"]
                result.append(dict(panel=panel, case_id=case, source_case_id=row["case"], mother=row["mother"],
                                   source=row["source"], group=row["group"], customers=n,
                                   fleet_cap=min(n, row["K"]), projection=f"first{n}" if panel == "Q8" else "original"))
    return result


def run_manifest(panels):
    records = []
    rng = Random(ORDER_SEED)
    history = historical_endpoints()

    def add(experiment, row, seed, variant, method, cap=60, *, block, order, n=None,
            role="NEW", reference="", clock="FROM_RAW", parent=""):
        source = row["case"]
        case = f"{source}_first{n}" if n is not None else source
        cell = f"{experiment}/{case}/{variant}/{method}/s{seed or 'exact'}/t{cap}"
        output = f"results/{cell}/receipt.json" if role == "NEW" else ""
        records.append(dict(experiment=experiment, case_id=case, source_case_id=source, mother=row["mother"],
                            seed=seed, scenario=variant, arm=method, budget_s=cap, clock=clock, shared_parent=parent,
                            execution_block=block, order_in_block=order, role=role, reference=reference,
                            cell_id=cell, planned_receipt=output))
        return cell

    def randomized(arms):
        return rng.sample(list(arms), len(arms))

    joint = panels["E500"] + panels["T1000"]
    for row in joint:
        for seed in FIXED_SEEDS:
            block = f"TARGET_FACTOR/{row['case']}/{seed}"
            opening = f"parents/{row['case']}/strict_economic"
            arms = (*OBJECTIVE_ARMS, *FACTOR_ARMS[:3])
            canonical = {}
            for order, arm in enumerate(randomized(arms), 1):
                experiment = "P0-1" if arm in OBJECTIVE_ARMS else "P0-3"
                canonical[arm] = add(experiment, row, seed, "BASE", arm, block=block,
                                     order=order, clock="COMMON_CONSTRUCTION_CHARGED", parent=opening)
            add("P0-3", row, seed, "BASE", "R1S1", block=block, order="", role="SHARED",
                reference=canonical["A_FULL"], clock="COMMON_CONSTRUCTION_CHARGED", parent=opening)

    for row in panels["S20"]:
        for seed in (75111, 75112):
            combinations = [(s, m) for s in SENSITIVITY for m in (V2_ARM, CACHE)]
            for order, (scenario, arm) in enumerate(randomized(combinations), 1):
                add("P0-2", row, seed, scenario, arm, block=f"SENS/{row['case']}/{seed}", order=order)

    for row in joint:
        for seed in OLD_SEEDS:
            cores = set()
            for arm in METHODS:
                offset, cpu = history[row["case"], seed, arm]
                cores.add(cpu)
                add("P0-4", row, seed, "CORE", arm, block=f"SEED_CORE/{row['case']}/{seed}", order="",
                    role="HISTORICAL", reference=f"{OLD.relative_to(V2).as_posix()}#endpoints[{offset}]")
            if len(cores) != 1:
                raise ValueError(f"Mixed historical cores for {row['case']} seed {seed}")
        for seed in NEW_MAIN_SEEDS:
            for order, arm in enumerate(randomized(METHODS), 1):
                add("P0-4", row, seed, "CORE", arm, block=f"SEED_CORE/{row['case']}/{seed}", order=order)
    for row in panels["L11"]:
        for seed in LOSS_SEEDS:
            for order, arm in enumerate(randomized(METHODS), 1):
                add("P0-4", row, seed, "PRIOR_LOSS", arm, block=f"SEED_LOSS/{row['case']}/{seed}", order=order)

    for row in panels["Q8"]:
        for n, cap in EXACT_CAPS.items():
            block = f"EXACT/{row['case']}/first{n}"
            add("P1-1", row, "", "BASE", "PROOF", cap, block=block, order=0, n=n, clock="CERTIFICATION")
            arms = [(seed, m) for seed in (75141, 75142, 75143) for m in (V2_ARM, CACHE)]
            for order, (seed, arm) in enumerate(randomized(arms), 1):
                add("P1-1", row, seed, "BASE", arm, block=block, order=order, n=n)

    for row in panels["C12"]:
        for seed in (75151, 75152):
            combinations = [(s, m) for s in PRESSURE for m in (V2_ARM, CACHE)]
            for order, (scenario, arm) in enumerate(randomized(combinations), 1):
                add("P1-2", row, seed, scenario, arm, block=f"PRESSURE/{row['case']}/{seed}", order=order)

    for row in panels["H19"]:
        arms = [(cap, m) for cap in (30, 60) for m in (V2_ARM, CACHE)]
        for order, (cap, arm) in enumerate(randomized(arms), 1):
            add("P1-3", row, 75161, f"HARD_{cap}", arm, cap, block=f"HARD/{row['case']}/75161",
                order=order, clock="END_TO_END_HARD")
    return records


def write_csv(filename, rows):
    with (HERE / filename).open("w", newline="", encoding="utf-8-sig") as out:
        writer = csv.DictWriter(out, fieldnames=list(rows[0]))
        writer.writeheader()
        writer.writerows(rows)


def main():
    panels = source_panels(read_cases())
    cases, runs = case_manifest(panels), run_manifest(panels)
    counts = Counter((r["experiment"], r["role"]) for r in runs)
    intended = {
        ("P0-1", "NEW"): 456, ("P0-2", "NEW"): 720,
        ("P0-3", "NEW"): 342, ("P0-3", "SHARED"): 114,
        ("P0-4", "NEW"): 393, ("P0-4", "HISTORICAL"): 342,
        ("P1-1", "NEW"): 168, ("P1-2", "NEW"): 336, ("P1-3", "NEW"): 76,
    }
    if counts != intended or len({r["cell_id"] for r in runs}) != len(runs):
        raise ValueError(f"Incorrect experiment accounting: {counts}")
    blocks = defaultdict(list)
    for row in runs:
        if row["role"] == "NEW":
            blocks[row["execution_block"]].append(row["order_in_block"])
    if any(len(set(order)) != len(order) for order in blocks.values()):
        raise ValueError("Duplicate randomized slot within an execution block")
    write_csv("实例清单.csv", cases)
    write_csv("运行登记.csv", runs)
    work = Counter()
    for row in runs:
        if row["role"] == "NEW":
            work[row["experiment"]] += row["budget_s"]
    print(json.dumps(dict(case_rows=len(cases), logical_cells=len(runs),
                          new=sum(n for (e, role), n in counts.items() if role == "NEW"),
                          budget_seconds=dict(work), total_budget_seconds=sum(work.values())), ensure_ascii=False))


if __name__ == "__main__":
    main()
