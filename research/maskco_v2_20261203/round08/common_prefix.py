"""Replay one audited ALNS prefix per block under both refinement policies."""

import argparse
from concurrent.futures import ThreadPoolExecutor
import json
import os
from pathlib import Path
from statistics import fmean
import subprocess
import sys
from time import perf_counter

HERE = Path(__file__).resolve().parent
PROJ = HERE.parent
SOURCE = PROJ / "round06/matched_online01"
sys.path.insert(0, str(PROJ / "round04"))
import staged

POLICIES = ("distance_random", "hybrid")
EPS = 1e-7


def read(path):
    return json.loads(path.read_text(encoding="utf-8"))


def write(path, contents):
    path.write_text(json.dumps(contents, indent=2, allow_nan=False) + "\n", encoding="utf-8")


def block_name(block):
    return f"{block['case']}_{block['seed']}"


def registered_blocks():
    plan = read(SOURCE / "plan.json")
    if read(SOURCE / "complete.json")["endpoints"] != 90 or plan["confirmation_days_used"] or (
        len(plan["blocks"]) != 30 or plan["seconds"] != 60 or plan["first_seconds"] != 45
    ):
        raise ValueError("Expected exactly the complete matched development comparison")
    return plan["blocks"]


def donor(task, block):
    case, seed, cpu = (block[field] for field in ("case", "seed", "cpu"))
    folder = SOURCE / block_name(block)
    path = folder / "staged/distance_random.json"
    source = read(path)
    prefix, handoff = source["phase_one"], source["handoff"]
    admitted = read(PROJ / "data/admission_dev01.json")["cases"][case]
    if source["case"] != case or source["seed"] != seed or source["policy"] != "distance_random" or (
        source["logical_cpus"] != [cpu] or prefix["cpu_affinity"] != [cpu]
        or task.identity() != admitted["case_identity"] or prefix["task"] != task.identity()
        or source["initial_routes"] != admitted["initial_routes"]
        or abs(source["initial_U"] - admitted["initial_audit"]["net_benefit_U"]) > EPS
        or source["seconds"] != 60 or source["first_phase_s"] != 45
        or not prefix["selected_incumbent_in_budget"] or prefix["failure"]
        or not 0 <= handoff["global_elapsed_s"] <= 45
        or not handoff["global_elapsed_s"] <= prefix["global_elapsed_s"] < 60
    ):
        raise ValueError("Frozen ALNS donor, timing, task or common start differs")
    last = prefix["history"][-1]
    if last["routes"] != handoff["routes"] or abs(last["score"]["net_benefit_U"] - handoff["U"]) > EPS or (
        abs(handoff["global_elapsed_s"] - last["global_elapsed_s"]) > EPS
    ):
        raise ValueError("Donor handoff differs from its last independently audited, in-budget event")
    return {
        "source": path.relative_to(PROJ).as_posix(), "frozen_policy": source["policy"], "logical_cpus": [cpu],
        "original_initial_routes": source["initial_routes"], "original_initial_U": source["initial_U"],
        "handoff": handoff, "charged_prefix_s": prefix["global_elapsed_s"],
        "replayed_frozen_prefix_computational_charge": True,
        "standalone_alns": (folder / "alns.json").relative_to(PROJ).as_posix(),
    }


def frozen_model(day, geometry):
    root = PROJ / "round03/customer_rankers01"
    fold = next(row for row in read(root / "metrics.json")["folds"] if row["held_out_day"] == day)
    if fold["held_out_geometry"] != geometry or day in fold["training_freight_days"]:
        raise ValueError("Expected the unchanged day- and geometry-excluded raw-gap ranker")
    path = root / day / fold["fits"]["raw_gap"]["artifact"]
    return staged.PreferenceModel.load(path), path.relative_to(PROJ).as_posix()


