"""Collect strict relocation labels at frozen ALNS handoffs and actual search states."""

import argparse
from concurrent.futures import ThreadPoolExecutor
import json
from pathlib import Path
import subprocess
import sys
from time import perf_counter

HERE = Path(__file__).resolve().parent
ROOT = HERE.parent
sys.path.insert(0, str(ROOT / "round03"))
from state_search import DATA, FreightDevTask, PreferenceModel, TOLERANCE, development_entries, exact, neighborhood, np
from state_search import psutil, read_json, relocated
from incremental_action_features import prepare


ROUND08 = ROOT / "round08/common_prefix01"
MODEL = ROOT / "round03/customer_rankers01"
SEED, COLLECTION_SEED = 72319, 72331
PILOT = "vrppdl_be_fr_2_f_p100"
COUNTS = (96, 80, 80)
SOURCES = ("distance", "old_neural", "random")


def write(path, value):
    path.write_text(json.dumps(value, indent=2, allow_nan=False) + "\n", encoding="utf-8")


def parent_states(case):
    location = ROUND08 / f"{case}_{SEED}"
    plan = read_json(location / "plan.json")
    path = location / "hybrid.json"
    donor = read_json(path)
    handoff = donor["common_handoff"]
    if donor["case"] != case or donor["seed"] != SEED or handoff != plan["shared"]["handoff"]:
        raise ValueError("Frozen shared donor identity differs")
    available = [r for r in donor["refinement"]["history"] if r["global_elapsed_s"] <= 52.5]
    middle = available[-1] if available else handoff
    final = {"routes": donor["routes"], "U": donor["U"], "global_elapsed_s": donor["selected_s"]}
    if final["global_elapsed_s"] > 60 or plan["identity"]["role"] != "development":
        raise ValueError("Expected a budget-qualified development state")
    seen, retained = {}, []
    for index, (label, record) in enumerate(zip(("handoff", "middle", "final"), (handoff, middle, final))):
        routes = tuple(map(tuple, record["routes"]))
        origin = {
            "phase": label, "selected_global_s": record["global_elapsed_s"],
            "charged_prefix_s": donor["charged_prefix_s"], "source": path.relative_to(ROOT).as_posix(),
        }
        if routes in seen:
            seen[routes]["origins"].append(origin)
        else:
            state = {"parent_routes": routes, "parent_U": record["U"], "origins": [origin], "state_index": index}
            seen[routes] = state
            retained.append(state)
    return plan, retained


def selected_actions(task, parent, model, day_index):
    base, moves = neighborhood(parent["parent_routes"])
    X = prepare(task, base).score_moves(moves)
    slots = np.arange(len(moves))
    nearest = np.argsort(X[:, 0], kind="stable")[:COUNTS[0]]
    remaining = slots[~np.isin(slots, nearest)]
    keys = model.predict(X[remaining])
    learned = remaining[np.argsort(-keys, kind="stable")[:COUNTS[1]]]
    rest = remaining[~np.isin(remaining, learned)]
    rng = np.random.default_rng([COLLECTION_SEED, day_index, parent["state_index"]])
    sampled = rng.permutation(rest)[:COUNTS[2]]
    selected = [(source, int(i)) for source, ids in zip(SOURCES, (nearest, learned, sampled)) for i in ids]
    positions = {customer: index for index, customer in enumerate(base)}
    orders = [relocated(base, positions, moves[i]) for _, i in selected]
    if base in orders or len(orders) != len(set(orders)) or len(orders) != min(sum(COUNTS), len(moves)):
        raise ValueError("Selected moves do not define distinct cross-route customer relocations")
    base_result = exact(task, base)
    if base_result["strict_U"] < parent["parent_U"] - TOLERANCE:
        raise ValueError("Unedited Split did not retain the already feasible parent")
    actions = []
    for (source, index), order in zip(selected, orders):
        assessed = exact(task, order)
        actions.append(dict(assessed, order=order, move=moves[index], exposure=source,
                            distance=float(X[index, 0]), economy=float(X[index, 1]),
                            features=X[index, 2:].tolist(), gain_U=assessed["strict_U"] - base_result["strict_U"]))
    return base, base_result, actions, len(moves)


