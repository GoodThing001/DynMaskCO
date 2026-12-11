"""Replay the strict routes and summarize the supplemental paired design."""
from collections import defaultdict
import json
from pathlib import Path
from statistics import fmean, median
import sys

import numpy as np

from run import HERE, REFS, arms, blocks

sys.path.insert(0, str(HERE.parent / "round163"))
from report import ProjectionTask, flatten, load, write_table

TOLERANCE = .01


def validate(folder):
    mode = folder.name
    regret_test = mode == "regret01"
    expected = {(r["case"], seed): r for r, seed in blocks(mode)}
    grouped = defaultdict(dict)
    first_fleets = defaultdict(dict)
    counts = defaultdict(int)
    max_error = 0.0
    for record in load(folder):
        case, seed, arm = (record[k] for k in ("case", "seed", "arm"))
        row = expected[case, seed]
        n = row["N"]
        if arm not in arms(row, mode) or arm in grouped[case, seed] or record["cap_s"] != 60:
            raise ValueError(f"Unregistered or duplicate endpoint: {case} {seed} {arm}")
        if any(record[k] != row[k] for k in ("source", "mother", "N")):
            raise ValueError(f"Experiment identity differs: {case} {seed} {arm}")
        audit_task = ProjectionTask(row)
        traces = [("accepted_states", record["history"], True)]
        started = record.get("restart_history", [])
        if bool(started) != (n == 100 and arm in {"candidate", "nearest_start", "heatmap_start", "no_regret_restart"}):
            raise ValueError(f"Wrong restart policy: {case} {seed} {arm}")
        if started:
            if started[0]["routes"] != row["initial_routes"] or started[0]["elapsed_s"] < 29.95:
                raise ValueError(f"Second initializer did not reproduce the registered nearest fleet: {case}")
            traces.append(("restart_states", started, True))
        if arm == "ALNS+":
            traces.append(("alns_walk_states", record.get("alns_walk", []), False))
        if arm == "nearest_start" or arm in REFS:
            first = record["history"][0]
            if first["routes"] != row["initial_routes"] or abs(first["U"] - row["initial_U"]) > 1e-6:
                raise ValueError(f"Nearest initializer changed: {case} {seed} {arm}")
        if regret_test:
            first_fleets[case, seed][arm] = record["history"][0]["routes"]
            if arm == "no_regret_restart" and (record["search"]["restarts"] or
                    any(e["origin"] == "regret_restart" for _, hist, _ in traces for e in hist)):
                raise ValueError(f"Regret restart ran in the disabled arm: {case} {seed}")
        for key, events, monotone in traces:
            last_t, last_u = 0, -float("inf")
            for event in events:
                u = audit_task.evaluate(event["routes"], audit=True)["net_benefit_U"]
                err = abs(u - event["U"])
                if err > 1e-6 or not last_t <= event["elapsed_s"] <= 60 or (monotone and u <= last_u):
                    raise ValueError(f"Replay failed: {case} {seed} {arm} {key}")
                counts[key] += 1
                counts["routes"] += len(event["routes"])
                max_error = max(max_error, err)
                last_t, last_u = event["elapsed_s"], u
        if record["history"][-1]["U"] != record["terminal_U"]:
            raise ValueError(f"Wrong selected endpoint: {case} {arm}")
        for t in (45, 60):
            eligible = [e["U"] for e in record["history"] if e["elapsed_s"] <= t]
            if record["snapshots"][str(t)] != (eligible[-1] if eligible else None):
                raise ValueError(f"Snapshot differs from the accepted trace: {case} {seed} {arm}")
        flat = flatten(record)
        flat["dataset"] = "XLTW" if flat["source"].startswith("XLTW") else flat["source"]
        flat["country"] = row["provenance"].get("country")
        terminal = record["terminal_score"]
        for field in ("used_vehicles", "distance_km", "quality_loss_value_U", "refrigeration_cost_U"):
            flat[f"terminal_{field}"] = terminal[field]
        grouped[case, seed][arm] = flat
        counts["endpoints"] += 1
        if counts["endpoints"] % 100 == 0:
            print(f"Replayed {counts['endpoints']} endpoints and {counts['routes']} route occurrences", flush=True)
    if set(grouped) != set(expected):
        raise ValueError("Missing or extra blocks in the recovered batch")
    for block, records in grouped.items():
        if set(records) != set(arms(expected[block], mode)) or len({r["core"] for r in records.values()}) != 1:
            raise ValueError(f"Incomplete arms or CPU mismatch: {block}")
        other = "no_regret_restart" if regret_test else "heatmap_start"
        if records["candidate"]["candidates"] != records[other]["candidates"]:
            raise ValueError(f"Unequal exact candidate budget: {block} {other}")
        if regret_test and first_fleets[block]["candidate"] != first_fleets[block][other]:
            raise ValueError(f"Different initial fleets in regret restart ablation: {block}")
    return grouped, dict(**counts, blocks=len(grouped), maximum_error_U=max_error)