def evaluate_branch(task, shared, policy, model, branch_seconds):
    handoff = shared["handoff"]
    prefix = shared["charged_prefix_s"]
    routes, utility = tuple(tuple(route) for route in handoff["routes"]), handoff["U"]
    max_total = prefix + branch_seconds if branch_seconds is not None else 60.0
    task.route.cache_clear()
    task._incremental_edge_features = task._vector_feature_inputs = None
    started = perf_counter() - prefix
    result = staged.refine(task, routes, utility, model if policy == "hybrid" else None,
                           policy, started, started + max_total)
    finished = perf_counter() - started
    last_u = utility
    last_time = max(prefix, handoff["global_elapsed_s"])
    fresh = staged.FreightDevTask(task.ins["name"])
    for item in result["history"]:
        event_score = fresh.evaluate(item["routes"], audit=True)["net_benefit_U"]
        if abs(event_score - item["U"]) > EPS or item["U"] <= last_u + EPS or (
            not last_time <= item["global_elapsed_s"] <= max_total
        ):
            raise ValueError("Branch history is not independently audited, monotone and in budget")
        last_u, last_time = item["U"], item["global_elapsed_s"]
    selected = result["history"][-1] if result["history"] else handoff
    final = fresh.evaluate(selected["routes"], audit=True)
    if abs(final["net_benefit_U"] - selected["U"]) > EPS or selected["global_elapsed_s"] > max_total:
        raise ValueError("Selected terminal route differs under the new independent audit")
    return {
        "policy": policy, "logical_cpus": staged.psutil.Process().cpu_affinity(),
        "common_handoff": handoff, "charged_prefix_s": prefix, "charged_limit_s": max_total,
        "remaining_branch_allowance_s": max_total - prefix,
        "branch_wall_s": finished - prefix, "charged_finish_s": finished,
        "selected_s": selected["global_elapsed_s"], "routes": selected["routes"],
        "U": selected["U"], "gain_over_handoff_U": selected["U"] - utility,
        "final": final, "refinement": result,
    }


def run_block(block, output, branch_seconds=None):
    case, seed, cpu = (block[field] for field in ("case", "seed", "cpu"))
    staged.psutil.Process().cpu_affinity([cpu])
    task = staged.FreightDevTask(case)
    shared = donor(task, block)
    entries = staged.development_entries()
    entry = entries[case]
    day = entry["source_delivery_day"]
    model, artifact = frozen_model(day, task.ins["geometry_sha256"])
    policies = list(POLICIES)
    staged.np.random.default_rng(seed + sorted(entries).index(case)).shuffle(policies)
    staged.SEED = seed
    output.mkdir(parents=True, exist_ok=False)
    metadata = dict(block, day=day, country=entry["country"], identity=task.identity(),
                    order=policies, neural_artifact=artifact, shared=shared, smoke=branch_seconds is not None)
    write(output / "plan.json", metadata)
    for policy in policies:
        result = evaluate_branch(task, shared, policy, model, branch_seconds)
        write(output / f"{policy}.json", dict(result, case=case, seed=seed, country=entry["country"]))
        print(case, seed, policy, result["U"], "gain from same handoff", result["gain_over_handoff_U"], flush=True)
    write(output / "complete.json", {"status": "COMPLETE", "branches": 2, "common_handoff": shared["handoff"]})


def worker(blocks, output):
    for block in blocks:
        key = block_name(block)
        cmd = [sys.executable, "-B", "-X", "utf8", str(Path(__file__).resolve()), "--case", block["case"],
               "--seed", str(block["seed"]), "--output", str(output / key)]
        with (output / f"{key}.log").open("w", encoding="utf-8") as logfile:
            code = subprocess.run(cmd, stdout=logfile, stderr=subprocess.STDOUT).returncode
        (output / f"{key}.exit").write_text(f"{code}\n", encoding="utf-8")
        if code:
            raise RuntimeError(f"Frozen prefix block {key} failed; see its log")
        print("Completed", key, "on CPU", block["cpu"], flush=True)


