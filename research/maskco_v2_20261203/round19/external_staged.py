"""Run five model-ready 60-second policies on 27 already-exposed external cases."""

import argparse
from concurrent.futures import ThreadPoolExecutor
from datetime import datetime, timezone
import os
from pathlib import Path
import shutil
import subprocess
import sys
from time import perf_counter
from unittest.mock import patch

for variable in ("OMP_NUM_THREADS", "OPENBLAS_NUM_THREADS", "MKL_NUM_THREADS"):
    os.environ[variable] = "1"

HERE = Path(__file__).resolve().parent
PROJ = HERE.parent
sys.path[:0] = [str(PROJ / directory) for directory in ("data", "round18")]
from exposed_external import ExposedExternalTask, ROOT, exposed_cases, read
from certified_online import CertifiedCandidates, JitOptions, PartitionCandidates, local_split_value, np, staged, write
from experiment_scope import Scope, identity, restricted_scope
from profit_core import ProfitTask
from admission_dev import FreightDevTask
from customer_training import read_jsonl


SEED = 72342
CPUS = (5, 7)
SECONDS = 60.0
FIRST = 45.0
EPS = 1e-6
SMOKE_CASE = "dk_data100_a"
ARMS = ("alns60", "old_neural", "guard_neural", "guard_random", "bound_only")
GUARDS = ("guard_neural", "guard_random")
MODEL_ARMS = ("old_neural", "guard_neural")
MODEL = PROJ / "candidate01/full_development01/model.npz"
TRAIN_FILES = ("round01/result01/actions.jsonl", "round03/customer_training01/actions.jsonl")
SOURCE_COUNTS = {"PDPCDPG-D100": (5, 5), "XTW-p100": (10, 10), "GH-p100": (12, 5)}


def schedule():
    entries = exposed_cases()
    cases = sorted(entries, key=lambda case: (entries[case]["dataset"], entries[case]["archive_index"]))
    counts = {source: (sum(entries[c]["dataset"] == source for c in cases),
                       len({entries[c]["geometry"] for c in cases if entries[c]["dataset"] == source}))
              for source in {entry["dataset"] for entry in entries.values()}}
    if counts != SOURCE_COUNTS:
        raise ValueError(f"The fixed 27-case order-bank scope differs: {counts}")
    return [(case, CPUS[index % len(CPUS)]) for index, case in enumerate(cases)]


def geometry_scope():
    manifest = read(MODEL.with_name("manifest.json"))
    if (manifest["parameters"], manifest["training_source_files"], manifest["confirmation_days_used"]) != (
        224, list(TRAIN_FILES), 0
    ):
        raise ValueError("Unexpected old neural ranker training registry")
    original_rows, freight_rows = (read_jsonl(PROJ / relative) for relative in TRAIN_FILES)
    solomon = {row["case"]: row["geometry"] for row in original_rows}
    freight = {row["case"]: row["geometry"] for row in freight_rows}
    if (len(solomon), len(freight), len(set(solomon.values())), len(set(freight.values())),
        sorted({row["source_delivery_day"] for row in freight_rows})) != (6, 10, 2, 10, manifest["training_days"]):
        raise ValueError("Actual training contexts differ from the 224-parameter ranker registry")

    def coordinates(task):
        return tuple(sorted(tuple(row[1:3]) for row in task.ins["nodes"]))

    points = {}
    sources = Scope("maskco_v2_round19_training_geometry", frozenset(identity(c, 0, "train") for c in solomon))
    with restricted_scope(sources):
        for case, geometry in solomon.items():
            task = ProfitTask(case, fold=0, role="train")
            if task.ins["geometry_sha256"] != geometry:
                raise ValueError(f"Canonical R/RC training geometry differs for {case}")
            points[case] = coordinates(task)
    for case, geometry in freight.items():
        task = FreightDevTask(case)
        if task.ins["geometry_sha256"] != geometry:
            raise ValueError(f"Canonical freight training geometry differs for {case}")
        points[case] = coordinates(task)

    train = solomon | freight
    results = {}
    for case, entry in exposed_cases().items():
        projected = coordinates(ExposedExternalTask(case))
        results[case] = {"source": entry["dataset"], "mother_geometry": entry["geometry"],
                         "same_registered_geometry_training_cases": sorted(c for c, value in train.items()
                                                                          if value == entry["geometry"]),
                         "same_projected_coordinates_training_cases": sorted(c for c, value in points.items()
                                                                             if value == projected)}
    return {"training_geometry_groups": {"R_RC": 2, "VRPPDL": 10}, "training_cases": train,
            "evaluation_cases": results, "evaluation_cases_with_overlap": sorted(case for case, item in results.items()
                if item["same_registered_geometry_training_cases"] or item["same_projected_coordinates_training_cases"])}


def ordered_arms(job):
    order = list(ARMS)
    np.random.default_rng(SEED + exposed_cases()[job[0]]["archive_index"]).shuffle(order)
    return order


