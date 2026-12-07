"""Independently verify all phase-policy endpoint schedules and form paired contrasts."""

import argparse
import csv
from pathlib import Path
from statistics import fmean

from stage_online import ARMS, HERE, MODEL, ROUND08, block_name, donor, indexed, read, staged, write


EPS = 1e-7
SEED = 72334
REPLICATES = 10000


def audit_block(folder, block, smoke=False):
    plan = read(folder / "plan.json")
    case, seed, cpu = [block[field] for field in ("case", "seed", "cpu")]
    task = staged.FreightDevTask(case)
    reference = read(ROUND08 / block_name(block) / "plan.json")
    expected = donor(task, block)
    if not all(plan[key] == block[key] for key in block) or plan["common"] != reference["shared"] or (
        plan["common"] != expected or plan["identity"] != task.identity()
    ):
        raise ValueError("Frozen parent or schedule differs")
    parent = expected["handoff"]
    prefix = expected["charged_prefix_s"]
    strict = task.evaluate(parent["routes"], audit=True)["net_benefit_U"]
    if abs(strict - parent["U"]) > EPS or read(folder / "complete.json")["branches"] != 3:
        raise ValueError("Independent parent audit or block completion failed")
    limit = prefix + plan["smoke_seconds"] if smoke else 60.0
    by_arm = {}
    for arm in ARMS:
        row = read(folder / f"{arm}.json")
        if (
            row["case"] != case or row["seed"] != seed or row["logical_cpus"] != [cpu]
            or row["day"] != plan["day"] or row["country"] != plan["country"]
            or row["arm"] != arm or row["common_handoff"] != parent
            or row["charged_prefix_s"] != prefix or abs(row["charged_limit_s"] - limit) > 1e-9
            or row["selected_s"] > limit or row["policy"] != ("distance_random" if arm == "distance_random" else "hybrid")
            or abs(row["gain_over_handoff_U"] - (row["U"] - parent["U"])) > EPS
        ):
            raise ValueError(f"Timed branch identity or whole-clock mismatch for {case}/{seed}/{arm}")
        if arm == "old_raw_gap":
            artifact = reference["neural_artifact"]
        elif arm == "stage_blend":
            match = read(MODEL / plan["day"] / "fit.json")
            if match["held_out_geometry"] != plan["identity"]["geometry_sha256"] or match["held_out_day"] != plan["day"]:
                raise ValueError("Incorrect leave-day phase model")
            artifact = (MODEL / match["artifact"]).relative_to(HERE.parent).as_posix()
        else:
            artifact = None
        if row["neural_artifact"] != artifact:
            raise ValueError(f"Model artifact differs for {case}/{seed}/{arm}")
        history = row["refinement"]["history"]
        last_value, last_timestamp = parent["U"], prefix
        for evt in history:
            if not last_timestamp <= evt["global_elapsed_s"] <= limit or evt["U"] <= last_value + EPS:
                raise ValueError(f"Invalid incumbent sequence for {case}/{seed}/{arm}")
            last_value, last_timestamp = evt["U"], evt["global_elapsed_s"]
        chosen = history[-1] if history else parent
        if chosen["routes"] != row["routes"] or chosen["global_elapsed_s"] != row["selected_s"] or (
            abs(chosen["U"] - row["U"]) > EPS
        ):
            raise ValueError(f"Returned routes disagree with the last timely offer for {case}/{seed}/{arm}")
        strict = task.evaluate(row["routes"], audit=True)
        if not strict["independently_audited"] or abs(strict["net_benefit_U"] - row["U"]) > EPS:
            raise ValueError(f"Independent final audit differs for {case}/{seed}/{arm}")
        by_arm[arm] = row
    return {
        "case": case, "seed": seed, "cpu": cpu, "day": plan["day"], "country": plan["country"],
        "parent_U": parent["U"], "charged_prefix_s": prefix,
        **{f"{arm}_U": row["U"] for arm, row in by_arm.items()},
        **{f"{arm}_gain_U": row["gain_over_handoff_U"] for arm, row in by_arm.items()},
        **{f"{arm}_selected_s": row["selected_s"] for arm, row in by_arm.items()},
        **{f"{arm}_candidate_calls": row["refinement"]["calls"]["candidate_calls"] for arm, row in by_arm.items()},
        **{f"{arm}_feature_prediction_s": row["refinement"]["timing"]["features_s"] +
                                        row["refinement"]["timing"]["prediction_s"] for arm, row in by_arm.items()},
        "new_minus_old_U": by_arm["stage_blend"]["U"] - by_arm["old_raw_gap"]["U"],
        "new_minus_random_U": by_arm["stage_blend"]["U"] - by_arm["distance_random"]["U"],
    }