def scopes(rows):
    for size in sorted({r["N"] for r in rows}):
        scaled = [r for r in rows if r["N"] == size]
        yield size, "data_equal", scaled
        for name in sorted({r["dataset"] for r in scaled}):
            group = [r for r in scaled if r["dataset"] == name]
            yield size, name, group
            if name == "XLTW":
                for layer in sorted({r["source"] for r in group}):
                    yield size, layer, [r for r in group if r["source"] == layer]


def mean_and_interval(strata, rng):
    # Give each dataset equal weight, then each admitted stratum of that dataset equal weight.
    dataset_count = len({d for d, _ in strata})
    weights = {key: 1 / (dataset_count * sum(d == key[0] for d, _ in strata)) for key in strata}
    mean = sum(fmean(values)*weights[key] for key, values in strata.items())
    if any(len(values) < 2 for values in strata.values()):
        return mean, None, None
    draws = sum(rng.choice(values, size=(10000, len(values)), replace=True).mean(axis=1)*weights[key]
                for key, values in strata.items())
    lo, hi = np.percentile(draws, [2.5, 97.5])
    return mean, lo, hi


def effects(grouped, endpoints, regret_test):
    rng = np.random.default_rng(73849)
    output = []
    for n, scope, group in scopes([r for r in endpoints if r["arm"] == "candidate"]):
        if regret_test:
            contrasts = [("candidate", "no_regret_restart")]
        else:
            contrasts = [("candidate", a) for a in REFS + ("nearest_start", "construct_only")]
            contrasts.append(("heatmap_start", "candidate"))
            if n == 100:
                contrasts.append(("candidate", "single_start"))
        for candidate, ref in contrasts:
            for measure, value_key in (("first", "construct_U"), ("45", "U45"), ("60", "U60")):
                per_mother = defaultdict(list)
                for row in group:
                    block = grouped[row["case"], row["seed"]]
                    left = block[candidate][value_key]
                    right = row["construct_U"] if ref == "construct_only" else block[ref][value_key]
                    if left is None or right is None:
                        raise ValueError(f"Registered snapshot is missing: {row['case']} {candidate} {ref}")
                    key = (row["dataset"], row["source"], row["mother"])
                    per_mother[key].append(left - right)
                strata = defaultdict(list)
                for (dataset, stratum, _), values in per_mother.items():
                    strata[dataset, stratum].append(fmean(values))
                mean, lo, hi = mean_and_interval(strata, rng)
                vals = [v for dataset_values in strata.values() for v in dataset_values]
                output.append(dict(N=n, scope=scope, measure=measure, candidate=candidate, reference=ref,
                                   mothers=len(vals), delta_U=mean, lo_U=lo, hi_U=hi,
                                   wins=sum(v > TOLERANCE for v in vals),
                                   ties=sum(abs(v) <= TOLERANCE for v in vals),
                                   losses=sum(v < -TOLERANCE for v in vals)))
    return output


def methods(endpoints):
    output = []
    for n, scope, group in scopes(endpoints):
        for arm in sorted({r["arm"] for r in group}):
            records = [r for r in group if r["arm"] == arm]
            row = dict(N=n, scope=scope, arm=arm, endpoints=len(records),
                       mothers=len({r["mother"] for r in records}),
                       first_fleet_s=median(r["first_fleet_s"] for r in records),
                       wall_s=median(r["wall_s"] for r in records))
            for key in ("construct_U", "U45", "U60"):
                groups = defaultdict(lambda: defaultdict(list))
                for r in records:
                    groups[r["dataset"]][r["source"]].append(r[key])
                row[key] = fmean(fmean(map(fmean, per_layer.values())) for per_layer in groups.values())
            output.append(row)
    return output


def main():
    folder = HERE / sys.argv[1]
    grouped, audit = validate(folder)
    endpoints = [r for block in grouped.values() for r in block.values()]
    write_table(folder / "endpoints.csv", endpoints)
    paired = effects(grouped, endpoints, folder.name == "regret01")
    write_table(folder / "effects.csv", paired)
    write_table(folder / "methods.csv", methods(endpoints))
    (folder / "independent_audit.json").write_text(json.dumps(audit, indent=2), encoding="utf-8")
    print(json.dumps(audit), flush=True)
    for n, scope, group in scopes([r for r in endpoints if r["arm"] == "candidate"]):
        if scope == "data_equal":
            print(n, "candidate median first fleet seconds", round(median(r["first_fleet_s"] for r in group), 3))
    for row in paired:
        if row["scope"] == "data_equal" and row["measure"] == "60":
            print(row["N"], row["candidate"], row["reference"], round(row["delta_U"], 2),
                  row["wins"], row["ties"], row["losses"])


if __name__ == "__main__":
    main()
