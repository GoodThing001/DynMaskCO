"""Audit timed local-partition arms and aggregate matched development differences."""

import argparse
import csv
from pathlib import Path
from statistics import fmean

from bound_online import ARMS, ROUND08, block_name, donor, indexed, np, read, staged, write


EPS = 1e-7
BOOTSTRAP_SEED = 72338
DRAWS = 10000
CONTROLS = ("neural_hybrid", "distance_random")


def audit_block(folder, block, smoke=False):
    case, seed, cpu = [block[key] for key in ("case", "seed", "cpu")]
    plan = read(folder / "plan.json")
    task = staged.FreightDevTask(case)
    old = read(ROUND08 / block_name(block) / "plan.json")
    common = donor(task, block)
    if any(plan[k] != block[k] for k in block) or plan["common"] != old["shared"] or (
        common != plan["common"] or plan["identity"] != task.identity()
        or plan["day"] != old["day"] or plan["country"] != old["country"]
    ):
        raise ValueError(f"Parent or development identity changed for {folder}")
    if read(folder / "complete.json")["branches"] != 3:
        raise ValueError(f"Incomplete block for {folder}")
    handoff = common["handoff"]
    prefix = common["charged_prefix_s"]
    cutoff = prefix + plan["smoke"] if smoke else 60.0
    audit = task.evaluate(handoff["routes"], audit=True)
    if abs(audit["net_benefit_U"] - handoff["U"]) > EPS or not audit["independently_audited"]:
        raise ValueError(f"Fresh parent audit failed for {folder}")
    result = {}
    for arm in ARMS:
        row = read(folder / f"{arm}.json")
        artifact = old["neural_artifact"] if arm == "neural_hybrid" else None
        expected_policy = "distance_random" if arm == "distance_random" else "hybrid"
        if (
            row["arm"] != arm or row["case"] != case or row["seed"] != seed
            or row["logical_cpus"] != [cpu] or row["day"] != plan["day"] or row["country"] != plan["country"]
            or row["policy"] != expected_policy or row["common_handoff"] != handoff
            or row["charged_prefix_s"] != prefix or abs(row["charged_limit_s"] - cutoff) > 1e-9
            or row["selected_s"] > cutoff or row["neural_artifact"] != artifact
            or abs(row["gain_over_handoff_U"] - (row["U"] - handoff["U"])) > EPS
        ):
            raise ValueError(f"Branch, core, cutoff or checkpoint mismatch for {folder}/{arm}")
        refinement = row["refinement"]
        history = refinement["history"]
        last_t, last_value = prefix, handoff["U"]
        for event in history:
            if not last_t <= event["global_elapsed_s"] <= cutoff or event["U"] <= last_value + EPS:
                raise ValueError(f"Late or nonmonotone trace for {folder}/{arm}")
            last_t, last_value = event["global_elapsed_s"], event["U"]
        selected = history[-1] if history else handoff
        if row["routes"] != selected["routes"] or row["selected_s"] != selected["global_elapsed_s"] or (
            abs(row["U"] - selected["U"]) > EPS
        ):
            raise ValueError(f"Final routes differ from the eligible incumbent for {folder}/{arm}")
        independently = task.evaluate(row["routes"], audit=True)
        if abs(independently["net_benefit_U"] - row["U"]) > EPS or not independently["independently_audited"]:
            raise ValueError(f"Fresh final audit mismatch for {folder}/{arm}")
        result[arm] = row
    merged = {"case": case, "seed": seed, "cpu": cpu, "day": plan["day"], "country": plan["country"],
              "parent_U": handoff["U"], "charged_prefix_s": prefix, "local_jit_warmup_s": plan["local_jit_warmup_s"]}
    for arm, row in result.items():
        for k in ("U", "gain_over_handoff_U", "branch_wall_s", "selected_s"):
            merged[f"{arm}_{k}"] = row[k]
        for k, value in row["refinement"]["timing"].items():
            merged[f"{arm}_{k}"] = value
        for k, value in row["refinement"]["calls"].items():
            merged[f"{arm}_{k}"] = value
    for baseline in CONTROLS:
        merged[f"bound_minus_{baseline}_U"] = result["bound_hybrid"]["U"] - result[baseline]["U"]
    return merged


def signs(values):
    wins, losses = sum(v > EPS for v in values), sum(v < -EPS for v in values)
    return {"wins": wins, "ties": len(values) - wins - losses, "losses": losses}


def summarize(rows):
    contrasts = [f"bound_minus_{control}_U" for control in CONTROLS]
    days = []
    for day in sorted({r["day"] for r in rows}):
        group = [r for r in rows if r["day"] == day]
        if sorted(row["seed"] for row in group) != [72318, 72319, 72320]:
            raise ValueError(f"Expected three matched seeds for {day}")
        days.append({"day": day, "country": group[0]["country"],
                     **{key: fmean(r[key] for r in group) for key in contrasts}})
    groups = [[row for row in days if row["country"] == c] for c in ("BE", "NL")]
    if any(len(group) != 5 for group in groups):
        raise ValueError("Expected five registered days per country")
    rng = np.random.default_rng(BOOTSTRAP_SEED)
    draws = [rng.integers(0, 5, size=(DRAWS, 5)) for _ in groups]
    summary = {}
    for key in contrasts:
        values = [np.array([r[key] for r in group]) for group in groups]
        empirical = np.mean([v[idx].mean(axis=1) for v, idx in zip(values, draws)], axis=0)
        means = [float(v.mean()) for v in values]
        summary[key] = {
            "equal_country_average_U": fmean(means), "by_country_U": dict(zip(("BE", "NL"), means)),
            "descriptive_ci95_U": np.quantile(empirical, (.025, .975)).tolist(),
            "day_signs": signs([row[key] for row in days]), "block_signs": signs([row[key] for row in rows]),
        }
    return days, summary


def table(path, rows):
    with path.open("w", newline="", encoding="utf-8") as handle:
        writer = csv.DictWriter(handle, fieldnames=list(rows[0]))
        writer.writeheader()
        writer.writerows(rows)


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
        write(args.output, audit_block(args.smoke, block, smoke=True))
        return
    plan = read(args.run / "plan.json")
    if plan["blocks"] != blocks or plan["arms"] != list(ARMS) or read(args.run / "complete.json")["branches"] != 90:
        raise ValueError("Expected a completed 90-branch registered run")
    rows = []
    for block in blocks:
        name = block_name(block)
        if (args.run / f"{name}.exit").read_text(encoding="utf-8").strip() != "0":
            raise ValueError(f"Nonzero status for {name}")
        rows.append(audit_block(args.run / name, block))
    days, contrasts = summarize(rows)
    args.output.mkdir(parents=True, exist_ok=False)
    table(args.output / "paired_blocks.csv", rows)
    table(args.output / "paired_days.csv", days)
    write(args.output / "summary.json", {
        "scope": "paired comparisons on already used development days",
        "independent_endpoint_audits": len(rows) * 3, "common_parent_audits": len(rows),
        "bootstrap_seed": BOOTSTRAP_SEED, "bootstrap_replicates": DRAWS, "contrasts": contrasts,
        "average_by_branch": {arm: {
            k: fmean(r[f"{arm}_{k}"] for r in rows)
            for k in ("features_s", "prediction_s", "ranking_s", "exact_and_audit_s", "candidate_calls")
        } for arm in ARMS},
    })
    print(contrasts)


if __name__ == "__main__":
    main()
