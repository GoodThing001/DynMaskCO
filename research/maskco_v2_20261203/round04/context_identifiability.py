"""Locate equal feature vectors with different exact gains in frozen action corpora."""

from bisect import bisect_right
from collections import Counter
from dataclasses import dataclass
import json
from math import fsum
from pathlib import Path
import sys

HERE = Path(__file__).resolve().parent
ROUND01 = HERE.parent / "round01"
DATA = HERE.parent / "data"
sys.path[:0] = [str(ROUND01), str(DATA)]
from archived_replay import archived_events
from replay import ProfitTask, Scope, identity, restricted_scope
from admission_dev import FreightDevTask

import numpy as np
import psutil

CORPORA = {
    "freight_customer": HERE.parent / "round03/customer_training01/actions.jsonl",
    "R_RC_local": ROUND01 / "result01/actions.jsonl",
    "R_RC_whole": ROUND01 / "archive_result01/actions.jsonl",
}
FEATURE_EPS = 1e-8
GAIN_EPS_U = 1e-4


@dataclass
class Sample:
    source: str
    context: dict
    ordinal: int
    order: tuple
    feature: tuple
    gain: float
    removed: tuple
    inserted: tuple


def edges(order):
    return set(zip((0, *order), (*order, 0)))


def corpus():
    samples = []
    for source, path in CORPORA.items():
        with path.open(encoding="utf-8") as handle:
            for line in handle:
                context = json.loads(line)
                original = edges(context["base_order"])
                for ordinal, action in enumerate(context["actions"]):
                    order = tuple(action["order"])
                    candidate = edges(order)
                    feature = (action["distance"], action["economy"], *action["features"])
                    samples.append(Sample(source, context, ordinal, order, feature, action["gain_U"],
                                          tuple(sorted(original - candidate)), tuple(sorted(candidate - original))))
    return samples


def collisions(samples):
    # Limit the search on the first original float; confirm every component
    # at full precision. Neither candidate identity nor vectors use fingerprints.
    ordered = sorted(samples, key=lambda sample: sample.feature[0])
    matrix = np.asarray([sample.feature for sample in ordered])
    keys = matrix[:, 0].tolist()
    for index, sample in enumerate(ordered):
        stop = bisect_right(keys, sample.feature[0] + FEATURE_EPS, index + 1)
        if stop == index + 1:
            continue
        same = (np.abs(matrix[index + 1:stop] - matrix[index]) <= FEATURE_EPS).all(axis=1)
        for offset in np.flatnonzero(same):
            other = ordered[index + 1 + int(offset)]
            if abs(sample.gain - other.gain) > GAIN_EPS_U:
                yield sample, other


def parent_states(pairs):
    required = {(sample.context["state"], sample.context["bundle"])
                for pair in pairs for sample in pair if sample.source == "R_RC_whole"}
    found = {}
    for slot, task_identity, events in archived_events():
        for event in events:
            key = slot, event["ordinal"]
            if key in required:
                found[key] = task_identity, event["input_routes"], event["input_U"]
    if set(found) != required:
        raise ValueError("An observed collision lacks its archived current parent partition")
    return found


def known_route_features(task, routes, affected):
    quantities = task.ins["nodes"]
    capacity = task.c["routing"]["capacity_kg"]
    out = {}
    for index, route in enumerate(routes):
        observed = sorted(affected.intersection(route))
        if not observed:
            continue
        value = task.route(tuple(route))
        if not value.feasible:
            raise ValueError("A frozen current route is infeasible")
        load = fsum(quantities[customer][3] for customer in route)
        for customer in observed:
            position = route.index(customer)
            stop = value.stops[position]
            downstream = route[position + 1:]
            out[str(customer)] = {
                "route_index_zero_based": index, "position_zero_based": position, "route_customers": len(route),
                "route": route, "load_kg": load, "capacity_remaining_kg": capacity - load,
                "completion_age_min": stop["completion"] - value.departure,
                "quality_margin": stop["quality"] - task.model.minimum,
                "service_start_slack_min": quantities[customer][5] - stop["start"],
                "suffix_value_sensitivity_U_per_min": task.model.price * task.model.rate * fsum(
                    quantities[remaining][3] for remaining in downstream),
                "suffix_wait_min": fsum(row["wait"] for row in value.stops[position + 1:]),
            }
    return out


