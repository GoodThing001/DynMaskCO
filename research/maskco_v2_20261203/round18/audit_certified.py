"""Check every common parent and terminal solution and summarize the paired effects."""

import argparse
from pathlib import Path
from statistics import fmean

from certified_online import (
    ARMS, EPS, GUARDS, MODEL_ARMS, ORDER_SEED, ROUND08, block_name, donor, indexed, np, read, staged, write,
)
from audit_bound import signs, table


BOOTSTRAP_SEED = 72341
DRAWS = 10000
CONTROLS = ("guard_random", "old_neural", "bound_only")
CONTRASTS = tuple(f"guard_neural_minus_{control}_U" for control in CONTROLS)


def gate_metrics(row, arm):
    events = row["gate_events"]
    refine = row["refinement"]
    states = [state["available"] for state in refine["states"] if state["available"]] if arm in GUARDS else []
    if [event["available"] for event in events] != states:
        raise ValueError("Gate log does not cover the prepared candidate states")
    summary = dict.fromkeys(("bound", "neural", "random"), 0)
    for event in events:
        count = event["positive_certificates"]
        maximum = event["max_bound_U"]
        certificate = maximum is not None and maximum > event["reference_U"] + EPS
        priority = "bound" if certificate else "neural" if arm == "guard_neural" else "random"
        if event["secondary_priority"] != priority or certificate != (count > 0) or not 0 <= count <= event["available"]:
            raise ValueError("Gate priority differs from the positive improvement certificate")
        if abs(event["reference_audit_error_U"]) > EPS:
            raise ValueError("Gate reference failed the full-order independent audit")
        summary[priority] += 1
    bound_time = sum(event["bound_s"] for event in events)
    if bound_time > refine["timing"]["features_s"] + EPS or len(events) > refine["calls"]["reference_calls"]:
        raise ValueError("Missing budget charge for gate reference or scoring")
    return {**{f"{k}_gate_states": v for k, v in summary.items()},
            "certificate_count": sum(event["positive_certificates"] for event in events),
            "guard_bound_s": bound_time}


def audit_block(folder, block):
    plan = read(folder / "plan.json")
    case, seed, cpu = (block[key] for key in ("case", "seed", "cpu"))
    task = staged.FreightDevTask(case)
    old = read(ROUND08 / block_name(block) / "plan.json")
    common = donor(task, block)
    order = list(ARMS)
    np.random.default_rng(ORDER_SEED + block["index"]).shuffle(order)
    if any(plan[key] != value for key, value in block.items()) or plan["common"] != common or common != old["shared"] or (
        plan["identity"] != task.identity() or plan["day"] != old["day"] or plan["country"] != old["country"]
        or plan["order"] != order or read(folder / "complete.json")["branches"] != len(ARMS)
    ):
        raise ValueError(f"Registered block, common parent or arm order differs at {folder}")
    parent = common["handoff"]
    prefix = common["charged_prefix_s"]
    cutoff = 60.0 if plan["smoke"] is None else prefix + plan["smoke"]
    independent = task.evaluate(parent["routes"], audit=True)
    if abs(independent["net_benefit_U"] - parent["U"]) > EPS or not independent["independently_audited"]:
        raise ValueError(f"Strict common parent audit failed at {folder}")

    result = {
        "case": case, "seed": seed, "cpu": cpu, "day": plan["day"], "country": plan["country"],
        "parent_U": parent["U"], "charged_prefix_s": prefix, "local_jit_warmup_s": plan["local_jit_warmup_s"],
    }
    for arm in ARMS:
        row = read(folder / f"{arm}.json")
        artifact = old["neural_artifact"] if arm in MODEL_ARMS else None
        if row["arm"] != arm or row["case"] != case or row["seed"] != seed or row["logical_cpus"] != [cpu] or (
            row["day"] != plan["day"] or row["country"] != plan["country"] or row["policy"] != "hybrid"
            or row["common_handoff"] != parent or row["charged_prefix_s"] != prefix
            or row["charged_limit_s"] != cutoff or row["remaining_branch_allowance_s"] != cutoff - prefix
            or not 0 <= row["selected_s"] <= min(cutoff, row["charged_finish_s"])
            or row["neural_artifact"] != artifact
            or abs(row["gain_over_handoff_U"] - (row["U"] - parent["U"])) > EPS
            or abs(row["charged_finish_s"] - prefix - row["branch_wall_s"]) > EPS
        ):
            raise ValueError(f"Branch provenance, core, budget or checkpoint differs at {folder}/{arm}")
        refined = row["refinement"]
        history = refined["history"]
        time, value = prefix, parent["U"]
        for event in history:
            if not time <= event["global_elapsed_s"] <= cutoff or event["U"] <= value + EPS:
                raise ValueError(f"Invalid accepted incumbent trace at {folder}/{arm}")
            time, value = event["global_elapsed_s"], event["U"]
        selected = history[-1] if history else parent
        if row["routes"] != selected["routes"] or row["selected_s"] != selected["global_elapsed_s"] or (
            abs(row["U"] - selected["U"]) > EPS
        ):
            raise ValueError(f"Terminal routes differ from last valid incumbent at {folder}/{arm}")
        independent = task.evaluate(row["routes"], audit=True)
        if abs(independent["net_benefit_U"] - row["U"]) > EPS or not independent["independently_audited"]:
            raise ValueError(f"Strict terminal audit failed at {folder}/{arm}")
        fields = ("U", "gain_over_handoff_U", "branch_wall_s", "selected_s")
        measurements = {key: row[key] for key in fields} | refined["timing"] | refined["calls"] | gate_metrics(row, arm)
        result.update({f"{arm}_{key}": value for key, value in measurements.items()})
    for control, key in zip(CONTROLS, CONTRASTS):
        result[key] = result["guard_neural_U"] - result[f"{control}_U"]
    return result


