"""Admit author-ordered, non-overlapping XLTW projections for prospective scoring."""
from collections import Counter
import json
from pathlib import Path
import sys

HERE = Path(__file__).resolve().parent
V2 = HERE.parents[1]
sys.path.insert(0, str(V2 / "round164"))
import panel as supplementary
sys.path.insert(0, str(V2 / "confirmation500_01"))
import prepare_inputs

IDS = (1654, 1748, 1794, 1888, 2401, 2494, 2587, 2681)
SIZES = (100, 500, 1000)


def footprints(nodes):
    return {str(k): supplementary.coordinates(nodes[:k+1]) for k in (*SIZES, len(nodes)-1) if k < len(nodes)}


def main():
    registry = prepare_inputs.history()
    old = supplementary.load(V2 / "external_scale01/panel.json")
    frozen = supplementary.load(V2 / "confirmation500_01/ADMISSION.json")["chosen"]
    reserved = {r["mother"] + ".vrp" for r in old if r["source"] == "XLTW"}
    reserved.update(r["member"] for r in frozen)
    reserved.update(f"XLTW-Test-n{i}.vrp" for i in supplementary.XLTW_IDS)
    for member in sorted(reserved):
        registry.update({member + "#" + k: coords for k, coords in footprints(supplementary.xltw_read(member)[2]).items()})
    rows, records = [], []
    for dim in IDS:
        member = f"XLTW-Test-n{dim}.vrp"
        if member in reserved:
            raise ValueError(f"Previously used member {member}")
        name, capacity, raw = supplementary.xltw_read(member)
        shapes = footprints(raw)
        matches = {k: prepare_inputs.overlap(coords, registry) for k, coords in shapes.items()}
        if max(v["fraction"] for v in matches.values()) >= .1:
            raise ValueError(f"Geometry overlap at {member}: {matches}")
        registry.update({member + "#" + k: shape for k, shape in shapes.items()})
        stratum = "XLTW1xxx" if dim < 2000 else "XLTW2xxx"
        scale = 1440 / raw[0][5]
        for n in SIZES:
            if [r[0] for r in raw[:n+1]] != list(range(n+1)):
                raise ValueError(f"Nonsequential original customer IDs in {member}")
            nodes = [[i, x*scale, y*scale, 20000*d/capacity, a*scale, b*scale, service*scale]
                     for i, x, y, d, a, b, service in raw[:n+1]]
            role = dict(member=member, role="prospective_cross_mother_verification",
                        raw_customers=len(raw)-1, coordinate_match=matches[str(n)])
            row = supplementary.projection(stratum, name, nodes, supplementary.load_config(), role)
            row["case"] = f"fresh_{name.lower()}_p{n}"
            rows.append(row)
        records.append(dict(mother=name, source=stratum, coordinates=matches))
    (HERE / "panel.json").write_text(json.dumps(rows, allow_nan=False), encoding="utf-8")
    (HERE / "admission.json").write_text(json.dumps(records, indent=2), encoding="utf-8")
    print(f"{len(records)} mothers, {len(rows)} feasible fleet projections")


if __name__ == "__main__":
    main()