def enrich(sample, parents, tasks):
    context = sample.context
    case = context["case"]
    copied = {"source": sample.source, "case": case, "state": context["state"], "bundle": context["bundle"],
              "candidate_index_zero_based": sample.ordinal, "base_order": context["base_order"],
              "candidate_order": sample.order, "removed_arcs": sample.removed, "inserted_arcs": sample.inserted,
              "features": sample.feature, "gain_U": sample.gain, "condition": None}
    if sample.source == "freight_customer":
        parent = context["parent_routes"]
        reference_U = context["reference"]["strict_U"]
        task_identity = context["case_identity"]
        original_ids = context["source_node_ids"]
        copied["source_delivery_day"] = context["source_delivery_day"]
        copied["candidate_strict_U"] = context["actions"][sample.ordinal]["strict_U"]
        copied["reference_routes"] = context["reference"]["routes"]
    elif sample.source == "R_RC_whole":
        task_identity, parent, parent_U = parents[context["state"], context["bundle"]]
        reference_U = parent_U + context["base_split_lift_U"]
        original_ids = list(range(101))
        copied["candidate_strict_U"] = reference_U + sample.gain
    else:
        # Local audit rows contain the bundle and exact gain. Their complete
        # parent route timelines and absolute Split values are not in this file.
        return copied

    task = tasks[case]
    if task.identity() != task_identity:
        raise ValueError("Frozen current-state task identity differs")
    affected = {node for arcs in (sample.removed, sample.inserted) for arc in arcs for node in arc if node}
    copied.update(
        condition=task_identity["condition"], strict_reference_U=reference_U,
        parent_routes=parent, known_parent_route_features=known_route_features(task, parent, affected),
        original_ids_for_changed_customers={customer: original_ids[customer] for customer in sorted(affected)},
    )
    return copied


def classify(left, right):
    case_match = left["case"] == right["case"]
    condition_match = left["condition"] is not None and left["condition"] == right["condition"]
    same_edit = case_match and (left["removed_arcs"], left["inserted_arcs"]) == (
        right["removed_arcs"], right["inserted_arcs"])
    abs_difference = max(abs(a - b) for a, b in zip(left["features"], right["features"]))
    gain_difference = abs(left["gain_U"] - right["gain_U"])
    separated = []
    left_features, right_features = left.get("known_parent_route_features", {}), right.get("known_parent_route_features", {})
    numeric = ("load_kg", "capacity_remaining_kg", "completion_age_min", "quality_margin", "service_start_slack_min",
               "suffix_value_sensitivity_U_per_min", "suffix_wait_min")
    if same_edit and condition_match:
        for customer in sorted(left_features.keys() & right_features.keys(), key=int):
            before, after = left_features[customer], right_features[customer]
            changed = {name: after[name] - before[name] for name in numeric
                       if abs(after[name] - before[name]) > FEATURE_EPS}
            if changed:
                separated.append({"customer": int(customer), "right_minus_left": changed})
    return {"same_case": case_match, "same_condition_verified": condition_match, "same_directed_arc_edit": same_edit,
            "same_stored_state_and_bundle": (left["source"], left["state"], left["bundle"]) == (
                right["source"], right["state"], right["bundle"]),
            "exact_feature_float_equality": abs_difference == 0.0, "max_feature_difference": abs_difference,
            "gain_difference_U": gain_difference, "known_parent_context_differences": separated,
            "left": left, "right": right}


def main():
    psutil.Process().cpu_affinity([6])
    samples = corpus()
    pairs = list(collisions(samples))
    parents = parent_states(pairs)
    seen = {item.context["case"]: item.source for pair in pairs for item in pair if item.source != "R_RC_local"}
    old = frozenset(identity(case, 0, "train") for case, source in seen.items() if source == "R_RC_whole")
    with restricted_scope(Scope("maskco_v2_current_route_feature_diagnostic", old)):
        tasks = {case: FreightDevTask(case) if source == "freight_customer" else ProfitTask(case, fold=0, role="train")
                 for case, source in seen.items()}
        rows = [classify(enrich(left, parents, tasks), enrich(right, parents, tasks)) for left, right in pairs]
    rows.sort(key=lambda row: -row["gain_difference_U"])
    matched = [row for row in rows if row["same_case"] and row["same_condition_verified"]
               and row["same_directed_arc_edit"] and not row["same_stored_state_and_bundle"]]
    report = {
        "status": "COMPLETE", "logical_cpus": psutil.Process().cpu_affinity(),
        "feature_component_atol": FEATURE_EPS, "minimum_gain_difference_U": GAIN_EPS_U,
        "action_counts": Counter(sample.source for sample in samples),
        "total_feature_collision_pairs_with_different_labels": len(rows),
        "same_case_same_condition_same_edit_cross_state_pairs": len(matched),
        "same_edit_pairs_by_evidence": Counter(row["left"]["source"] for row in matched),
        "different_case_pairs": sum(not row["same_case"] for row in rows),
        "other_same_case_pairs": sum(row["same_case"] for row in rows) - len(matched),
        "exact_float_equality_pairs_in_same_edit": sum(row["exact_feature_float_equality"] for row in matched),
        "same_edit_pairs_separated_by_known_parent_values": sum(bool(row["known_parent_context_differences"])
                                                              for row in matched),
        "pairs": rows,
    }
    output = HERE / "context_identifiability01"
    output.mkdir(exist_ok=False)
    (output / "metrics.json").write_text(json.dumps(report, indent=2, allow_nan=False) + "\n", encoding="utf-8")
    print({key: value for key, value in report.items() if key != "pairs"})


if __name__ == "__main__":
    main()
