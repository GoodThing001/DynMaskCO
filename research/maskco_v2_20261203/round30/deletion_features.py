"""Measure parent-only released economic burden for each customer and mask."""

import argparse
import json
from pathlib import Path
import sys
from time import perf_counter

HERE = Path(__file__).resolve().parent
sys.path.insert(0, str(HERE.parent / "round24"))
from mask_probe import local_task

EPS = 1e-6


def read(path):
    return json.loads(path.read_text(encoding="utf-8-sig"))


def main():
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument("--input", type=Path, required=True)
    parser.add_argument("--output", type=Path, required=True)
    args = parser.parse_args()
    began = perf_counter()
    plan, audit = read(args.input / "plan.json"), read(args.input / "summary.json")
    if (audit["status"], audit["parents"], audit["pools"], audit["trials"],
            audit["independent_repair_and_split_audits"]) != ("COMPLETE", 30, 960, 2880, 5760):
        raise ValueError("Completed original-source parent and repair audit required")
    task_type, _ = local_task()
    parents, max_error, deletions = {}, 0.0, 0
    for parent_id, parent in plan["parents"].items():
        started = perf_counter()
        task = task_type(parent["case"])
        coefficient = task.c["money"]["distance_U_per_km"]
        X = {}
        for original in parent["parent_routes"]:
            route = tuple(original)
            before = task.route(route)
            if not before.feasible:
                raise ValueError("Frozen parent route is infeasible")
            for index, node in enumerate(route):
                reduced = route[:index] + route[index + 1:]
                if reduced:
                    after = task.route(reduced)
                    if not after.feasible:
                        raise ValueError("Single deletion made a registered parent route infeasible")
                    value, loss, distance, cold = (after.net_benefit, after.quality_loss_value,
                                                   after.distance, after.refrigeration_cost)
                else:
                    value = loss = distance = cold = 0.0
                mass = task.ins["nodes"][node][3]
                quality = before.stops[index]["quality"]
                delivered = task.model.price * mass * quality
                own_loss = task.model.price * mass * (1 - quality)
                externality = value - before.net_benefit + delivered
                other_quality = before.quality_loss_value - loss - own_loss
                distance_gain = coefficient * (before.distance - distance)
                cold_gain = before.refrigeration_cost - cold
                error = abs(other_quality + distance_gain + cold_gain - externality)
                max_error = max(max_error, error)
                if error > EPS:
                    raise ValueError("Deletion economic components do not sum to the released burden")
                X[node] = dict(customer=node, original_customer_id=parent["source_customer_ids"][node],
                               released_U=externality, other_customer_quality_gain_U=other_quality,
                               distance_gain_U=distance_gain, refrigeration_gain_U=cold_gain)
                deletions += 1
        if sorted(X) != list(range(1, 101)):
            raise ValueError("Parent-only features require exactly the registered hundred customers")
        parents[parent_id] = dict(case=parent["case"], node_features=X,
                                  feature_preparation_s=perf_counter() - started)
    rows = []
    for line in (args.input / "labels.jsonl").read_text(encoding="utf-8").splitlines():
        label = json.loads(line)
        features = parents[label["parent_id"]]["node_features"]
        value = sum(features[node]["released_U"] for node in label["customers"])
        rows.append({**label, "sum_E_i": value,
                     "pre_action_features": {**label["pre_action_features"], "route_deletion_externality_U": value}})
    if len(rows) != 960 or deletions != 3000:
        raise ValueError("Unexpected feature coverage for the fixed parent panel")
    args.output.mkdir(parents=True, exist_ok=False)
    with (args.output / "labels.jsonl").open("w", encoding="utf-8") as stream:
        for row in rows:
            stream.write(json.dumps(row, allow_nan=False) + "\n")
    (args.output / "node_features.json").write_text(json.dumps(parents, allow_nan=False) + "\n", encoding="utf-8")
    values = [node["released_U"] for parent in parents.values() for node in parent["node_features"].values()]
    summary = dict(status="PASS", parents=len(parents), pools=len(rows), route_deletions=deletions,
                   max_decomposition_error_U=max_error, negative_externality_nodes=sum(value < -EPS for value in values),
                   feature_s=sum(parent["feature_preparation_s"] for parent in parents.values()),
                   total_s=perf_counter() - began,
                   min_released_U=min(values), max_released_U=max(values),
                   scope="parent-only deletion features; no new repairs or confirmation data")
    (args.output / "summary.json").write_text(json.dumps(summary, indent=2) + "\n", encoding="utf-8")
    print(json.dumps(summary, indent=2))


if __name__ == "__main__":
    main()
