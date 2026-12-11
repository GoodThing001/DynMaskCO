"""Admit supplementary projections while preserving the prior data roles."""
from collections import Counter
import json
from pathlib import Path
import subprocess
import sys

HERE = Path(__file__).resolve().parent
V2 = HERE.parent
ROOT = V2.parents[1]
STUDIES = V2.parent / "paper_preparation_20261023/bottleneck_plan"
XTW_ARCHIVE = V2 / "confirmation500_01/XLTW-Test.7z"
XLTW_IDS = (1608, 1701, 1841, 1981, 2447, 2541, 2634, 2727)
SIZES = (100, 500, 1000)
sys.path[:0] = [str(V2 / path) for path in ("round153", "round142", "data")]
sys.path[:0] = [str(ROOT / "C-VRP_Cold-chainVehicleRoutingProblem/scripts/static_profit"),
                str(STUDIES / "maskco_heatmap_calibration_20261119")]
from admission_dev import FreightDevTask, development_entries
from native_size import ProjectionTask, specialize
from prepare_holdouts import xtw
from profit_core import load_config, load_original, nearest_neighbour_witness


def load(path):
    return json.loads(path.read_text(encoding="utf-8"))


def coordinates(nodes):
    return Counter(tuple(r[1:3]) for r in nodes[1:])


def overlap(left, right):
    return sum((left & right).values()) / min(left.total(), right.total())


def admissible(nodes, reserved):
    coords = coordinates(nodes)
    return max((overlap(coords, other) for other in reserved), default=0.0)


def xltw_read(member):
    return xtw(subprocess.check_output(["tar", "-xOf", str(XTW_ARCHIVE), member]))


def large_cases():
    old = load(V2 / "external_scale01/panel.json")
    frozen = load(V2 / "confirmation500_01/ADMISSION.json")["chosen"]
    used = {r["mother"] + ".vrp" for r in old if r["source"] == "XLTW"}
    protected = used | {r["member"] for r in frozen}
    # The archived admission checked the protected split. Coordinates are only read
    # here to measure overlap for the new mothers, never to produce a solve panel.
    reserved = [coordinates(xltw_read(member)[2]) for member in sorted(protected)]
    for dimension in XLTW_IDS:
        member = f"XLTW-Test-n{dimension}.vrp"
        if member in protected:
            raise ValueError(f"Previously reserved XLTW mother: {member}")
        name, capacity, nodes = xltw_read(member)
        fraction = admissible(nodes, reserved)
        if fraction > .10:
            raise ValueError(f"XLTW mother exceeds geometry admission: {name} {fraction}")
        reserved.append(coordinates(nodes))
        source = "XLTW1xxx" if dimension < 2000 else "XLTW2xxx"
        yield source, name, capacity, nodes, "XLTW-Test.7z/" + member, fraction


def projection(source, mother, nodes, config, origin):
    n = len(nodes) - 1
    row = dict(case=f"supp_{mother.lower()}_p{n}", mother=mother, source=source, N=n, nodes=nodes,
               config=config, condition=dict(profile="main_Product1", minimum_quality=.8, value_multiplier=1,
                                             customer_count=n, fleet_limit=n), provenance=origin)
    task = ProjectionTask(row)
    for customer in range(1, n + 1):
        if not task.route((customer,)).feasible:
            raise ValueError(f"Infeasible mandatory singleton in {row['case']}: {customer}")
    witness = specialize(nearest_neighbour_witness, [("range(1, 101)", f"range(1, {n+1})")],
                         nearest_neighbour_witness.__globals__.copy())
    routes = [list(r.route) for r in witness(task.model, True)]
    row.update(initial_routes=routes, initial_U=task.evaluate(routes, audit=True)["net_benefit_U"])
    return row


def main():
    cfg = load_config()
    rows = []
    for source, name, capacity, raw, origin, fraction in large_cases():
        scale = 1440 / raw[0][5]
        for n in SIZES:
            if len(raw) < n + 1 or [row[0] for row in raw[:n+1]] != list(range(n+1)):
                raise ValueError(f"Author prefix cannot be reconstructed: {name}")
            nodes = [[i, x*scale, y*scale, 20000*demand/capacity, first*scale, last*scale, service*scale]
                     for i, (_, x, y, demand, first, last, service) in enumerate(raw[:n+1])]
            rows.append(projection(source, name, nodes, cfg, dict(member=origin, role="supplementary_development",
                                   raw_customers=len(raw)-1, maximum_parent_overlap=fraction)))
    cases = sorted({r["case"] for r in load(V2 / "solomon_v2_01/panel.json")})
    for case in cases:
        original = load_original(case, cfg)
        rows.append(projection("Solomon", case, original["nodes"], cfg,
                               dict(member=f"VRPTWQ-Solomon original/{case}", role="historical_cross_dataset")))
    for case, entry in development_entries().items():
        registered = FreightDevTask(case)
        rows.append(projection("VRPPDL", entry["source_delivery_day"], registered.ins["nodes"], registered.c,
                               dict(member=entry["raw_file"], role="historical_development", country=entry["country"],
                                    source_node_ids=registered.source_node_ids,
                                    projection_relative_error=registered.projection_relative_error)))
    (HERE / "panel.json").write_text(json.dumps(rows, allow_nan=False), encoding="utf-8")
    print(Counter((r["source"], r["N"]) for r in rows))
    print([(r["source"], r["mother"], r["provenance"].get("maximum_parent_overlap"))
           for r in rows if r["N"] == 1000])


if __name__ == "__main__":
    main()
