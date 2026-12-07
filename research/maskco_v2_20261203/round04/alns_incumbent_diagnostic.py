"""Audit fixed customer-relocation opportunities before and after the ALNS control."""

import json
from pathlib import Path
import sys
from time import perf_counter

HERE = Path(__file__).resolve().parent
ROUND03 = HERE.parent / "round03"
sys.path.insert(0, str(ROUND03))
from state_search import FreightDevTask, distance_delta, neighborhood, np, psutil, relocated
from neighborhood_opportunity import exact

CONTROL = ROUND03 / "jit_alns_online01"
CASE = "vrppdl_be_fr_2_f_p100"
SEED = 72324
TOLERANCE_U = 1e-7
POOL = 32
NEAREST = 16


def read(path):
    return json.loads(path.read_text(encoding="utf-8"))


def audit_delta(task, left, right):
    distance_price = task.c["money"]["distance_U_per_km"]
    return {"U": right["net_benefit_U"] - left["net_benefit_U"],
            "quality_saved_U": left["quality_loss_value_U"] - right["quality_loss_value_U"],
            "distance_saved_U": (left["distance_km"] - right["distance_km"]) * distance_price,
            "refrigeration_saved_U": left["refrigeration_cost_U"] - right["refrigeration_cost_U"],
            "vehicles": right["used_vehicles"] - left["used_vehicles"]}


def investigate(task, parent_routes):
    parent = task.evaluate(parent_routes, audit=True)
    base, moves = neighborhood(parent_routes)
    positions = {customer: index for index, customer in enumerate(base)}
    owner = {customer: index for index, route in enumerate(parent_routes) for customer in route}
    distances = distance_delta(task, base, np.asarray(moves, dtype=np.intp))
    ranked = np.argsort(distances, kind="stable")
    rng = np.random.default_rng(SEED)
    shortlist = np.concatenate((ranked[:NEAREST], rng.choice(ranked[NEAREST:], POOL - NEAREST, replace=False)))
    ref = exact(task, base)
    reference = task.evaluate(ref["routes"], audit=True)
    if audit_delta(task, parent, reference)["U"] < -TOLERANCE_U:
        raise ValueError("Exact Split of the unedited order fell below the parent route partition")
    candidates = []
    for rank, index in enumerate(shortlist):
        move = moves[index]
        order = relocated(base, positions, move)
        result = exact(task, order)
        candidate = task.evaluate(result["routes"], audit=True)
        candidates.append({
            "move": move, "selection": "distance" if rank < NEAREST else "random",
            "customer_route": owner[move[0]], "anchor_route": owner.get(move[1]),
            "distance_delta_giant_tour_km": float(distances[index]),
            "routes": result["routes"], "score": candidate,
            "versus_parent": audit_delta(task, parent, candidate),
            "versus_unedited_split": audit_delta(task, reference, candidate),
            "audit_error_U": result["audit_error_U"],
        })
    best = max(candidates, key=lambda candidate: candidate["score"]["net_benefit_U"])
    return {
        "source_score": parent, "reference_score": reference, "reference_routes": ref["routes"],
        "reference_lift": audit_delta(task, parent, reference),
        "strictly_positive_installable_candidates": sum(c["versus_parent"]["U"] > TOLERANCE_U for c in candidates),
        "strictly_positive_over_unedited_split": sum(c["versus_unedited_split"]["U"] > TOLERANCE_U for c in candidates),
        "best_candidate": best, "candidates": candidates, "full_move_descriptors": len(moves),
    }


def main():
    path = CONTROL / f"{CASE}.json"
    if not path.exists():
        raise FileNotFoundError("The first preregistered ALNS endpoint has not finished")
    control = read(path)
    if control["method"] != "ALNS_JIT_V2" or control["seed"] != 72318 or (
        not control["selected_incumbent_in_budget"] or control["selected_s"] > 60
        or not control["fresh_audit"]["final"]["independently_audited"]
    ):
        raise ValueError("Expected the completed, independently audited 60-second control")
    task = FreightDevTask(CASE)
    if task.identity() != control["task"]:
        raise ValueError("Control and diagnostic input identity differ")
    psutil.Process().cpu_affinity([6])
    started = perf_counter()
    states = {name: investigate(task, tuple(map(tuple, control[field])))
              for name, field in (("admitted_initial", "initial_routes"), ("timed_alns_endpoint", "routes"))}
    if abs(states["admitted_initial"]["source_score"]["net_benefit_U"] - control["initial_U"]) > TOLERANCE_U or (
        abs(states["timed_alns_endpoint"]["source_score"]["net_benefit_U"] - control["U"]) > TOLERANCE_U
    ):
        raise ValueError("Diagnostic source objective differs from the control")
    output = HERE / "diagnostic01"
    output.mkdir(exist_ok=False)
    report = {"case": CASE, "source": path.relative_to(HERE.parent).as_posix(), "case_identity": task.identity(),
              "seed": SEED, "cpu": 6, "candidate_budget_per_state": POOL, "distance_prefix": NEAREST,
              "exact_split_calls": 2 * (1 + POOL), "elapsed_s": perf_counter() - started, "states": states}
    (output / "metrics.json").write_text(json.dumps(report, indent=2, allow_nan=False) + "\n", encoding="utf-8")
    print({name: {"positive": state["strictly_positive_over_unedited_split"],
                  "best_gain_U": state["best_candidate"]["versus_parent"]["U"],
                  "reference_lift_U": state["reference_lift"]["U"]} for name, state in states.items()})


if __name__ == "__main__":
    main()
