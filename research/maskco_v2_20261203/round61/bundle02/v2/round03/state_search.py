"""Advance through new customer moves while the strictly feasible route state is unchanged."""

import argparse
import json
from pathlib import Path
from time import perf_counter, process_time

from neighborhood_opportunity import (
    DATA, HERE, TOLERANCE, FreightDevTask, PreferenceModel, development_entries,
    exact, np, psutil, read_json,
)
from incremental_action_features import prepare


POLICIES = ("distance", "distance_random", "neural", "hybrid")
PILOT_DAYS = ("BE_FR_2_F", "BE_MO_2_F", "NL_FR_2_F", "NL_MO_2_F")
BLOCK = 16
SEED = 72318


def neighborhood(routes):
    """Build unique move descriptors using the original route ownership."""
    base = tuple(customer for route in routes for customer in route)
    owners = tuple(index for index, route in enumerate(routes) for _ in route)
    moves = []
    adjacent_swaps = set()
    for source, customer in enumerate(base):
        gaps = set()
        for target, owner in enumerate(owners):
            if owner != owners[source]:
                target_index = target - int(source < target)
                gaps.update((target_index, target_index + 1))
        gaps.discard(source)
        for gap in sorted(gaps):
            if abs(gap - source) == 1:
                # The same adjacent transposition can be represented by either moved customer.
                edge = min(gap, source)
                if edge in adjacent_swaps:
                    continue
                adjacent_swaps.add(edge)
            after = 0 if gap == 0 else base[gap - 1 if gap <= source else gap]
            moves.append((customer, after))
    return base, moves


def relocated(base, positions, move):
    customer, after = move
    source = positions[customer]
    if after == 0:
        return (customer, *base[:source], *base[source + 1:])
    target = positions[after]
    if target < source:
        return base[:target + 1] + (customer,) + base[target + 1:source] + base[source + 1:]
    return base[:source] + base[source + 1:target + 1] + (customer,) + base[target + 1:]


def distance_delta(task, base, moves):
    """Vectorized distance for ranking policies that do not require economic features."""
    nodes = np.asarray((0, *base), dtype=np.intp)
    distance = np.asarray(task.ins["distance"], dtype=np.float64)
    successor = np.zeros(len(distance), dtype=np.intp)
    predecessor = np.zeros_like(successor)
    successor[nodes] = np.roll(nodes, -1)
    predecessor[nodes] = np.roll(nodes, 1)
    moved, target = moves.T
    before_moved = predecessor[moved]
    after_moved = successor[moved]
    after_target = successor[target]
    return (
        distance[before_moved, after_moved] - distance[before_moved, moved] - distance[moved, after_moved]
        + distance[target, moved] + distance[moved, after_target] - distance[target, after_target]
    )


