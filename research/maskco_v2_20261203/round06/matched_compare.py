"""Audit matched ALNS/staged endpoints and summarize day-stratified contrasts."""

import argparse
import csv
from pathlib import Path
from statistics import fmean
import sys

from matched_batch import ARMS, CPU, DATA, FIRST, HERE, SECONDS, SEEDS, cases, read, write

sys.path.insert(0, str(HERE.parent / "round03"))
from neighborhood_opportunity import FreightDevTask, np


CONTRASTS = {"hybrid_minus_alns_U": "alns", "hybrid_minus_distance_random_U": "distance_random"}
EPS = 1e-7
REPLICATES = 10000
BOOTSTRAP_SEED = 72326


def require(condition, reason):
    if not condition:
        raise ValueError(reason)


def close(a, b):
    return abs(a - b) <= EPS


def absolute_clock_ok(row, upper):
    times = [evt["global_elapsed_s"] for evt in row["history"]]
    return all(0 <= t <= upper + 1e-9 for t in times) and times == sorted(times)


def audit_block(folder, expected, admission, task):
    plan = read(folder / "plan.json")
    expected_model = read(folder / "staged" / "plan.json")
    standalone = read(folder / "alns.json")
    staged = {arm: read(folder / "staged" / f"{arm}.json") for arm in ARMS[1:]}
    case, seed, cpu = (expected[key] for key in ("case", "seed", "cpu"))
    require(all(plan[key] == expected[key] for key in ("case", "seed", "cpu")),
            f"Case, seed or CPU differs in {folder.name}")
    require(read(folder / "complete.json")["endpoints"] == 3, f"Incomplete block {folder.name}")
    seconds, first = plan["seconds"], plan["first_seconds"]
    require(expected_model["seconds"] == seconds and expected_model["first_seconds"] == first,
            f"Staged clock differs in {folder.name}")
    require(expected_model["initial_routes"] == admission["initial_routes"],
            f"Staged initial routes differ in {folder.name}")
    require(task.identity() == admission["case_identity"] and task.ins["geometry_sha256"] == plan["geometry"],
            f"Input geometry differs in {folder.name}")
    require(
        standalone["method"] == "ALNS_JIT_V2" and standalone["cooling"] == 0.995
        and standalone["remove_count"] == 10 and not standalone["failure"]
        and standalone["selected_incumbent_in_budget"] and standalone["cpu_affinity"] == [cpu]
        and standalone["timing"]["budget_s"] == seconds and standalone["selected_s"] <= seconds
        and standalone["history"][-1]["routes"] == standalone["routes"]
        and close(standalone["history"][-1]["score"]["net_benefit_U"], standalone["U"]),
        f"Standalone ALNS identity, clock or selected route differs in {folder.name}",
    )
    require(all(0 <= e["elapsed_s"] <= seconds for e in standalone["history"]),
            f"Standalone ALNS accepted a late offer in {folder.name}")
    all_arms = {"alns": standalone, **staged}
    for arm, row in all_arms.items():
        require(row["case"] == case and row["seed"] == seed and row["day"] == plan["day"]
                and row["country"] == plan["country"] and row["initial_routes"] == admission["initial_routes"]
                and close(row["initial_U"], admission["initial_audit"]["net_benefit_U"]),
                f"Case, seed, day or common start differs in {folder.name}/{arm}")
        routes = tuple(map(tuple, row["routes"]))
        strict = task.evaluate(routes, audit=True)
        require(strict["independently_audited"] and close(strict["net_benefit_U"], row["U"]),
                f"Endpoint failed independent route audit in {folder.name}/{arm}")
    for policy, row in staged.items():
        phase_one, phase_two, handoff = row["phase_one"], row["phase_two"], row["handoff"]
        phase_one_events = phase_one["history"]
        phase_two_events = phase_two["history"]
        selected = phase_two_events[-1] if phase_two_events else handoff
        require(
            row["policy"] == policy and row["logical_cpus"] == [cpu] and row["seconds"] == seconds
            and row["first_phase_s"] == first and row["selected_s"] <= seconds
            and handoff["global_elapsed_s"] <= first and phase_one_events
            and handoff["routes"] == phase_one_events[-1]["routes"]
            and close(handoff["U"], phase_one_events[-1]["score"]["net_benefit_U"])
            and bool(row["neural_artifact"]) == (policy == "hybrid")
            and absolute_clock_ok(phase_one, first) and absolute_clock_ok(phase_two, seconds)
            and phase_two["started_global_s"] >= phase_one["global_elapsed_s"]
            and all(event["global_elapsed_s"] >= phase_two["started_global_s"] for event in phase_two_events)
            and selected["routes"] == row["routes"] and close(selected["U"], row["U"])
            and close(row["phase_two_gain_U"], row["U"] - handoff["U"]),
            f"Staged identity, handoff or global clock differs in {folder.name}/{policy}",
        )
        verified = task.evaluate(tuple(map(tuple, handoff["routes"])), audit=True)
        require(close(verified["net_benefit_U"], handoff["U"]),
                f"Staged handoff failed route audit in {folder.name}/{policy}")
    return {
        "case": case, "country": plan["country"], "day": plan["day"], "seed": seed, "cpu": cpu,
        "common_initial_U": standalone["initial_U"], "alns_U": standalone["U"],
        "distance_random_U": staged["distance_random"]["U"], "hybrid_U": staged["hybrid"]["U"],
        **{name: staged["hybrid"]["U"] - all_arms[control]["U"] for name, control in CONTRASTS.items()},
        "distance_random_handoff_U": staged["distance_random"]["handoff"]["U"],
        "hybrid_handoff_U": staged["hybrid"]["handoff"]["U"],
        "handoff_difference_U": staged["hybrid"]["handoff"]["U"] - staged["distance_random"]["handoff"]["U"],
        "handoff_routes_identical": staged["hybrid"]["handoff"]["routes"] == staged["distance_random"]["handoff"]["routes"],
        "distance_random_phase_two_gain_U": staged["distance_random"]["phase_two_gain_U"],
        "hybrid_phase_two_gain_U": staged["hybrid"]["phase_two_gain_U"],
        **{f"{arm}_selected_s": row["selected_s"] for arm, row in all_arms.items()},
    }


