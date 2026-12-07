"""Pin frozen classical parents and independently qualify the native trace."""

import argparse
import json
from pathlib import Path
import sys

import numpy as np

HERE = Path(__file__).resolve().parent
ROOT = HERE.parent
sys.path.insert(0, str(ROOT / "round24"))
from mask_probe import EPS, local_task, read, write

SEED = 72356
PARENT_SEED = 72319
MODES = ("greedy", "regret")
STAGES = ("first", "middle", "last")


def prepare(output):
    task_type, _ = local_task()
    study = read(ROOT / "round15/bundle02/development_inputs.json")
    receipt = read(ROOT / "round15/local_audit01.json")
    cases = study["cases"]
    if receipt["status"] != "PASS" or study["confirmation_days_used"] or len(cases) != 10:
        raise ValueError("Expected the original ten audited development sources")
    pinned, inputs = {}, {}
    for case_num, (case, record) in enumerate(sorted(cases.items())):
        task = task_type(case)
        identity = task.identity()
        if record["identity"] != identity or record["source_node_ids"] != list(task.source_node_ids):
            raise ValueError("Original development source identity differs")
        path = ROOT / f"round15/batch_return01/matched90/{case}_{PARENT_SEED}/alns60.json"
        raw = read(path)
        phase = raw["phase_one"]
        if raw["seed"] != PARENT_SEED or raw["case"] != case or phase["task"] != identity or (
            phase["failure"] or not phase["selected_incumbent_in_budget"]
        ):
            raise ValueError("Expected the qualifying pure ALNS history")
        distances = np.asarray(task.ins["distance"])
        model, c = task.model, task.c
        inputs[case] = {"nodes": np.asarray(task.ins["nodes"]).tolist(), "distance": distances.tolist(),
                        "params": [c["routing"]["speed_km_per_min"], model.rate, model.minimum, model.price,
                                   c["money"]["distance_U_per_km"], model.cold, c["routing"]["capacity_kg"]]}
        for cutoff in (10, 45):
            history = list(enumerate(phase["history"]))
            event_index, event = max(((i, row) for i, row in history if row["global_elapsed_s"] <= cutoff),
                                     key=lambda item: (item[1]["global_elapsed_s"], item[0]))
            routes = tuple(map(tuple, event["routes"]))
            score = task.evaluate(routes, audit=True)
            if not event["score"]["independently_audited"] or not score["independently_audited"] or (
                abs(event["score"]["net_benefit_U"] - score["net_benefit_U"]) > EPS
            ):
                raise ValueError("Father route does not match its historical strict objective")
            rng = np.random.default_rng([SEED, case_num, cutoff])
            ids = np.arange(1, 101)
            ties = rng.permutation(100)
            selected = set()
            for anchor in rng.permutation(ids):
                near = ids[np.lexsort((ties, distances[anchor, ids]))]
                customers = tuple(sorted(map(int, [anchor, *near[near != anchor][:39]])))
                if customers in selected:
                    continue
                pool_index = len(selected)
                selected.add(customers)
                pool_id = f"{case}_{PARENT_SEED}_{cutoff}_{pool_index}"
                repair_seed = int(np.random.default_rng([SEED, case_num, cutoff, pool_index, 19]).integers(2**32))
                focal = np.random.default_rng([SEED, case_num, cutoff, pool_index, 83]).integers(2**30, size=3).tolist()
                pinned[pool_id] = {"pool_id": pool_id, "case": case, "day": record["day"], "country": record["country"],
                    "seed": PARENT_SEED, "cutoff_s": cutoff, "pool_index": pool_index, "identity": identity,
                    "parent_routes": routes, "parent_U": score["net_benefit_U"], "parent_route_values": [
                        task.route(route).net_benefit for route in routes],
                    "customers": customers, "original_customer_ids": [task.source_node_ids[n] for n in customers],
                    "source_parent": path.relative_to(ROOT).as_posix(), "source_event_index": event_index,
                    "source_event_elapsed_s": event["global_elapsed_s"], "anchor": int(anchor),
                    "repair_seed": repair_seed, "regret_focal_indices": focal}
                if len(selected) == 2:
                    break
    if len(pinned) != 40:
        raise ValueError("Expected forty spatial qualification pools")
    write(output / "manifest.json", {"scope": "development", "acquisition_seed": SEED, "pools": pinned})
    write(output / "inputs.json", inputs)


