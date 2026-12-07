"""Admit the ten registered VRPPDL v2 development days to strict evaluation."""

from functools import lru_cache
from hashlib import sha256
from itertools import combinations
import json
import math
import sys

from register_vrppdl import COUNTRIES, CUSTOMERS, DAYS, HERE, RAW, ROOT, SOURCE, read_json

sys.path.insert(0, str(SOURCE))
from freight_admission import arc, delivery_day
from preflight_publication_model_v1 import nearest_neighbour_witness
from profit_core import ProfitTask
from publication_model_v1_strict import PublicationModel, load_config


MAX_PROJECTION_RELATIVE_ERROR = 0.001


@lru_cache(maxsize=1)
def development_entries():
    manifest = read_json(HERE / "vrppdl_manifest.json")
    entries = {entry["case"]: entry for entry in manifest["cases"] if entry["role"] == "development"}
    expected_days = {f"vrppdl_{country.lower()}_{day.lower()}_2_f_p100": f"{country}_{day}_2_F"
                     for country in COUNTRIES for day in DAYS}
    if {case: entry["source_delivery_day"] for case, entry in entries.items()} != expected_days:
        raise ValueError("Development scope differs from the ten registered index-2 delivery days")
    for entry in entries.values():
        path = RAW / f"{entry['source_delivery_day']}.txt"
        if entry["raw_file"] != path.relative_to(ROOT).as_posix():
            raise ValueError(f"Unregistered development source path for {entry['case']}")
    return entries


class FreightDevTask(ProfitTask):
    """Apply the canonical strict 100-customer evaluator to a registered development day."""

    def __init__(self, case):
        try:
            entry = development_entries()[case]
        except KeyError:
            raise ValueError(f"Case is outside the VRPPDL v2 development scope: {case}") from None
        raw_path = ROOT / entry["raw_file"]
        if sha256(raw_path.read_bytes()).hexdigest() != entry["raw_sha256"]:
            raise ValueError(f"Registered original file differs for {case}")
        nodes, source_ids, coordinates, eligible = delivery_day(entry["source_delivery_day"])
        if (source_ids != entry["source_node_ids"] or eligible != entry["eligible_requests"]
                or [row[0] for row in nodes] != list(range(CUSTOMERS + 1))):
            raise ValueError(f"Projected node membership differs from the registration for {case}")
        points = [row[1:3] for row in nodes]
        distance = [[math.dist(left, right) for right in points] for left in points]
        self.projection_relative_error = max(
            abs(distance[i][j] / arc(coordinates[i], coordinates[j])[0] - 1)
            for i, j in combinations(range(CUSTOMERS + 1), 2) if coordinates[i] != coordinates[j]
        )
        geometry = sha256(json.dumps(sorted(coordinates), separators=(",", ":")).encode("utf-8")).hexdigest()
        self.c = load_config()
        self.condition = {"profile": "main_Product1", "minimum_quality": 0.8, "value_multiplier": 1}
        self.ins = {"name": case, "nodes": nodes, "distance": distance, "path": str(raw_path),
                    "sha256": entry["raw_sha256"], "geometry_sha256": geometry}
        self.model = PublicationModel(self.ins, self.c, self.condition["profile"], self.condition["minimum_quality"])
        self.source_node_ids = source_ids
        self.eligible_requests = eligible
        self.fold, self.role = 0, "development"
        self.route = lru_cache(maxsize=30000)(self.model.route)

    def initial(self):
        return tuple(result.route for result in nearest_neighbour_witness(self.model, True))


def admit(task):
    singletons = [task.route((customer,)) for customer in range(1, CUSTOMERS + 1)]
    failures = [{"customer": result.route[0], "source_request": task.source_node_ids[result.route[0]],
                 "reason": result.reason} for result in singletons if not result.feasible]
    outcome = {
        "status": "FAIL" if failures or task.projection_relative_error > MAX_PROJECTION_RELATIVE_ERROR else "PASS",
        "case_identity": task.identity(),
        "eligible_requests": task.eligible_requests,
        "source_node_ids": task.source_node_ids,
        "maximum_projection_relative_error": task.projection_relative_error,
        "infeasible_singletons": failures,
    }
    if outcome["status"] == "PASS":
        routes = task.initial()
        outcome["initial_audit"] = task.evaluate(routes, audit=True)
        outcome["initial_routes"] = routes
        outcome["initial_routes_source_ids"] = [[task.source_node_ids[customer] for customer in route]
                                               for route in routes]
    return outcome


def main():
    results = {case: admit(FreightDevTask(case)) for case in development_entries()}
    passed = sum(row["status"] == "PASS" for row in results.values())
    report = {
        "status": "PASS" if passed == len(results) else "FAIL",
        "scope": "VRPPDL v2 development, registered delivery day index 2",
        "development_cases": len(results),
        "admitted_cases": passed,
        "singleton_checks": len(results) * CUSTOMERS,
        "independently_audited_initializers": passed,
        "maximum_projection_relative_error_allowed": MAX_PROJECTION_RELATIVE_ERROR,
        "cases": results,
    }
    (HERE / "admission_dev01.json").write_text(json.dumps(report, indent=2, allow_nan=False) + "\n", encoding="utf-8")
    print(f"{report['status']} {passed}/{len(results)} development days")
    return int(passed != len(results))


if __name__ == "__main__":
    sys.exit(main())