def collect(case, output, cpu):
    psutil.Process().cpu_affinity([cpu])
    started = perf_counter()
    plan, parents = parent_states(case)
    task = FreightDevTask(case)
    identity = task.identity()
    admissions = read_json(DATA / "admission_dev01.json")["cases"][case]
    if identity != plan["identity"] or identity != admissions["case_identity"] or (
        task.source_node_ids != admissions["source_node_ids"]
    ):
        raise ValueError("Frozen parent projection or source IDs differ")
    for parent in parents:
        result = task.evaluate(parent["parent_routes"], audit=True)
        if abs(result["net_benefit_U"] - parent["parent_U"]) > TOLERANCE:
            raise ValueError("Frozen parent failed independent full-solution recomputation")
    model_path = MODEL / plan["day"] / "raw_gap.npz"
    fold = next(row for row in read_json(MODEL / "metrics.json")["folds"] if row["held_out_day"] == plan["day"])
    if fold["held_out_geometry"] != task.ins["geometry_sha256"] or plan["day"] in fold["training_freight_days"]:
        raise ValueError("Selecting model did not hold out this delivery day and geometry")
    model = PreferenceModel.load(model_path)
    rows = []
    day_index = sorted(development_entries()).index(case)
    for parent in parents:
        base, reference, actions, count = selected_actions(task, parent, model, day_index)
        row = {
            "case": case, "country": plan["country"], "source_delivery_day": plan["day"],
            "geometry": task.ins["geometry_sha256"], "state": f"common_prefix_{SEED}_{case}",
            "bundle": parent["state_index"], "case_identity": identity, "source_node_ids": task.source_node_ids,
            "candidate_universe": count, "base_order": base, "reference": reference, "actions": actions,
            "old_neural_model": model_path.relative_to(ROOT).as_posix(),
            "maximum_audit_error_U": max([reference["audit_error_U"], *(a["audit_error_U"] for a in actions)]),
            "exact_split_calls": len(actions) + 1, **parent,
        }
        rows.append(row)
    calls = sum(row["exact_split_calls"] for row in rows)
    output.mkdir()
    (output / "actions.jsonl").write_text("".join(json.dumps(row, allow_nan=False) + "\n" for row in rows),
                                          encoding="utf-8")
    memory = psutil.Process().memory_info()
    write(output / "summary.json", {"case": case, "parent_states": len(rows), "exact_split_calls": calls,
                                   "independent_audits": calls + len(parents), "cpu": cpu,
                                   "resident_peak_bytes": getattr(memory, "peak_wset", memory.rss),
                                   "elapsed_s": perf_counter() - started})
    print(case, len(rows), "states", calls, "strict Split calls", flush=True)


def summarize(rows):
    actions = [action for row in rows for action in row["actions"]]
    good = sum(action["gain_U"] > TOLERANCE for action in actions)
    return {"contexts": len(rows), "actions": len(actions), "improving_actions": good,
            "improving_proportion": good / len(actions),
            "contexts_with_improvement": sum(any(a["gain_U"] > TOLERANCE for a in r["actions"]) for r in rows),
            "mean_best_gain_U_with_zero_fallback":
                sum(max(0., *(a["gain_U"] for a in row["actions"])) for row in rows) / len(rows)}


def worker(cases, output, cpu):
    for case in cases:
        command = [sys.executable, "-B", "-X", "utf8", str(Path(__file__).resolve()),
                   "--case", case, "--cpu", str(cpu), "--output", str(output / case)]
        with (output / f"{case}.log").open("w", encoding="utf-8") as log:
            result = subprocess.run(command, stdout=log, stderr=subprocess.STDOUT)
        if result.returncode:
            raise RuntimeError(f"Label collection failed for {case}, see its log")
        print("Completed", case, flush=True)