def registered_geometry():
    report = read(HERE / "geometry_scope01.json")
    evaluation = report["evaluation_cases"]
    if {case: (row["source"], row["mother_geometry"]) for case, row in evaluation.items()} != {
        case: (entry["dataset"], entry["geometry"]) for case, entry in exposed_cases().items()
    }:
        raise ValueError("Verified geometry report and the frozen development registry differ")
    return report


def strict_common(task):
    case = task.ins["name"]
    original = read(PROJ / "round07/external_archive01" / case / "admission.json")
    initial = task.initial()
    value = task.evaluate(initial, audit=True)
    if (original["case_identity"] != task.identity() or original["singleton_audits"] != 100
        or tuple(map(tuple, original["initial_routes"])) != initial or not value["independently_audited"]
        or abs(original["initial_score"]["net_benefit_U"] - value["net_benefit_U"]) > EPS):
        raise ValueError(f"External common initial differs for {case}")
    return initial, value["net_benefit_U"]


def operation_scope(task):
    case = task.ins["name"]
    if case not in exposed_cases():
        raise ValueError("External search is restricted to the original 27 archived cases")
    return restricted_scope(Scope("maskco_v2_round19_exposed", frozenset({(task.fold, task.role, case)}),
                                  frozenset({"initialize", "search"})))


def refine(task, arm, handoff, model, started, deadline):
    gate_events = []
    exact = staged.exact
    reference = None

    def record_exact(task, order):
        nonlocal reference
        result = exact(task, order)
        reference = (order, result)
        return result

    def certified(task, routes, model, policy, timing, rng):
        return CertifiedCandidates(task, routes, model, timing, rng, reference, gate_events)

    if arm in GUARDS:
        with patch.object(staged, "exact", record_exact), patch.object(staged, "StateCandidates", certified):
            outcome = staged.refine(task, handoff["routes"], handoff["U"], model, "hybrid", started, deadline)
    elif arm == "bound_only":
        with patch.object(staged, "StateCandidates", PartitionCandidates):
            outcome = staged.refine(task, handoff["routes"], handoff["U"], None, "hybrid", started, deadline)
    else:
        outcome = staged.refine(task, handoff["routes"], handoff["U"], model, "hybrid", started, deadline)
    return outcome, gate_events


def run_arm(case, initial, initial_u, arm, model, configured, seconds, first):
    outside = perf_counter()
    task = ExposedExternalTask(case)
    insertion = JitOptions(task)
    if abs(task.evaluate(initial, audit=True)["net_benefit_U"] - initial_u) > EPS:
        raise ValueError("Canonical external initial U differs between arms")
    setup = perf_counter() - outside
    cap = seconds if arm == "alns60" else first
    started = perf_counter()
    with patch.object(staged.jit_alns, "search_scope", lambda case: operation_scope(task)):
        phase = staged.alns_phase(task, initial, insertion, configured, started + cap, started)
    if not phase["history"] or not phase["selected_incumbent_in_budget"]:
        raise ValueError("External ALNS run did not preserve a valid in-budget incumbent")
    last = phase["history"][-1]
    handoff = {"routes": last["routes"], "U": last["score"]["net_benefit_U"],
               "global_elapsed_s": last["global_elapsed_s"]}
    if not 0 <= handoff["global_elapsed_s"] <= cap:
        raise ValueError("External ALNS handoff exceeds its phase allowance")
    selected, recipe, gate = handoff, None, []
    if arm != "alns60":
        with operation_scope(task):
            recipe, gate = refine(task, arm, handoff, model if arm in MODEL_ARMS else None, started, started + seconds)
        if recipe["history"]:
            selected = recipe["history"][-1]
    finished = perf_counter() - started
    independent = ExposedExternalTask(case)
    final = independent.evaluate(selected["routes"], audit=True)
    if (not final["independently_audited"] or abs(final["net_benefit_U"] - selected["U"]) > EPS
            or selected["global_elapsed_s"] > seconds or selected["U"] < initial_u - EPS):
        raise ValueError("External endpoint failed independent strict cutoff audit")
    return {"case": case, "source": exposed_cases()[case]["dataset"], "identity": task.identity(), "arm": arm,
            "seed": SEED, "logical_cpus": staged.psutil.Process().cpu_affinity(), "seconds": seconds,
            "first_phase_cap_s": cap, "initial_routes": initial, "initial_U": initial_u, "phase_one": phase,
            "refinement": recipe, "gate_events": gate, "handoff": handoff, "U": selected["U"], "routes": selected["routes"],
            "selected_s": selected["global_elapsed_s"], "final": final, "gain_over_handoff_U": selected["U"] - handoff["U"],
            "model": MODEL.relative_to(PROJ).as_posix() if arm in MODEL_ARMS else None,
            "setup_outside_clock_s": setup, "search_finished_s": finished}