def audit(output):
    task_type, _ = local_task()
    manifest, raw = read(output / "manifest.json"), read(output / "native.json")
    expected = [(pool_id, mode) for pool_id in manifest["pools"] for mode in MODES]
    if [(t["pool_id"], t["mode"]) for t in raw["trajectories"]] != expected:
        raise ValueError("Returned traces do not cover the frozen trajectory schedule")
    tasks, contexts = {}, []
    maximum_error = 0.0
    for row in raw["trajectories"]:
        pool = manifest["pools"][row["pool_id"]]
        if pool["case"] not in tasks:
            tasks[pool["case"]] = task_type(pool["case"])
        task = tasks[pool["case"]]
        final = task.evaluate(row["reconstructed_routes"], audit=True)
        if abs(final["net_benefit_U"] - row["reconstructed_U"]) > EPS or not final["independently_audited"]:
            raise ValueError("Completed native reconstruction differs from the independent strict score")
        maximum_error = max(maximum_error, abs(final["net_benefit_U"] - row["reconstructed_U"]))
        if [e["stage_index"] for e in row["contexts"]] != [0, 1, 2]:
            raise ValueError("Missing first, middle, or last reconstruction stage")
        for context in row["contexts"]:
            pending, removed = context["pending"], context["removed_order"]
            partial = [n for route in context["partial_routes"] for n in route]
            customer = context["customer"]
            if sorted(partial + pending) != list(range(1, 101)) or (
                not set(pending) <= set(removed) <= set(pool["customers"]) or customer not in pending
                or context["actual_selected_customer"] not in pending
            ):
                raise ValueError("Trace deviates from nonlearning input ancestry or current action support")
            stage_index = context["stage_index"]
            stage = STAGES[stage_index]
            if context["step_index"] != (0, len(removed) // 2, len(removed) - 1)[stage_index]:
                raise ValueError("Recorded insertions differ from the scheduled three stages")
            if row["mode"] == "regret":
                expected_customer = pending[pool["regret_focal_indices"][stage_index] % len(pending)]
            else:
                expected_customer = pending[0]
            if customer != expected_customer:
                raise ValueError("Focal customer does not match the preregistered index")
            if stage == "first":
                source = [[node for node in route if node not in removed] for route in pool["parent_routes"]]
                if [route for route in source if route] != context["partial_routes"]:
                    raise ValueError("First partial routes differ from the parent after original removal")
            if stage == "last":
                rebuilt = [route.copy() for route in context["partial_routes"]]
                route_index = context["actual_route_index"]
                if route_index == len(rebuilt):
                    rebuilt.append([])
                rebuilt[route_index].insert(context["actual_position"], context["actual_selected_customer"])
                if rebuilt != row["reconstructed_routes"]:
                    raise ValueError("Last observed native action does not reproduce the final reconstruction")
            contexts.append({
                "context_id": f"{row['pool_id']}_{row['mode']}_{stage}", "pool_id": row["pool_id"],
                **{k: pool[k] for k in ("case", "day", "country", "seed", "cutoff_s", "pool_index", "identity")},
                "mode": row["mode"], "stage": stage, **context,
            })
    if len(contexts) != 240:
        raise ValueError("The registered 240 native contexts are incomplete")
    with (output / "contexts.jsonl").open("x", encoding="utf-8") as handle:
        for row in contexts:
            handle.write(json.dumps(row, allow_nan=False) + "\n")
    receipt = {"status": "COMPLETE", "parent_audits": 20, "pools": 40, "trajectories": len(expected),
               "contexts": len(contexts), "slots": sum(len(row["native_slots"]) for row in contexts),
               "independent_reconstruction_audits": len(expected), "max_reconstruction_error_U": maximum_error,
               "unavailable_draws": sum(t["draws"] - 1 for t in raw["trajectories"]),
               "cpu": raw["cpu"], "platform": raw["platform"], "original_kernel_parity_checks": raw["original_kernel_parity_checks"],
               "compile_s": raw["compile_s"], "trace_s": raw["trace_s"]}
    write(output / "summary.json", receipt)
    print(receipt)


if __name__ == "__main__":
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument("stage", choices=("prepare", "audit"))
    parser.add_argument("--output", type=Path, required=True)
    args = parser.parse_args()
    (prepare if args.stage == "prepare" else audit)(args.output)