def summarize(rows):
    days = []
    for day in sorted({row["day"] for row in rows}):
        same_day = [row for row in rows if row["day"] == day]
        if sorted(row["seed"] for row in same_day) != [72318, 72319, 72320]:
            raise ValueError(f"Expected the three registered seeds on {day}")
        days.append({"day": day, "country": same_day[0]["country"],
                     **{key: fmean(row[key] for row in same_day) for key in CONTRASTS}})
    countries = ("BE", "NL")
    groups = [[row for row in days if row["country"] == country] for country in countries]
    if [len(group) for group in groups] != [5, 5]:
        raise ValueError("Expected five days in each registered country")
    rng = np.random.default_rng(BOOTSTRAP_SEED)
    indices = [rng.integers(0, len(group), size=(DRAWS, len(group))) for group in groups]
    results = {}
    for key in CONTRASTS:
        values = [np.array([row[key] for row in group]) for group in groups]
        resampled = np.mean([value[idx].mean(axis=1) for value, idx in zip(values, indices)], axis=0)
        averages = [float(value.mean()) for value in values]
        results[key] = {
            "equal_country_average_U": fmean(averages), "by_country_U": dict(zip(countries, averages)),
            "descriptive_ci95_U": np.quantile(resampled, (0.025, 0.975)).tolist(),
            "day_signs": signs([row[key] for row in days]), "block_signs": signs([row[key] for row in rows]),
        }
    return days, results


def main():
    parser = argparse.ArgumentParser(description=__doc__)
    kind = parser.add_mutually_exclusive_group(required=True)
    kind.add_argument("--run", type=Path)
    kind.add_argument("--smoke", type=Path)
    parser.add_argument("--output", type=Path, required=True)
    args = parser.parse_args()
    blocks = indexed()
    if args.smoke:
        plan = read(args.smoke / "plan.json")
        block = next(b for b in blocks if (b["case"], b["seed"]) == (plan["case"], plan["seed"]))
        if plan["smoke"] is None:
            raise ValueError("Expected a short functional smoke")
        write(args.output, audit_block(args.smoke, block))
        return
    plan = read(args.run / "plan.json")
    complete = read(args.run / "complete.json")
    if plan["blocks"] != blocks or plan["arms"] != list(ARMS) or plan["seconds"] != 60 or (
        plan["seed_for_order"] != ORDER_SEED or complete["branches"] != len(blocks) * len(ARMS)
        or complete["parents"] != len(blocks)
    ):
        raise ValueError("Expected the completed registered four-arm run")
    rows = []
    for block in blocks:
        name = block_name(block)
        if (args.run / f"{name}.exit").read_text(encoding="utf-8").strip() != "0":
            raise ValueError(f"Nonzero block exit at {name}")
        if read(args.run / name / "plan.json")["smoke"] is not None:
            raise ValueError(f"Unexpected functional budget at {name}")
        rows.append(audit_block(args.run / name, block))
    days, contrasts = summarize(rows)
    args.output.mkdir(parents=True, exist_ok=False)
    table(args.output / "paired_blocks.csv", rows)
    table(args.output / "paired_days.csv", days)
    cost_keys = ("U", "gain_over_handoff_U", "branch_wall_s", "candidate_generation_s", "guard_bound_s",
                 "features_s", "prediction_s", "ranking_s", "exact_and_audit_s", "reference_calls", "candidate_calls")
    gate_keys = ("bound_gate_states", "neural_gate_states", "random_gate_states", "certificate_count")
    write(args.output / "summary.json", {
        "scope": "paired exposed development delivery days",
        "independent_endpoint_audits": len(rows) * len(ARMS), "common_parent_audits": len(rows),
        "bootstrap_seed": BOOTSTRAP_SEED, "bootstrap_replicates": DRAWS, "contrasts": contrasts,
        "mean_by_branch": {arm: {key: fmean(row[f"{arm}_{key}"] for row in rows) for key in cost_keys} for arm in ARMS},
        "gate_totals": {arm: {key: sum(row[f"{arm}_{key}"] for row in rows) for key in gate_keys} for arm in GUARDS},
    })
    print(contrasts)


if __name__ == "__main__":
    main()