def run_block(job, output, smoke=False):
    case, cpu = job
    staged.psutil.Process().cpu_affinity([cpu])
    seconds, first = (2.0, 1.0) if smoke else (SECONDS, FIRST)
    task = ExposedExternalTask(case)
    initial, initial_u = strict_common(task)
    setup = perf_counter()
    model = staged.PreferenceModel.load(MODEL)
    staged.jit_alns.load_pinned_alns()
    configured = staged.jit_alns.configured_search(staged.jit_alns.profit_search.alns_search, staged.jit_alns.COOLING)
    warm = JitOptions(task)
    warm(task, ((2,),), 1)
    local_split_value(warm.nodes, warm.distances, warm.params, np.asarray([1, 2], dtype=np.int32))
    staged.SEED = SEED
    output.mkdir(parents=True, exist_ok=False)
    order = ordered_arms(job)
    entry = exposed_cases()[case]
    write(output / "plan.json", {"case": case, "cpu": cpu, "seed": SEED, "source": entry["dataset"],
                                 "mother_geometry": entry["geometry"], "identity": task.identity(), "order": order,
                                 "original_source": entry["source_original_reference"],
                                 "original_projection": entry["path"].relative_to(ROOT).as_posix(),
                                 "seconds": seconds, "first_seconds": first, "smoke": smoke,
                                 "cooling": staged.jit_alns.COOLING, "remove_count": staged.jit_alns.REMOVE_COUNT,
                                 "setup_outside_block_clock_s": perf_counter() - setup,
                                 "initial_U": initial_u, "initial_routes": initial})
    for arm in order:
        row = run_arm(case, initial, initial_u, arm, model, configured, seconds, first)
        write(output / f"{arm}.json", row)
        print(case, arm, f"U={row['U']:.6f}", f"selected={row['selected_s']:.4f}s", flush=True)
    write(output / "complete.json", {"status": "COMPLETE", "endpoints": len(ARMS)})


def worker(jobs, output):
    for case, cpu in jobs:
        command = [sys.executable, "-B", "-X", "utf8", str(Path(__file__).resolve()),
                   "--block", case, "--output", str(output / case)]
        with (output / f"{case}.log").open("w", encoding="utf8") as stream:
            code = subprocess.run(command, stdout=stream, stderr=subprocess.STDOUT).returncode
        (output / f"{case}.exit").write_text(f"{code}\n", encoding="utf8")
        if code:
            raise RuntimeError(f"External block {case} failed; see its log")
        print("Completed", case, "on CPU", cpu, flush=True)


def batch(output):
    jobs = schedule()
    geometry = registered_geometry()
    planned_endpoints = len(jobs) * len(ARMS)
    psutil = staged.psutil
    resources = {"checked_utc": datetime.now(timezone.utc).isoformat(),
                 "logical_cpu_percent": psutil.cpu_percent(interval=1.0, percpu=True),
                 "logical_cpus_available": psutil.Process().cpu_affinity(),
                 "available_memory_bytes": psutil.virtual_memory().available,
                 "free_disk_bytes": shutil.disk_usage(output.parent).free}
    output.mkdir(parents=True, exist_ok=False)
    write(output / "plan.json", {"pid": os.getpid(), "jobs": jobs, "arms": ARMS, "seed": SEED,
                                 "seconds": SECONDS, "first_seconds": FIRST, "planned_endpoints": planned_endpoints,
                                 "source_counts_case_then_geometry": SOURCE_COUNTS, "geometry_scope": geometry,
                                 "resources": resources})
    started = perf_counter()
    with ThreadPoolExecutor(max_workers=len(CPUS)) as pool:
        futures = [pool.submit(worker, [job for job in jobs if job[1] == cpu], output) for cpu in CPUS]
        for future in futures:
            future.result()
    ends = sum(read(output / case / "complete.json")["endpoints"] for case, _ in jobs)
    if ends != planned_endpoints:
        raise ValueError(f"External development batch must retain all {planned_endpoints} prespecified endpoints")
    write(output / "complete.json", {"status": "COMPLETE", "endpoints": ends, "elapsed_s": perf_counter() - started,
                                     "finished_utc": datetime.now(timezone.utc).isoformat()})


def main():
    parser = argparse.ArgumentParser(description=__doc__)
    mode = parser.add_mutually_exclusive_group(required=True)
    mode.add_argument("--smoke", action="store_true")
    mode.add_argument("--scope-only", action="store_true")
    mode.add_argument("--block")
    mode.add_argument("--batch", action="store_true")
    parser.add_argument("--output", type=Path, required=True)
    args = parser.parse_args()
    if args.scope_only:
        if args.output.exists():
            parser.error("Select a fresh scope output")
        write(args.output, geometry_scope())
    elif args.smoke:
        run_block(next(job for job in schedule() if job[0] == SMOKE_CASE), args.output, smoke=True)
    elif args.block:
        run_block(next(job for job in schedule() if job[0] == args.block), args.output)
    else:
        batch(args.output.resolve())


if __name__ == "__main__":
    main()
