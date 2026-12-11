"""Prepare P0-2 cost scenarios and verify their physical input witnesses."""
from collections import Counter
from copy import deepcopy
import csv
import gzip
import json
from pathlib import Path
import sys

HERE = Path(__file__).resolve().parent
sys.path.insert(0, str(HERE.parent/"p0_1_objective"))
from campaign import ROOT, full_score, read, runtime

SCENARIOS = {
    "BASE": (1., 1., 1., "main_Product1"),
    "CD_080": (.8, 1., 1., "main_Product1"),
    "CD_120": (1.2, 1., 1., "main_Product1"),
    "CR_080": (1., .8, 1., "main_Product1"),
    "CR_120": (1., 1.2, 1., "main_Product1"),
    "CS_080": (1., 1., .8, "main_Product1"),
    "CS_120": (1., 1., 1.2, "main_Product1"),
    "K_SLOW": (1., 1., 1., "slow_Product3"),
    "K_FAST": (1., 1., 1., "fast_Product2"),
}


def scenario_row(row, scenario):
    travel, cooling, _, profile = SCENARIOS[scenario]
    config = deepcopy(row["config"])
    money = config["money"]
    money["distance_U_per_km"] *= travel
    fridge = money["refrigeration"]
    fridge["cost_U_per_vehicle_min"] *= cooling
    fridge["coefficient_U_per_W_min"] *= cooling
    return dict(row, config=config, condition=dict(row["condition"], profile=profile))


def scenario_score(task, fleet, scenario):
    score = full_score(task, fleet)
    weight = SCENARIOS[scenario][2]
    frozen_spoilage = score["quality_loss_value_U"]
    score["net_benefit_U"] += (1-weight)*frozen_spoilage
    score["equivalent_loss_cost_U"] -= (1-weight)*frozen_spoilage
    score["quality_loss_value_U"] = weight*frozen_spoilage
    return score


def historical_routes():
    path = ROOT/"budget_validation_20261210/production60_receipts.json.gz"
    with gzip.open(path, "rt", encoding="utf-8") as handle:
        raw = json.load(handle)["endpoints"]
    return {r["case"]: r for r in raw if r["arm"] == "MASKCO_V2" and r["seed"] == 74701
            and r["budget_s"] == 60 and r["status"] == "FEASIBLE"}


def run():
    with (HERE.parent/"实例清单.csv").open(encoding="utf-8-sig", newline="") as handle:
        cases = [r["source_case_id"] for r in csv.DictReader(handle) if r["panel"] == "S20"]
    panel = {row["case"]: row for row in read(ROOT/"all_panels_20261210/panel.json")}
    reference = historical_routes()
    _, _, task_type, _ = runtime()
    records = []
    for case in cases:
        row = panel[case]
        parent = tuple(map(tuple, reference[case]["terminal_routes"]))
        original = task_type(row)
        baseline = full_score(original, parent)
        for scenario, (_, _, weight, profile) in SCENARIOS.items():
            task = task_type(scenario_row(row, scenario))
            reenacted = all(task.route(route).feasible for route in parent)
            if reenacted:
                witness = "ARCHIVED_ROUTE"
                incumbent = parent
            else:
                cover = tuple((i,) for i in range(1,row["N"]+1))
                if row["K"] >= row["N"] and all(task.route(r).feasible for r in cover):
                    witness = "STRICT_SINGLETON_COVER"
                    incumbent = cover
                else:
                    witness = "UNCONFIRMED"
                    incumbent = None
            score = scenario_score(task, incumbent, scenario) if incumbent else None
            if scenario == "BASE" and abs(score["net_benefit_U"]-baseline["net_benefit_U"]) > 1e-6:
                raise ValueError("Baseline scenario differs from its frozen source")
            if task.model.minimum != original.model.minimum or task.model.price != original.model.price:
                raise ValueError("Economic scenario changed nominal revenue or the hard quality limit")
            records.append(dict(case=case,mother=row["mother"],N=row["N"],scenario=scenario,
                profile=profile,quality_rate_per_min=task.model.rate,hard_minimum_quality=task.model.minimum,
                distance_U_per_km=task.c["money"]["distance_U_per_km"],cooling_U_per_min=task.model.cold,
                spoilage_weight=weight,original_fleet_feasible=reenacted,witness=witness,
                witness_U=score["net_benefit_U"] if score else None,
                witness_qmin=score["minimum_quality"] if score else None,
                historical_baseline_U=baseline["net_benefit_U"]))
    if len(cases) != 20 or len(records) != 180:
        raise ValueError("Sensitivity admission does not match the registered S20 matrix")
    with (HERE/"场景准入.csv").open("w",encoding="utf-8-sig",newline="") as out:
        writer=csv.DictWriter(out,fieldnames=list(records[0]))
        writer.writeheader()
        writer.writerows(records)
    print(dict(Counter(r["witness"] for r in records)))


if __name__=="__main__":
    run()
