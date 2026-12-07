"""Independently audit the four-arm model-ready scheduler comparison."""

import argparse
from collections import Counter
from pathlib import Path
from statistics import fmean

from adaptive_staged import ARMS, EPS, NORMAL, PROJ, SEED, decision, read, registration, staged, write


BOOTSTRAP_SEED = 72329
BOOTSTRAP_DRAWS = 10000
CONTRASTS = {
    "adaptive_hybrid_minus_fixed45_hybrid": ("adaptive_hybrid", "fixed45_hybrid"),
    "adaptive_hybrid_minus_adaptive_distance_random": ("adaptive_hybrid", "adaptive_distance_random"),
    "adaptive_hybrid_minus_alns60": ("adaptive_hybrid", "alns60"),
    "adaptive_distance_random_minus_alns60": ("adaptive_distance_random", "alns60"),
}


def audit_history(task, events, limit, previous_u=None, previous_s=0.0):
    for event in events:
        given = event.get("U", event.get("score", {}).get("net_benefit_U"))
        score = task.evaluate(event["routes"], audit=True)["net_benefit_U"]
        elapsed = event["global_elapsed_s"]
        if abs(score - given) > EPS or not previous_s <= elapsed <= limit or (
            previous_u is not None and score <= previous_u + EPS
        ):
            raise ValueError("Timestamp or monotone independently audited incumbent differs")
        previous_u, previous_s = score, elapsed
    return previous_u, previous_s


def audit_arm(task, case, cpu, day, initial, initial_u, arm, policy, row, model_path):
    cap = NORMAL.total if policy is None else NORMAL.max_alns
    if (row["case"] != case or row["seed"] != SEED or row["arm"] != arm
            or row["identity"] != task.identity() or tuple(map(tuple, row["initial_routes"])) != initial
            or abs(row["initial_U"] - initial_u) > EPS or row["affinity"] != [cpu]
            or row["timing_limits"] != vars(NORMAL) or row["setup_outside_clock_s"] < 0
            or row["model_artifact"] != (model_path if policy == "hybrid" else None)):
        raise ValueError("Arm configuration, input, hardware or model differs")
    phase = row["phase_one"]
    if phase["task"] != task.identity() or phase["cpu_affinity"] != [cpu] or (
        tuple(map(tuple, phase["history"][0]["routes"])) != initial
        or not phase["selected_incumbent_in_budget"] or phase["failure"]
    ):
        raise ValueError("ALNS stage identity or common initial changed")
    handoff_u, handoff_s = audit_history(task, phase["history"], cap)
    handoff = row["handoff"]
    if abs(handoff_u - handoff["U"]) > EPS or handoff_s != handoff["global_elapsed_s"] or (
        handoff["routes"] != phase["history"][-1]["routes"]
    ):
        raise ValueError("ALNS handoff differs from its independently audited chronology")
    switch = phase["switch"]
    if abs(switch["last_accepted_global_s"] - handoff_s) > EPS or abs(
        switch["stale_s"] - (switch["decided_global_s"] - handoff_s)
    ) > EPS or switch["hard_cap_s"] != cap or switch["decided_global_s"] > phase["global_finish_s"]:
        raise ValueError("Recorded switching clock, cap or last audited improvement differ")
    patience = NORMAL.patience if arm.startswith("adaptive") else None
    expected = decision(switch["decided_global_s"], handoff_s, NORMAL.min_alns, patience, cap)
    if expected != switch["reason"]:
        raise ValueError("ALNS stage ended without satisfying its registered switch rule")

    selected = handoff
    if policy is not None:
        phase_two = row["refinement"]
        if phase_two["started_global_s"] < phase["global_finish_s"]:
            raise ValueError("Refinement chronology predates the ALNS handoff")
        events = phase_two["history"]
        audit_history(task, events, NORMAL.total, handoff_u, phase_two["started_global_s"])
        if events:
            selected = events[-1]
    elif row["refinement"] is not None:
        raise ValueError("Full-time standalone ALNS must lack a refinement branch")
    task.route.cache_clear()
    score = task.evaluate(row["routes"], audit=True)
    if abs(score["net_benefit_U"] - row["U"]) > EPS or (row["routes"], row["selected_s"]) != (
        selected["routes"], selected["global_elapsed_s"]
    ) or row["selected_s"] > NORMAL.total:
        raise ValueError("Fresh strict audit disagrees with the selected in-budget route")
    return dict(U=score["net_benefit_U"], handoff_U=handoff_u, day=day,
                switch=switch, phase_one_end_s=phase["global_finish_s"], selected_s=row["selected_s"],
                refinement_gain_U=score["net_benefit_U"] - handoff_u, setup_s=row["setup_outside_clock_s"])