def signs(rows, metric):
    wins = sum(row[metric] > EPS for row in rows)
    losses = sum(row[metric] < -EPS for row in rows)
    return {"wins": wins, "ties": len(rows) - wins - losses, "losses": losses}


def summarize(rows):
    days = {}
    for case in sorted({r["case"] for r in rows}):
        selection = [row for row in rows if row["case"] == case]
        require(sorted(row["seed"] for row in selection) == list(SEEDS), f"Missing seeds for {case}")
        first = selection[0]
        days[case] = {
            "case": case, "country": first["country"], "day": first["day"],
            **{metric: fmean(row[metric] for row in selection) for metric in CONTRASTS},
            "handoff_exact_count": sum(row["handoff_routes_identical"] for row in selection),
            "handoff_difference_U": fmean(row["handoff_difference_U"] for row in selection),
            "distance_random_phase_two_gain_U": fmean(row["distance_random_phase_two_gain_U"] for row in selection),
            "hybrid_phase_two_gain_U": fmean(row["hybrid_phase_two_gain_U"] for row in selection),
        }
    grouped = {country: [row for row in days.values() if row["country"] == country] for country in ("BE", "NL")}
    require(all(len(day_rows) == 5 for day_rows in grouped.values()), "Expected five paired days per country")
    rng = np.random.default_rng(BOOTSTRAP_SEED)
    indices = {country: rng.integers(0, len(country_rows), size=(REPLICATES, len(country_rows)))
               for country, country_rows in grouped.items()}
    stats = {}
    for metric in CONTRASTS:
        country_means = {country: fmean(r[metric] for r in country_rows) for country, country_rows in grouped.items()}
        sampled = []
        for country, country_rows in grouped.items():
            array = np.array([r[metric] for r in country_rows])
            sampled.append(array[indices[country]].mean(axis=1))
        distribution = np.mean(sampled, axis=0)
        stats[metric] = {"equal_country_average_U": fmean(country_means.values()), "country_average_U": country_means,
                         "descriptive_ci95_U": np.quantile(distribution, (0.025, 0.975)).tolist(),
                         "day_signs": signs(list(days.values()), metric), "seed_block_signs": signs(rows, metric)}
    return days, stats


def write_rows(path, rows):
    with path.open("w", encoding="utf-8", newline="") as handle:
        writer = csv.DictWriter(handle, fieldnames=list(rows[0]))
        writer.writeheader()
        writer.writerows(rows)


def main():
    parser = argparse.ArgumentParser(description=__doc__)
    group = parser.add_mutually_exclusive_group(required=True)
    group.add_argument("--run", type=Path)
    group.add_argument("--smoke-block", type=Path)
    parser.add_argument("--output", type=Path, required=True)
    args = parser.parse_args()
    admission = read(DATA / "admission_dev01.json")["cases"]
    if args.smoke_block:
        expected = read(args.smoke_block / "plan.json")
        case = expected["case"]
        write(args.output, audit_block(args.smoke_block, expected, admission[case], FreightDevTask(case)))
        return
    plan = read(args.run / "plan.json")
    expected = {(case, seed) for case in cases() for seed in SEEDS}
    indexed = {(block["case"], block["seed"]): block for block in plan["blocks"]}
    require(read(args.run / "complete.json")["endpoints"] == 90
            and set(indexed) == expected and len(plan["blocks"]) == 30 and tuple(plan["seeds"]) == SEEDS
            and (plan["seconds"], plan["first_seconds"]) == (SECONDS, FIRST)
            and tuple(plan["arms"]) == ARMS and plan["confirmation_days_used"] == 0,
            "Expected the complete 90-endpoint registered run")
    block_rows = []
    for case in sorted(cases()):
        task = FreightDevTask(case)
        for seed in SEEDS:
            name = f"{case}_{seed}"
            folder = args.run / name
            require((args.run / f"{name}.exit").read_text(encoding="utf-8").strip() == "0",
                    f"Unsuccessful endpoint block {name}")
            expected_block = indexed[case, seed]
            require(expected_block["cpu"] in CPU, f"Unregistered worker CPU on {name}")
            block_rows.append(audit_block(folder, expected_block, admission[case], task))
        task.route.cache_clear()
    days, summary = summarize(block_rows)
    args.output.mkdir(parents=True, exist_ok=False)
    write_rows(args.output / "paired_seeds.csv", block_rows)
    write_rows(args.output / "paired_days.csv", list(days.values()))
    write(args.output / "summary.json", {
        "scope": "repeated development days only", "endpoints": 90, "days": len(days),
        "blocks": len(block_rows), "independent_final_audits": 90, "independent_handoff_audits": 60,
        "bootstrap_seed": BOOTSTRAP_SEED, "bootstrap_replicates": REPLICATES,
        "handoff_routes_exact_match_blocks": sum(row["handoff_routes_identical"] for row in block_rows),
        "contrasts": summary,
    })


if __name__ == "__main__":
    main()