def signs(values):
    wins, losses = sum(x > EPS for x in values), sum(x < -EPS for x in values)
    return {"wins": wins, "ties": len(values) - wins - losses, "losses": losses}


def summarize(rows):
    contrasts = ("new_minus_old_U", "new_minus_random_U")
    days = []
    for day in sorted({row["day"] for row in rows}):
        group = [r for r in rows if r["day"] == day]
        if sorted(row["seed"] for row in group) != [72318, 72319, 72320]:
            raise ValueError("Expected three matched seeds per development day")
        days.append({"day": day, "country": group[0]["country"],
                     **{field: fmean(r[field] for r in group) for field in contrasts}})
    groups = {c: [r for r in days if r["country"] == c] for c in ("BE", "NL")}
    if any(len(g) != 5 for g in groups.values()):
        raise ValueError("Expected five registered days within each country")
    rng = staged.np.random.default_rng(SEED)
    ids = [rng.integers(0, 5, (REPLICATES, 5)) for _ in groups]
    summary = {}
    for field in contrasts:
        values = {c: staged.np.asarray([d[field] for d in group]) for c, group in groups.items()}
        means = {c: float(v.mean()) for c, v in values.items()}
        empirical = staged.np.mean([v[index].mean(axis=1) for v, index in zip(values.values(), ids)], axis=0)
        summary[field] = {
            "equal_country_average_U": fmean(means.values()), "by_country_U": means,
            "descriptive_ci95_U": staged.np.quantile(empirical, (.025, .975)).tolist(),
            "day_signs": signs([d[field] for d in days]), "block_signs": signs([r[field] for r in rows]),
        }
    return days, summary


def table(path, rows):
    with path.open("w", encoding="utf-8", newline="") as handle:
        writer = csv.DictWriter(handle, fieldnames=list(rows[0]))
        writer.writeheader()
        writer.writerows(rows)


def main():
    parser = argparse.ArgumentParser(description=__doc__)
    types = parser.add_mutually_exclusive_group(required=True)
    types.add_argument("--run", type=Path)
    types.add_argument("--smoke-block", type=Path)
    parser.add_argument("--output", type=Path, required=True)
    args = parser.parse_args()
    if args.smoke_block:
        plan = read(args.smoke_block / "plan.json")
        block = next(b for b in indexed() if (b["case"], b["seed"]) == (plan["case"], plan["seed"]))
        write(args.output, audit_block(args.smoke_block, block, smoke=True))
        return
    plan = read(args.run / "plan.json")
    blocks = indexed()
    if plan["blocks"] != blocks or plan["arms"] != list(ARMS) or read(args.run / "complete.json")["branches"] != 90:
        raise ValueError("Expected the complete original paired branch registry")
    rows = []
    for block in blocks:
        name = block_name(block)
        if (args.run / f"{name}.exit").read_text(encoding="utf-8").strip() != "0":
            raise ValueError(f"Nonzero exit for {name}")
        rows.append(audit_block(args.run / name, block))
    days, contrasts = summarize(rows)
    args.output.mkdir(parents=True, exist_ok=False)
    table(args.output / "paired_blocks.csv", rows)
    table(args.output / "paired_days.csv", days)
    write(args.output / "summary.json", {
        "scope": "already exposed development days",
        "independent_endpoint_audits": len(rows) * 3, "common_parent_audits": len(rows),
        "bootstrap_seed": SEED, "bootstrap_samples": REPLICATES, "contrasts": contrasts,
    })
    print(contrasts)


if __name__ == "__main__":
    main()
