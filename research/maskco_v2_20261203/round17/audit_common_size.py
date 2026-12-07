"""Rescore the registered common prefix and every accepted scale suffix incumbent."""

import argparse
import json
from pathlib import Path
from statistics import fmean

from common_size import (ARM_ORDER_SEED, ARMS, EPS, MODELS, PROJ, SECONDS, SEED, ExposedP10,
                         common_parent, key, np, read, schedule)


def audit_block(panel, source, job):
    case, size, cpu = job
    name = key(case, size)
    folder = source / name
    plan = read(folder / "plan.json")
    complete = read(folder / "complete.json")
    parent = common_parent(panel, job)
    order = list(ARMS)
    np.random.default_rng(ARM_ORDER_SEED + schedule().index(job)).shuffle(order)
    if (plan["job"] != list(job) or plan["seed"] != SEED or plan["smoke"] is not None or plan["order"] != order
            or plan["common"] != parent or complete != {"status": "COMPLETE", "branches": 3}
            or (source / f"{name}.exit").read_text(encoding="utf8").strip() != "0"):
        raise ValueError(f"Frozen donor, execution order or exit status differs for {name}")
    task, _, _ = panel.task(case, size)
    common = parent["handoff"]
    prefix = parent["charged_prefix_s"]
    records = {}
    checked, max_error = 1, 0.0
    for arm in ARMS:
        row = read(folder / f"{arm}.json")
        models = [path.relative_to(PROJ).as_posix() for path in MODELS] if arm == "old_neural" else []
        policy = "distance_random" if arm == "distance_random" else "hybrid"
        if (row["case"], row["N"], row["logical_cpus"], row["seed"], row["arm"], row["policy"],
                row["common"], row["charged_limit_s"], row["remaining_suffix_s"], row["models"]) != (
            case, size, [cpu], SEED, arm, policy, parent, SECONDS, SECONDS - prefix, models
        ):
            raise ValueError(f"Branch resource, donor, model or search budget changed for {name} {arm}")
        refine = row["refinement"]
        if not prefix - EPS <= refine["started_global_s"] <= SECONDS or (
            abs(refine["seconds_at_entry"] - (SECONDS - refine["started_global_s"])) > EPS
        ) or row["charged_finish_s"] + EPS < refine["started_global_s"] + refine["elapsed_s"]:
            raise ValueError("The measured branch does not fit its charged clock identity")
        last_time, last_value = refine["started_global_s"], common["U"]
        for event in refine["history"]:
            score = task.evaluate(event["routes"], audit=True)
            error = abs(score["net_benefit_U"] - event["U"])
            if (error > EPS or not score["independently_audited"] or event["U"] <= last_value
                    or not last_time <= event["global_elapsed_s"] <= SECONDS):
                raise ValueError("A selected suffix incumbent fails timing, monotonicity or strict audit")
            last_time, last_value = event["global_elapsed_s"], event["U"]
            checked += 1
            max_error = max(max_error, error)
        terminal = refine["history"][-1] if refine["history"] else common
        score = task.evaluate(row["routes"], audit=True)
        error = abs(score["net_benefit_U"] - row["U"])
        if ((row["routes"], row["U"], row["selected_s"]) != (terminal["routes"], terminal["U"], terminal["global_elapsed_s"])
            or error > EPS or not score["independently_audited"]
            or abs(row["gain_over_handoff_U"] - (row["U"] - common["U"])) > EPS):
            raise ValueError("The recorded terminal result fails fresh strict recomputation")
        checked += 1
        max_error = max(max_error, error)
        records[arm] = {field: row[field] for field in ("U", "gain_over_handoff_U", "selected_s", "branch_wall_s",
                                                        "static_sparse_lookup_s")}
        records[arm].update(refinement_timing=refine["timing"], refinement_calls=refine["calls"],
                            first_state_descriptors=refine["states"][0]["available"] if refine["states"] else 0,
                            accepted_updates=len(refine["history"]))
    return {"case": case, "N": size, "cpu": cpu, "charged_prefix_s": prefix,
            "common_handoff_U": common["U"], "rows": records, "checks": checked, "max_error_U": max_error}


def audit(source):
    jobs = schedule()
    plan = read(source / "plan.json")
    complete = read(source / "complete.json")
    if ((plan["jobs"], plan["arms"], plan["seed_for_arm_order"], plan["search_seed"], plan["full_charged_budget_s"],
         plan["expected_branches"], complete["status"], complete["branches"]) != (
          [list(job) for job in jobs], list(ARMS), ARM_ORDER_SEED, SEED, SECONDS, 18, "COMPLETE", 18)):
        raise ValueError("Batch receipt or registered scope differs")
    panel = ExposedP10()
    blocks = [audit_block(panel, source, job) for job in jobs]
    results = {}
    for size in (200, 500):
        group = [block for block in blocks if block["N"] == size]
        means = {}
        for arm in ARMS:
            arms = [block["rows"][arm] for block in group]
            means[arm] = {"gain_U": fmean(row["gain_over_handoff_U"] for row in arms),
                          "candidate_calls": fmean(row["refinement_calls"]["candidate_calls"] for row in arms),
                          "feature_s": fmean(row["refinement_timing"]["features_s"] for row in arms),
                          "prediction_s": fmean(row["refinement_timing"]["prediction_s"] for row in arms),
                          "exact_and_audit_s": fmean(row["refinement_timing"]["exact_and_audit_s"] for row in arms)}
        contrasts = {}
        for left, right in (("old_neural", "distance_random"), ("local_bound", "distance_random"), ("local_bound", "old_neural")):
            values = [block["rows"][left]["U"] - block["rows"][right]["U"] for block in group]
            contrasts[f"{left}_minus_{right}"] = {"mean_U": fmean(values),
                "case_deltas_U": {block["case"]: delta for block, delta in zip(group, values)},
                "wins_ties_losses": [sum(value > EPS for value in values), sum(abs(value) <= EPS for value in values),
                                     sum(value < -EPS for value in values)]}
        results[size] = {"means": means, "contrasts": contrasts}
    return {"status": "PASS", "branches": 18, "common_handoffs": len(blocks), "blocks": blocks,
            "strict_solution_audits": sum(block["checks"] for block in blocks),
            "max_abs_error_U": max(block["max_error_U"] for block in blocks), "by_N": results}


def main():
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument("--input", type=Path, required=True)
    parser.add_argument("--output", type=Path, required=True)
    args = parser.parse_args()
    result = audit(args.input)
    with args.output.open("x", encoding="utf8") as stream:
        json.dump(result, stream, indent=2, allow_nan=False)
        stream.write("\n")
    print(result["status"], result["branches"], result["strict_solution_audits"], flush=True)


if __name__ == "__main__":
    main()