def summarize(blocks, output):
    observations = []
    for block in blocks:
        prefix = output / block_name(block)
        left, right = [read(prefix / f"{policy}.json") for policy in POLICIES]
        plan = read(prefix / "plan.json")
        if (left["common_handoff"] != right["common_handoff"] or left["common_handoff"] != plan["shared"]["handoff"]
                or left["charged_prefix_s"] != right["charged_prefix_s"] or plan["smoke"]):
            raise ValueError("Expected bit-for-bit common registered handoffs and equal computational charge")
        alns = read(PROJ / plan["shared"]["standalone_alns"])
        if alns["case"] != block["case"] or alns["seed"] != block["seed"] or abs(
            alns["initial_U"] - plan["shared"]["original_initial_U"]
        ) > EPS:
            raise ValueError("Standalone ALNS identity differs for descriptive comparison")
        observations.append(dict(block, country=plan["country"], delta_U=right["U"] - left["U"],
                                 parent_U=left["common_handoff"]["U"], random_U=left["U"], neural_U=right["U"],
                                 standalone_alns_U=alns["U"]))
    cases = {}
    for case in sorted({item["case"] for item in blocks}):
        rows = [item for item in observations if item["case"] == case]
        if len(rows) != 3:
            raise ValueError("Every day must contain the three registered paired seeds")
        cases[case] = {
            "country": rows[0]["country"], "neural_minus_random_U": fmean(item["delta_U"] for item in rows),
            "neural_minus_standalone_alns_U_descriptive": fmean(item["neural_U"] - item["standalone_alns_U"] for item in rows),
            "random_minus_standalone_alns_U_descriptive": fmean(item["random_U"] - item["standalone_alns_U"] for item in rows),
            "seed_wins": sum(item["delta_U"] > EPS for item in rows),
        }
    countries = {name: [day for day in cases.values() if day["country"] == name] for name in ("BE", "NL")}

    def equal_country(field):
        return fmean(fmean(day[field] for day in group) for group in countries.values())

    rng = staged.np.random.default_rng(72327)
    draws = []
    for days in countries.values():
        values = staged.np.asarray([day["neural_minus_random_U"] for day in days])
        draws.append(rng.choice(values, size=(10000, len(values)), replace=True).mean(axis=1))
    confidence = staged.np.percentile((draws[0] + draws[1]) * .5, [2.5, 97.5]).tolist()
    grand = equal_country("neural_minus_random_U")
    return {"status": "COMPLETE", "branches": 2 * len(observations), "exact_common_handoffs": len(observations),
            "neural_minus_random_U_equal_country": grand, "descriptive_day_bootstrap_95_U": confidence,
            "day_bootstrap_seed": 72327, "day_bootstrap_draws": 10000,
            "block_wins": sum(item["delta_U"] > EPS for item in observations),
            "block_ties": sum(abs(item["delta_U"]) <= EPS for item in observations),
            "day_wins": sum(day["neural_minus_random_U"] > EPS for day in cases.values()),
            "day_ties": sum(abs(day["neural_minus_random_U"]) <= EPS for day in cases.values()),
            "by_country_neural_minus_random_U": {key: fmean(day["neural_minus_random_U"] for day in days)
                                                  for key, days in countries.items()},
            "neural_minus_standalone_alns_U_descriptive": equal_country("neural_minus_standalone_alns_U_descriptive"),
            "random_minus_standalone_alns_U_descriptive": equal_country("random_minus_standalone_alns_U_descriptive"),
            "cases": cases, "observations": observations}


def batch(blocks, output):
    output.mkdir(parents=True, exist_ok=False)
    write(output / "plan.json", {"pid": os.getpid(), "blocks": blocks, "policies": POLICIES,
                                 "source": SOURCE.relative_to(PROJ).as_posix(),
                                 "full_accounted_budget_s": 60, "frozen_prefix_arm": "distance_random",
                                 "clock": "replayed frozen prefix computational charge plus measured refinement"})
    groups = {cpu: [block for block in blocks if block["cpu"] == cpu] for cpu in (1, 3)}
    begin = perf_counter()
    with ThreadPoolExecutor(max_workers=2) as pool:
        for future in [pool.submit(worker, group, output) for group in groups.values()]:
            future.result()
    result = summarize(blocks, output)
    result["elapsed_s"] = perf_counter() - begin
    write(output / "summary.json", result)
    write(output / "complete.json", {"status": "COMPLETE", "branches": result["branches"],
                                     "common_handoffs": result["exact_common_handoffs"]})


def main():
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument("--output", type=Path, required=True)
    parser.add_argument("--case")
    parser.add_argument("--seed", type=int, default=72318)
    parser.add_argument("--branch-seconds", type=float)
    args = parser.parse_args()
    blocks = registered_blocks()
    if args.case is None:
        if args.branch_seconds is not None:
            parser.error("Shortened refinement is only supported for a single smoke block")
        batch(blocks, args.output)
    else:
        if args.branch_seconds is not None and not 0 < args.branch_seconds <= 2:
            parser.error("Smoke refinement must use a positive allowance of at most two seconds")
        block = next(block for block in blocks if block["case"] == args.case and block["seed"] == args.seed)
        run_block(block, args.output, args.branch_seconds)


if __name__ == "__main__":
    main()
