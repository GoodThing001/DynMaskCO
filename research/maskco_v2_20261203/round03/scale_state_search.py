"""Run fixed 10-second state-search pairs on the six exposed P10 scale cases."""

import argparse
import json
from pathlib import Path
from statistics import fmean
from time import perf_counter

from state_search import HERE, PreferenceModel, np, psutil, solve
from neighborhood_opportunity import ROUND02
from check_incremental_p10 import ROOT, STUDY, KnownP10Prototype, load_size_adapter, read


SIZES = (200, 500)
POLICIES = ("distance_random", "hybrid")
SECONDS = 10.0
SEED = 72319


class Ensemble:
    def __init__(self, model_paths):
        self.models = tuple(PreferenceModel.load(path) for path in model_paths)

    def predict(self, X):
        return np.mean([model.predict(X) for model in self.models], axis=0)


def write(path, payload):
    path.write_text(json.dumps(payload, indent=2, allow_nan=False) + "\n", encoding="utf-8")


def find_schedule(instances):
    scheduled = []
    for block, placement in enumerate(read(STUDY / "panel.json")):
        record = instances[placement["instance"]]
        if record["panel"] == "P10" and record["N"] in SIZES and placement["replicate"] == 0:
            arms = list(POLICIES)
            np.random.default_rng(SEED + block).shuffle(arms)
            scheduled.append({"block": block, "placement": placement, "record": record, "policies": arms})
    if len(scheduled) != 6 or len({(job["record"]["case"], job["record"]["N"]) for job in scheduled}) != 6:
        raise ValueError("Expected each of the three exposed P10 mothers at both registered sizes")
    return scheduled


def load_task(adapter, record, prototype_record):
    prototype = KnownP10Prototype(prototype_record)

    def original(requested, *, fold, role):
        if requested != record["case"] or fold != prototype.fold or role != prototype.role:
            raise ValueError("Unexpected P10 mother requested by the size adapter")
        return prototype

    factory, _ = adapter(None, original, record)
    task = factory(record["case"], fold=0, role="external_test")
    task.ins["geometry_sha256"] = record["case"]
    return task, prototype


def run_case(job, adapter, prototype_record, model, output, model_paths, memory):
    record, block = job["record"], job["block"]
    case, size = record["case"], record["N"]
    task, prototype = load_task(adapter, record, prototype_record)
    endpoint_file = STUDY / "outputs" / f"{block}_ORDER_SPLIT_D.json"
    archived = read(endpoint_file)
    if archived["case"] != case or archived["N"] != size or archived["instance"] != job["placement"]["instance"]:
        raise ValueError("P10 endpoint and registered instance identity differ")
    routes = tuple(map(tuple, archived["initial_routes"]))
    initial_audit = task.evaluate(routes, audit=True)
    if abs(initial_audit["net_benefit_U"] - archived["initial_U"]) > 1e-6:
        raise ValueError("Common P10 initialization differs from strict audit")
    case_dir = output / f"{size}_{case}"
    case_dir.mkdir()
    write(case_dir / "common_start.json", {
        "case": case, "N": size, "source": record["source"], "panel_block": block,
        "replicate": job["placement"]["replicate"], "original_endpoint": endpoint_file.relative_to(ROOT).as_posix(),
        "initial_routes": routes, "archived_initial_U": archived["initial_U"], "initial_audit": initial_audit,
        "source_customer_ids": record["customer_ids"], "policies_in_execution_order": job["policies"],
    })
    results = []
    for arm in job["policies"]:
        before = memory.memory_info().rss
        row = solve(task, routes, model if arm == "hybrid" else None, arm, SEED, SECONDS)
        after = memory.memory_info().rss
        if row["initial_routes"] != routes or abs(row["initial_U"] - initial_audit["net_benefit_U"]) > 1e-6:
            raise ValueError(f"Common initial schedule changed for {case}/{arm}")
        row.update(
            N=size, source=record["source"], panel_block=block, replicate=job["placement"]["replicate"],
            model_artifacts=[path.relative_to(HERE.parent).as_posix() for path in model_paths]
            if arm == "hybrid" else [],
            rss_before_arm_bytes=before, rss_after_arm_bytes=after,
        )
        write(case_dir / f"{arm}.json", row)
        results.append(row)
        print(size, case, arm, "gain_U", round(row["gain_U"], 6), "actions", row["candidate_calls"],
              "features_s", round(row["timing"]["features_s"], 6), flush=True)
    task.route.cache_clear()
    prototype.route.cache_clear()
    return results


