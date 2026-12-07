"""One fixed decision for a complete 38-case, two-seed, five-arm matrix."""
from __future__ import annotations

from math import fsum, isfinite


ARMS = ("B60", "G", "P", "Z", "ALNS60")
SEEDS = (8100, 8101)


def decide(rows: list[dict], cases: dict[str, str]) -> dict:
    """Rows carry case, seed, arm, audited net benefit U; partial input has no verdict."""
    if len(cases) != 38 or set(cases.values()) != {"R", "RC"}:
        return {"status": "NOT_COMPLETE", "reason": "case identity"}
    data = {}
    for row in rows:
        key = (row["case"], row["seed"], row["arm"])
        value = row.get("net_benefit_U")
        if key in data or row["case"] not in cases or row["seed"] not in SEEDS or row["arm"] not in ARMS or value is None or not isfinite(value):
            return {"status": "NOT_COMPLETE", "reason": "invalid or duplicate result"}
        data[key] = value
    expected = {(case, seed, arm) for case in cases for seed in SEEDS for arm in ARMS}
    if set(data) != expected:
        return {"status": "NOT_COMPLETE", "reason": "partial matrix"}
    differences = {}
    for other in ("B60", "P", "Z", "ALNS60"):
        per_case = {case: fsum(data[case, seed, "G"] - data[case, seed, other]
                               for seed in SEEDS) / 2 for case in cases}
        by_geometry = {geometry: fsum(v for case, v in per_case.items()
                                      if cases[case] == geometry) /
                       sum(cases[case] == geometry for case in cases)
                       for geometry in ("R", "RC")}
        differences[other] = dict(per_case=per_case, by_geometry=by_geometry,
                                  macro=fsum(by_geometry.values()) / 2)
    b = differences["B60"]
    alns = differences["ALNS60"]
    passed = (b["macro"] >= 25 and all(v > 0 for v in b["by_geometry"].values())
              and sum(v > 0 for v in b["per_case"].values()) >= 20
              and min(b["per_case"].values()) >= -25
              and differences["P"]["macro"] > 0
              and differences["Z"]["macro"] > 0
              and alns["macro"] >= 25 and all(v > 0 for v in alns["by_geometry"].values()))
    return {"status": "PASS_DEVELOPMENT_RULE" if passed else "STOP_FIXED_RECIPE",
            "G_minus_B_macro_U": b["macro"],
            "G_minus_B_by_geometry_U": b["by_geometry"],
            "G_minus_B_positive_cases": sum(v > 0 for v in b["per_case"].values()),
            "G_minus_B_worst_case_U": min(b["per_case"].values()),
            "G_minus_P_macro_U": differences["P"]["macro"],
            "G_minus_Z_macro_U": differences["Z"]["macro"],
            "G_minus_ALNS_macro_U": alns["macro"],
            "G_minus_ALNS_by_geometry_U": alns["by_geometry"]}