def groups_and_intervals(records):
    results = {}
    for label, (left, right) in CONTRASTS.items():
        rows = [dict(case=case["case"], country=case["country"],
                     delta_U=case["arms"][left]["U"] - case["arms"][right]["U"]) for case in records]
        countries = {country: [row["delta_U"] for row in rows if row["country"] == country] for country in ("BE", "NL")}
        rng = staged.np.random.default_rng(BOOTSTRAP_SEED)
        samples = [rng.choice(group, size=(BOOTSTRAP_DRAWS, len(group)), replace=True).mean(axis=1)
                   for group in countries.values()]
        results[label] = {
            "equal_country_delta_U": fmean(fmean(group) for group in countries.values()),
            "country_means_U": {key: fmean(group) for key, group in countries.items()},
            "descriptive_day_stratified_95_U": staged.np.percentile((samples[0] + samples[1]) * .5, [2.5, 97.5]).tolist(),
            "days_better": sum(row["delta_U"] > EPS for row in rows),
            "days_equal": sum(abs(row["delta_U"]) <= EPS for row in rows), "daily": rows,
        }
    return results


def audit(directory):
    overall = read(directory / "plan.json")
    if read(directory / "complete.json")["endpoints"] != 40 or overall["timing"] != vars(NORMAL):
        raise ValueError("The complete 40-endpoint model-ready comparison is required")
    data = read(PROJ / "data/admission_dev01.json")["cases"]
    entries = staged.development_entries()
    fold_root = PROJ / "round03/customer_rankers01"
    folds = {row["held_out_day"]: row for row in read(fold_root / "metrics.json")["folds"]}
    results = []
    for case, cpu in registration():
        case_dir = directory / case
        case_plan = read(case_dir / "plan.json")
        if (case_plan["case"] != case or case_plan["cpu"] != cpu or case_plan["seed"] != SEED
                or case_plan["time_s"] != vars(NORMAL) or set(case_plan["arms"]) != {arm for arm, _ in ARMS}
                or int((directory / f"{case}.exit").read_text(encoding="utf-8")) != 0
                or read(case_dir / "complete.json")["arms"] != 4):
            raise ValueError("Case plan or completed worker receipt differs")
        task = staged.FreightDevTask(case)
        day = entries[case]["source_delivery_day"]
        fold = folds[day]
        initial = tuple(tuple(route) for route in data[case]["initial_routes"])
        initial_u = task.evaluate(initial, audit=True)["net_benefit_U"]
        if abs(initial_u - data[case]["initial_audit"]["net_benefit_U"]) > EPS or (
            data[case]["case_identity"] != task.identity() or fold["held_out_geometry"] != task.ins["geometry_sha256"]
            or day in fold["training_freight_days"]
        ):
            raise ValueError("Raw-gap artifact or common initial is not day/geometry excluded and independently audited")
        model_path = (fold_root / day / fold["fits"]["raw_gap"]["artifact"]).relative_to(PROJ).as_posix()
        arms = {arm: audit_arm(task, case, cpu, day, initial, initial_u, arm, policy,
                              read(case_dir / f"{arm}.json"), model_path) for arm, policy in ARMS}
        results.append(dict(case=case, country=entries[case]["country"], cpu=cpu, arms=arms))
    return {
        "status": "PASS", "audited_endpoints": 40, "observed_days": len(results),
        "bootstrap_seed": BOOTSTRAP_SEED, "bootstrap_draws": BOOTSTRAP_DRAWS,
        "contrasts": groups_and_intervals(results), "records": results,
        "switch_reasons": {arm: Counter(row["arms"][arm]["switch"]["reason"] for row in results) for arm, _ in ARMS},
        "mean_phase_one_end_s": {arm: fmean(row["arms"][arm]["phase_one_end_s"] for row in results) for arm, _ in ARMS},
    }


def main():
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument("--input", type=Path, required=True)
    parser.add_argument("--output", type=Path, required=True)
    args = parser.parse_args()
    if args.output.exists():
        parser.error("choose a new audit report")
    output = audit(args.input)
    write(args.output, output)
    print(output["mean_phase_one_end_s"])


if __name__ == "__main__":
    main()