def summarize(rows):
    by_size = {}
    for size in SIZES:
        subset = [row for row in rows if row["N"] == size]
        if len(subset) != 6:
            raise ValueError(f"Expected three complete pairs at N={size}")
        base = {row["case"]: row for row in subset if row["policy"] == "distance_random"}
        pairs = []
        for row in subset:
            if row["policy"] != "hybrid":
                continue
            control = base[row["case"]]
            pairs.append({
                "case": row["case"],
                "hybrid_gain_U": row["gain_U"], "distance_random_gain_U": control["gain_U"],
                "hybrid_minus_distance_random_U": row["U"] - control["U"],
                "hybrid_candidate_calls": row["candidate_calls"], "distance_random_candidate_calls": control["candidate_calls"],
            })
        by_size[size] = {
            "pairs": pairs, "mean_hybrid_minus_distance_random_U":
                fmean(p["hybrid_minus_distance_random_U"] for p in pairs),
            "both_arms_all_positive": all(row["gain_U"] > 1e-7 for row in subset),
            "both_arms_all_evaluated_relocations": all(row["candidate_calls"] > 0 for row in subset),
            "mean_hybrid_features_s": fmean(row["timing"]["features_s"] for row in subset if row["policy"] == "hybrid"),
            "mean_hybrid_prediction_s": fmean(row["timing"]["prediction_s"] for row in subset if row["policy"] == "hybrid"),
            "maximum_selected_s": max(row["selected_s"] for row in subset),
        }
    return by_size


def main():
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument("--cpu", type=int, default=5)
    parser.add_argument("--output", type=Path, default=HERE / "scale_state_search01")
    args = parser.parse_args()
    process = psutil.Process()
    process.cpu_affinity([args.cpu])
    args.output.mkdir(parents=True, exist_ok=False)
    started = perf_counter()
    instances = read(STUDY / "instances.json")
    jobs = find_schedule(instances)
    prototypes = {r["case"]: r for r in instances if r["panel"] == "P10" and r["N"] == 100}
    adapter = load_size_adapter()
    model_paths = tuple(ROUND02 / "neural_pairwise01/local" / f"fold{fold}_learned.npz" for fold in (0, 1))
    model = Ensemble(model_paths)
    write(args.output / "plan.json", {
        "scope": "pre-exposed P10 nested mother examples; development scale pilot",
        "seed": SEED, "seconds": SECONDS, "logical_cpus": process.cpu_affinity(),
        "model_artifacts": [path.relative_to(HERE.parent).as_posix() for path in model_paths],
        "model_reduction": "equal mean of raw action utilities",
        "schedule": [dict(case=job["record"]["case"], N=job["record"]["N"], block=job["block"],
                          policies_in_execution_order=job["policies"]) for job in jobs],
    })
    results = []
    for job in jobs:
        results.extend(run_case(job, adapter, prototypes[job["record"]["case"]], model,
                                args.output, model_paths, process))
    if len(results) != 12 or len({(r["case"], r["N"], r["policy"]) for r in results}) != 12:
        raise ValueError("Incomplete or repeated P10 schedule")
    summary = {
        "status": "COMPLETE", "endpoints": len(results), "pairs": 6,
        "configured_seconds_per_endpoint": SECONDS, "by_N": summarize(results),
        "all_endpoint_audits": all(row["final"]["independently_audited"] for row in results),
        "all_selected_within_budget": all(row["selected_s"] <= SECONDS for row in results),
        "maximum_audit_error_U": max(row["maximum_audit_error_U"] for row in results),
        "maximum_rss_before_arm_bytes": max(row["rss_before_arm_bytes"] for row in results),
        "maximum_rss_after_arm_bytes": max(row["rss_after_arm_bytes"] for row in results),
        "elapsed_s": perf_counter() - started,
    }
    write(args.output / "summary.json", summary)
    print(json.dumps(summary, indent=2))


if __name__ == "__main__":
    main()