class StateCandidates:
    def __init__(self, task, routes, model, policy, timing, rng):
        start = perf_counter()
        self.base, self.moves = neighborhood(routes)
        self.positions = {customer: index for index, customer in enumerate(self.base)}
        descriptors = np.asarray(self.moves, dtype=np.intp).reshape(-1, 2)
        timing["candidate_generation_s"] += perf_counter() - start
        self.policy = policy
        self.ranks = {}
        self.cursors = {}
        self.used_indices = set()
        self.used_orders = set()
        self.duplicates = 0
        if not len(descriptors):
            return
        if policy in ("neural", "hybrid"):
            start = perf_counter()
            matrix = prepare(task, self.base).score_moves(descriptors)
            timing["features_s"] += perf_counter() - start
            start = perf_counter()
            utilities = model.predict(matrix)
            timing["prediction_s"] += perf_counter() - start
            start = perf_counter()
            self.ranks["neural"] = np.argsort(-utilities, kind="stable")
            timing["ranking_s"] += perf_counter() - start
        if policy != "neural":
            start = perf_counter()
            distances = distance_delta(task, self.base, descriptors)
            self.ranks["distance"] = np.argsort(distances, kind="stable")
            timing["ranking_s"] += perf_counter() - start
        if policy == "distance_random":
            start = perf_counter()
            self.ranks["random"] = rng.permutation(len(descriptors))
            timing["ranking_s"] += perf_counter() - start
        self.cursors = dict.fromkeys(self.ranks, 0)

    def next_moves(self, ordering, count):
        if ordering not in self.ranks:
            return []
        rank = self.ranks[ordering]
        cursor = self.cursors[ordering]
        result = []
        while cursor < len(rank) and len(result) < count:
            index = int(rank[cursor])
            cursor += 1
            if index in self.used_indices:
                continue
            self.used_indices.add(index)
            order = relocated(self.base, self.positions, self.moves[index])
            if order in self.used_orders:
                self.duplicates += 1
                continue
            self.used_orders.add(order)
            result.append(order)
        self.cursors[ordering] = cursor
        return result

    def next_block(self):
        if self.policy not in ("hybrid", "distance_random"):
            return self.next_moves(self.policy, BLOCK)
        selected = self.next_moves("distance", BLOCK // 2)
        exploration = "neural" if self.policy == "hybrid" else "random"
        selected.extend(self.next_moves(exploration, BLOCK - len(selected)))
        return selected


def solve(task, initial, model, policy, seed, seconds):
    """Run a same-state cached candidate policy on a single audited instance."""
    if policy not in POLICIES or (policy in ("neural", "hybrid") and model is None):
        raise ValueError("Unknown search policy or missing neural weights")
    if not np.isfinite(seconds) or seconds <= 0:
        raise ValueError("Search seconds must be finite and positive")
    initial = tuple(map(tuple, initial))
    task.route.cache_clear()
    task._incremental_edge_features = None
    task._vector_feature_inputs = None
    initial_value = task.evaluate(initial, audit=True)["net_benefit_U"]
    routes, value = initial, initial_value
    started, cpu_started = perf_counter(), process_time()
    deadline = started + seconds
    rng = np.random.default_rng(seed)
    history = [{"elapsed_s": 0.0, "U": initial_value, "origin": "initial"}]
    timing = dict.fromkeys(("candidate_generation_s", "features_s", "prediction_s", "ranking_s",
                            "batch_selection_s", "exact_and_audit_s"), 0.0)
    count = dict.fromkeys(("states_started", "states_prepared", "generated_descriptors", "batches",
                           "reference_calls", "candidate_calls", "timely_exact_calls",
                           "late_exact_calls", "duplicate_orders_skipped", "proposed_unique_orders"), 0)
    maximum_error = 0.0
    stop_reason = "deadline"
    state = None
    state_progress = []

    def assess(order, origin):
        nonlocal maximum_error
        begin = perf_counter()
        evaluation = exact(task, order)
        finished = perf_counter()
        timing["exact_and_audit_s"] += finished - begin
        maximum_error = max(maximum_error, evaluation["audit_error_U"])
        count["reference_calls" if origin == "unedited" else "candidate_calls"] += 1
        if finished > deadline:
            count["late_exact_calls"] += 1
            return None
        count["timely_exact_calls"] += 1
        return evaluation["strict_U"], evaluation["routes"], finished - started, origin

    while perf_counter() < deadline:
        best = None
        if state is None:
            base = tuple(customer for route in routes for customer in route)
            count["states_started"] += 1
            progress = {
                "state": count["states_started"], "available_actions": None, "proposed_unique_actions": 0,
                "evaluated_unique_actions": 0, "timely_evaluated_unique_actions": 0, "batches": 0,
                "remaining_unevaluated_actions": None, "ended_by": "deadline",
            }
            state_progress.append(progress)
            best = assess(base, "unedited")
            if best is None:
                break
            if best[0] < value - TOLERANCE:
                raise ValueError("Unedited Split lost the already feasible route partition")
            if perf_counter() < deadline:
                state = StateCandidates(task, routes, model, policy, timing, rng)
                count["states_prepared"] += 1
                count["generated_descriptors"] += len(state.moves)
                progress["available_actions"] = len(state.moves)
                progress["remaining_unevaluated_actions"] = len(state.moves)
        batch = []
        if state is not None and perf_counter() < deadline:
            begin = perf_counter()
            duplicates_before = state.duplicates
            batch = state.next_block()
            count["duplicate_orders_skipped"] += state.duplicates - duplicates_before
            timing["batch_selection_s"] += perf_counter() - begin
            count["batches"] += int(bool(batch))
            progress["batches"] += int(bool(batch))
            count["proposed_unique_orders"] += len(batch)
            progress["proposed_unique_actions"] += len(batch)
            for order in batch:
                if perf_counter() >= deadline:
                    break
                candidate = assess(order, "relocate")
                progress["evaluated_unique_actions"] += 1
                progress["timely_evaluated_unique_actions"] += int(candidate is not None)
                progress["remaining_unevaluated_actions"] -= 1
                if candidate is not None and (best is None or candidate[0] > best[0] + TOLERANCE):
                    best = candidate
        if best is not None and best[0] > value + TOLERANCE:
            value, routes, elapsed, origin = best
            history.append({"elapsed_s": elapsed, "U": value, "origin": origin})
            progress["ended_by"] = "improved"
            state = None
        elif not batch and perf_counter() < deadline:
            stop_reason = "neighborhood_exhausted"
            progress["ended_by"] = stop_reason
            break
    finished = perf_counter() - started
    cpu_seconds = process_time() - cpu_started
    final = task.evaluate(routes, audit=True)
    if abs(final["net_benefit_U"] - value) > TOLERANCE:
        raise ValueError("Independent audit changed the selected solution")
    if history[-1]["elapsed_s"] > seconds:
        raise ValueError("Selected value was evaluated after the cutoff")
    return {
        "case": task.ins["name"], "geometry": task.ins["geometry_sha256"], "policy": policy,
        "seed": seed, "seconds": seconds, "initial_routes": initial, "initial_U": initial_value,
        "routes": routes, "U": value, "gain_U": value - initial_value, "final": final,
        "stop_reason": stop_reason, "history": history, "timing": timing, "state_progress": state_progress, **count,
        "first_improvement_s": history[1]["elapsed_s"] if len(history) > 1 else None,
        "selected_s": history[-1]["elapsed_s"], "search_finished_s": finished, "cpu_s": cpu_seconds,
        "exact_calls": count["reference_calls"] + count["candidate_calls"],
        "maximum_audit_error_U": maximum_error, "logical_cpus": psutil.Process().cpu_affinity(),
    }


def run_case(case, output, *, cpu, seconds):
    psutil.Process().cpu_affinity([cpu])
    entries = development_entries()
    entry = entries[case]
    day = entry["source_delivery_day"]
    if day not in PILOT_DAYS:
        raise ValueError("Case is outside the four registered pilot days")
    admission = read_json(DATA / "admission_dev01.json")["cases"][case]
    task = FreightDevTask(case)
    initial = tuple(map(tuple, admission["initial_routes"]))
    if task.identity() != admission["case_identity"]:
        raise ValueError("Registered case identity differs from common initial solution")
    checkpoints = HERE / "customer_rankers01"
    registry = read_json(checkpoints / "metrics.json")
    fold = next(row for row in registry["folds"] if row["held_out_day"] == day)
    if fold["held_out_geometry"] != task.ins["geometry_sha256"] or day in fold["training_freight_days"]:
        raise ValueError("Checkpoint must leave this day and geometry out")
    model_path = checkpoints / day / fold["fits"]["raw_gap"]["artifact"]
    model = PreferenceModel.load(model_path)
    arms = list(POLICIES)
    np.random.default_rng(SEED + sorted(entries).index(case)).shuffle(arms)
    output.mkdir(parents=True, exist_ok=False)
    (output / "plan.json").write_text(json.dumps({
        "case": case, "source_delivery_day": day, "country": entry["country"],
        "seconds": seconds, "logical_cpu": cpu, "arms": arms, "batch_size": BLOCK,
    }, indent=2) + "\n", encoding="utf-8")
    for policy in arms:
        result = solve(task, initial, model, policy, SEED, seconds)
        if abs(result["initial_U"] - admission["initial_audit"]["net_benefit_U"]) > TOLERANCE:
            raise ValueError("Initial result differs from registered solution")
        result.update(source_delivery_day=day, country=entry["country"],
                      model=str(model_path.relative_to(HERE)) if policy in ("neural", "hybrid") else None)
        (output / f"{policy}.json").write_text(json.dumps(result, indent=2, allow_nan=False) + "\n",
                                               encoding="utf-8")
        print(case, policy, result["U"], result["exact_calls"], result["stop_reason"], flush=True)


def main():
    parser = argparse.ArgumentParser(description=__doc__)
    cases = sorted(case for case, entry in development_entries().items() if entry["source_delivery_day"] in PILOT_DAYS)
    parser.add_argument("--case", choices=cases, required=True)
    parser.add_argument("--seconds", type=float, default=60)
    parser.add_argument("--cpu", type=int, required=True)
    parser.add_argument("--output", type=Path, required=True)
    args = parser.parse_args()
    run_case(args.case, args.output, cpu=args.cpu, seconds=args.seconds)


if __name__ == "__main__":
    main()