def batch(output, pilot):
    from shutil import copytree
    days = sorted(development_entries())
    psutil.cpu_percent()
    active = [p.info["pid"] for p in psutil.process_iter(["pid", "name"])
              if (p.info["name"] or "").lower() in ("python.exe", "pythonw.exe", "python", "python3")
              and p.info["pid"] != psutil.Process().pid]
    resources = {"python_processes_before": active, "available_bytes": psutil.virtual_memory().available,
                 "logical_cpus": psutil.cpu_count(), "physical_cores": psutil.cpu_count(logical=False)}
    if read_json(pilot / "summary.json")["resident_peak_bytes"] * 2 > min(resources["available_bytes"], 1024**3):
        raise ValueError("Pilot memory does not fit the authorized two-worker resource envelope")
    output.mkdir(parents=True, exist_ok=False)
    write(output / "plan.json", {"cases": days, "archive_seed": SEED, "label_seed": COLLECTION_SEED,
                                 "pool_counts": dict(zip(SOURCES, COUNTS)), "resources_before": resources,
                                 "retained_pilot": pilot.resolve().as_posix()})
    copytree(pilot, output / PILOT)
    remaining = [case for case in days if case != PILOT]
    started = perf_counter()
    with ThreadPoolExecutor(max_workers=2) as executor:
        jobs = [executor.submit(worker, remaining[i::2], output, cpu) for i, cpu in enumerate((1, 3))]
        for job in jobs:
            job.result()
    combined, reports = [], {}
    for case in days:
        folder = output / case
        reports[case] = read_json(folder / "summary.json")
        combined.extend(map(json.loads, (folder / "actions.jsonl").read_text(encoding="utf-8").splitlines()))
    calls = sum(r["exact_split_calls"] for r in combined)
    exact_counts = sum(r["exact_split_calls"] for r in reports.values())
    if calls != exact_counts or len({r["source_delivery_day"] for r in combined}) != 10:
        raise ValueError("Incomplete registered label archive")
    (output / "actions.jsonl").write_text("".join(json.dumps(r, allow_nan=False) + "\n" for r in combined),
                                          encoding="utf-8")
    early = list(map(json.loads, (ROOT / "round03/customer_training01/actions.jsonl").read_text(encoding="utf-8").splitlines()))
    parts = {}
    for source in SOURCES:
        actions = [a for r in combined for a in r["actions"] if a["exposure"] == source]
        good = sum(a["gain_U"] > TOLERANCE for a in actions)
        parts[source] = {"count": len(actions), "improving": good, "rate": good / len(actions) if actions else None}
    summary = {
        "status": "COMPLETE", "scope": "known exposed development days and sampled relocation pools",
        "development_days": 10, "deduplicated_parent_states": len(combined), "exact_split_calls": calls,
        "independent_audits": sum(row["independent_audits"] for row in reports.values()),
        "maximum_audit_error_U": max(row["maximum_audit_error_U"] for row in combined),
        "strong_states": summarize(combined), "early_development_states_different_pool_design": summarize(early),
        "exposure": parts, "daily_resources_and_calls": reports, "new_batch_elapsed_s": perf_counter() - started,
    }
    write(output / "metrics.json", summary)
    print(json.dumps({key: value for key, value in summary.items() if key != "daily_resources_and_calls"}, indent=2))


def main():
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument("--case", choices=sorted(development_entries()))
    parser.add_argument("--cpu", type=int, default=1)
    parser.add_argument("--pilot", type=Path)
    parser.add_argument("--output", type=Path, required=True)
    args = parser.parse_args()
    if args.case is not None:
        collect(args.case, args.output, args.cpu)
    else:
        if args.pilot is None:
            parser.error("the full batch requires its unchanged completed pilot")
        batch(args.output, args.pilot)


if __name__ == "__main__":
    main()
