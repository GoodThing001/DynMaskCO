"""Label a fixed mixture of coupled swaps on the two registered terminal parent panels."""

import argparse
from concurrent.futures import ThreadPoolExecutor
import json
from pathlib import Path
from statistics import fmean
import subprocess
import sys
from time import perf_counter

HERE = Path(__file__).resolve().parent
ROOT = HERE.parent
sys.path.insert(0, str(ROOT / "round16"))
from local_bound import JitOptions, local_split_value, np, score_moves
from state_search import FreightDevTask, exact, neighborhood, psutil, read_json
from vector_features import prepare_features


SEED = 72319
SELECTION_SEED = 72343
EPS = 1e-7
CPUS = (1, 3)
PARENTS = ("bound", "v1")
EXPOSURES = ("economic_bound", "uncut_distance", "random")
TERMINALS = ROOT / "round20/terminal_labels01"
NATIVE = ROOT / "round15/batch_return01/matched90"
INPUTS = ROOT / "round15/bundle02/development_inputs.json"
NATIVE_AUDIT = ROOT / "round15/local_audit01.json"


def write(path, data):
    path.write_text(json.dumps(data, indent=2, allow_nan=False) + "\n", encoding="utf-8")


def registered():
    terminal = read_json(TERMINALS / "summary.json")
    native = read_json(NATIVE_AUDIT)
    cases = sorted(row["case"] for row in terminal["cases"])
    inputs = read_json(INPUTS)["cases"]
    records = {row["case"]: row for row in native["records"] if row["seed"] == SEED}
    if terminal["status"] != "COMPLETE" or terminal["positive_edit_actions"] != 0 or native["status"] != "PASS" or (
        len(cases) != 10 or set(cases) != inputs.keys() or set(cases) != records.keys()
    ):
        raise ValueError("Expected the two fully audited registered development parent panels")
    return cases, inputs, records


def parent(task, case, kind, native_input, native_record):
    if kind == "bound":
        context_path = TERMINALS / case / "context.json"
        context = read_json(context_path)
        source = ROOT / context["source_control"]
        row = read_json(source)
        if row["arm"] != "bound_only" or row["seed"] != SEED or row["selected_s"] > 60 or (
            row["routes"] != context["parent_routes"] or abs(row["U"] - context["parent_score"]["net_benefit_U"]) > EPS
        ):
            raise ValueError("Round20 parent does not match the frozen bound endpoint")
        metadata = context
    else:
        context_path = INPUTS
        source = NATIVE / f"{case}_{SEED}/v1.json"
        row = read_json(source)
        audit = row["fresh_terminal_audit"]
        if row["method"] != "ORDER_SPLIT" or row["seed"] != SEED or row["case"] != case or (
            row["matched_seconds"] != 60 or row["selected_s"] > 60 or not audit["independently_audited"]
            or abs(row["U"] - native_record["v1_U"]) > EPS or abs(row["U"] - audit["net_benefit_U"]) > EPS
        ):
            raise ValueError("Round15 parent does not match the independently audited frozen v1 endpoint")
        metadata = native_input
    if task.identity() != metadata["identity"] or list(task.source_node_ids) != metadata["source_node_ids"]:
        raise ValueError("Strict evaluator source identity or original customer IDs differ")
    routes = tuple(map(tuple, row["routes"]))
    audited = task.evaluate(routes, audit=True)
    if not audited["independently_audited"] or abs(audited["net_benefit_U"] - row["U"]) > EPS:
        raise ValueError("Strict parent audit disagrees with recorded endpoint")
    return routes, audited, source.relative_to(ROOT).as_posix(), context_path.relative_to(ROOT).as_posix()


def swap_universe(routes):
    base = tuple(node for route in routes for node in route)
    owners = np.repeat(np.arange(len(routes)), [len(route) for route in routes])
    first, second = np.triu_indices(len(base), k=1)
    cross = owners[first] != owners[second]
    pairs = np.stack((first[cross], second[cross]), axis=1)
    return base, pairs


def uncut_distance_gains(task, base, pairs):
    path = np.array((0, *base, 0), dtype=np.intp)
    i, j = pairs.T
    arc = np.stack((i, i + 1, j, j + 1), axis=1)
    left, right = path[arc], path[arc + 1]
    a, b = path[i + 1, None], path[j + 1, None]
    new_left = np.where(left == a, b, np.where(left == b, a, left))
    new_right = np.where(right == a, b, np.where(right == b, a, right))
    distance = np.asarray(task.ins["distance"])
    gains = distance[left, right] - distance[new_left, new_right]
    gains[j == i + 1, 2] = 0
    return gains.sum(axis=1)


def local_swap_bounds(task, routes, base, pairs):
    engine = JitOptions(task)
    original = np.array([task.route(route).net_benefit for route in routes])
    total = float(original.sum())
    locations = {node: (rid, index) for rid, route in enumerate(routes) for index, node in enumerate(route)}
    cache = {}

    def price(route, position, incoming):
        edited = route[:position] + (incoming,) + route[position + 1:]
        if edited not in cache:
            cache[edited] = float(local_split_value(engine.nodes, engine.distances, engine.params,
                                                    np.asarray(edited, dtype=np.int32)))
        return cache[edited]

    bounds = np.empty(len(pairs))
    for k, (i, j) in enumerate(pairs):
        a, b = base[i], base[j]
        r1, n1 = locations[a]
        r2, n2 = locations[b]
        bounds[k] = total - original[r1] - original[r2] + price(routes[r1], n1, b) + price(routes[r2], n2, a)
    return bounds, len(cache)


def sample(bounds, distance, kind, day_index):
    rng = np.random.default_rng([SELECTION_SEED, PARENTS.index(kind), day_index])
    first = np.argsort(-bounds, kind="stable")[:128]
    remaining = np.ones(len(bounds), dtype=bool)
    remaining[first] = False
    by_distance = np.argsort(-distance, kind="stable")
    second = by_distance[remaining[by_distance]][:64]
    remaining[second] = False
    third = rng.choice(np.flatnonzero(remaining), min(64, int(remaining.sum())), replace=False)
    return np.concatenate((first, second, third)), (
        [EXPOSURES[0]] * len(first) + [EXPOSURES[1]] * len(second) + [EXPOSURES[2]] * len(third)
    )


def swapped(base, first, second):
    order = list(base)
    order[first], order[second] = order[second], order[first]
    return tuple(order)


def collect(task, case, kind, day_index, native_input, native_record, output, pilot):
    start = perf_counter()
    routes, parent_score, source, source_context = parent(task, case, kind, native_input, native_record)
    parent_u = parent_score["net_benefit_U"]
    base, pairs = swap_universe(routes)
    if sorted(base) != list(range(1, 101)) or len(pairs) != 4950 - sum(len(r) * (len(r) - 1) // 2 for r in routes):
        raise ValueError("Swap domain must cover the original one hundred customers exactly once")
    reference = exact(task, base)
    ref_u = reference["strict_U"]
    if ref_u < parent_u - EPS:
        raise ValueError("Unedited full Split lost the parent partition")
    if kind == "bound":
        previous = read_json(TERMINALS / case / "summary.json")
        if previous["positive_moves"] != 0 or abs(ref_u - previous["unedited_reference_U"]) > EPS:
            raise ValueError("The original single-relocation certificate differs")

    tick = perf_counter()
    bounds, cached = local_swap_bounds(task, routes, base, pairs)
    distance = uncut_distance_gains(task, base, pairs)
    swap_s = perf_counter() - tick
    selected, exposures = sample(bounds, distance, kind, day_index)
    orders = [swapped(base, *pairs[k]) for k in selected]
    if len(set(orders)) != len(orders) or len(orders) != min(256, len(pairs)):
        raise ValueError("Expected the fixed unique strict-label allocation")
    if pilot:
        dist = np.asarray(task.ins["distance"])

        def tour_distance(order):
            return sum(dist[a, b] for a, b in zip((0, *order), (*order, 0)))

        # Adjacent inter-route pairs share an arc, so this exercises the overlap correction.
        checks = set(selected.tolist()) | set(np.flatnonzero(pairs[:, 1] == pairs[:, 0] + 1))
        parent_distance = tour_distance(base)
        for k in checks:
            if abs(parent_distance - tour_distance(swapped(base, *pairs[k])) - distance[k]) > EPS:
                raise ValueError("Swap distance failed explicit whole-order recomputation")

    tick = perf_counter()
    features = prepare_features(task, base).score_many(orders)
    rows = []
    for k, exposure, order, (dist, economy, extra) in zip(selected, exposures, orders, features):
        result = exact(task, order)
        bound = float(bounds[k])
        if bound > result["strict_U"] + EPS:
            raise ValueError("Local feasible swap bound exceeds the exact whole-order Split")
        a, b = (base[position] for position in pairs[k])
        rows.append({
            "swap": [a, b], "swap_source_node_ids": [task.source_node_ids[a], task.source_node_ids[b]],
            "order": order, "exposure": exposure, "bound_U": bound if np.isfinite(bound) else None,
            "distance_gain": float(distance[k]), "gain_over_parent_U": result["strict_U"] - parent_u,
            "gain_U": result["strict_U"] - ref_u, "X12": [dist, economy, *extra], **result,
        })
    labels_s = perf_counter() - tick

    relocation = None
    if kind == "v1":
        _, moves = neighborhood(routes)
        values, timing = score_moves(task, routes, moves)
        best = float(np.max(values))
        relocation = {"count": len(values), "best_bound_U": best, "best_bound_gain_over_parent_U": best - parent_u,
                      "best_bound_gain_over_reference_U": best - ref_u,
                      "positive_bound_over_parent": int(np.count_nonzero(values > parent_u + EPS)),
                      "positive_bound_over_reference": int(np.count_nonzero(values > ref_u + EPS)), **timing}
    best = max(rows, key=lambda row: row["strict_U"])
    summary = {
        "case": case, "kind": kind, "parent_U": parent_u, "reference_U": ref_u,
        "unedited_gain_over_parent_U": ref_u - parent_u, "swap_candidates": len(pairs), "strict_labels": len(rows),
        "exact_calls": len(rows) + 1, "independent_full_audits": len(rows) + 2,
        "positive_swap_bounds_over_parent": int(np.count_nonzero(bounds > parent_u + EPS)),
        "positive_swap_bounds_over_reference": int(np.count_nonzero(bounds > ref_u + EPS)),
        "positive_strict_swaps_over_parent": sum(row["gain_over_parent_U"] > EPS for row in rows),
        "positive_strict_swaps_over_reference": sum(row["gain_U"] > EPS for row in rows),
        "best_swap": best["swap"], "best_swap_exposure": best["exposure"],
        "best_swap_gain_over_parent_U": best["gain_over_parent_U"], "best_swap_gain_over_reference_U": best["gain_U"],
        "best_swap_exposure_gain_U": {tag: max(row["gain_U"] for row in rows if row["exposure"] == tag) for tag in EXPOSURES},
        "native_single_relocation": relocation, "local_cached_route_orders": cached,
        "swap_scoring_s": swap_s, "feature_and_exact_label_s": labels_s, "elapsed_s": perf_counter() - start,
        "max_bound_excess_U": max(0.0, max(row["bound_U"] - row["strict_U"] for row in rows if row["bound_U"] is not None)),
        "max_split_audit_error_U": max(row["audit_error_U"] for row in rows),
    }
    output.mkdir(parents=True, exist_ok=False)
    write(output / "context.json", {
        "case": case, "parent_kind": kind, "seed": SEED, "role": "development", "day": native_input["day"],
        "country": native_input["country"], "day_index": day_index, "identity": task.identity(),
        "source_node_ids": list(task.source_node_ids), "source_parent": source, "source_context": source_context,
        "parent_routes": routes, "parent_score": parent_score, "reference": reference, "base_order": base,
    })
    np.savez_compressed(output / "universe.npz", swaps=np.asarray(base)[pairs], bound_U=bounds,
                        uncut_distance_gain=distance, strict_label_indices=selected)
    with (output / "actions.jsonl").open("w", encoding="utf-8") as handle:
        for row in rows:
            handle.write(json.dumps(row, allow_nan=False) + "\n")
    write(output / "summary.json", summary)
    print(case, kind, "swaps", len(pairs), "positive exact", summary["positive_strict_swaps_over_reference"],
          "best gain over reference", best["gain_U"], flush=True)


def run_cases(cases, output, cpu, pilot_case=None):
    psutil.Process().cpu_affinity([cpu])
    registry, inputs, records = registered()
    start = perf_counter()
    engine = JitOptions(FreightDevTask(cases[0]))
    local_split_value(engine.nodes, engine.distances, engine.params, np.array([1, 2], dtype=np.int32))
    write(output / f"warm_cpu{cpu}.json", {"cpu": cpu, "warm_s": perf_counter() - start})
    del engine
    for case in cases:
        task = FreightDevTask(case)
        for kind in PARENTS:
            collect(task, case, kind, registry.index(case), inputs[case], records[case], output / kind / case,
                    pilot_case is not None)
            task.route.cache_clear()


def run_worker(cpu, output):
    command = [sys.executable, "-B", "-X", "utf8", str(Path(__file__).resolve()),
               "--worker", str(cpu), "--output", str(output)]
    with (output / f"cpu{cpu}.log").open("w", encoding="utf-8") as log:
        status = subprocess.run(command, stdout=log, stderr=subprocess.STDOUT).returncode
    (output / f"cpu{cpu}.exit").write_text(f"{status}\n", encoding="utf-8")
    if status:
        raise RuntimeError(f"Swap-label worker on CPU {cpu} failed; see its log")


def summarize(cases, output, elapsed):
    rows = [read_json(output / kind / case / "summary.json") for kind in PARENTS for case in cases]
    summary = {}
    for kind in PARENTS:
        group = [row for row in rows if row["kind"] == kind]
        top = [row["best_swap_gain_over_reference_U"] for row in group]
        parent = [row["best_swap_gain_over_parent_U"] for row in group]
        summary[kind] = {
            "parents": len(group),
            "positive_certified_parents": sum(row["positive_swap_bounds_over_reference"] > 0 for row in group),
            "positive_strict_parents": sum(gain > EPS for gain in top),
            "positive_strict_actions": sum(row["positive_strict_swaps_over_reference"] for row in group),
            "all_possible_swaps": sum(row["swap_candidates"] for row in group),
            "strict_swap_labels": sum(row["strict_labels"] for row in group),
            "best_swap_gain_by_case_U": {row["case"]: row["best_swap_gain_over_reference_U"] for row in group},
            "mean_improvement_with_reference_fallback_U": fmean(max(0.0, gain) for gain in top),
            "mean_improvement_over_parent_with_parent_fallback_U": fmean(max(0.0, gain) for gain in parent),
        }
    native = [row["native_single_relocation"] for row in rows if row["kind"] == "v1"]
    write(output / "summary.json", {
        "status": "COMPLETE", "parents": len(rows), "elapsed_s": elapsed,
        "strict_split_calls": sum(row["exact_calls"] for row in rows),
        "independent_full_audits": sum(row["independent_full_audits"] for row in rows),
        "maximum_split_audit_error_U": max(row["max_split_audit_error_U"] for row in rows),
        "maximum_bound_excess_U": max(row["max_bound_excess_U"] for row in rows),
        "native_single_positive_parent_count": sum(row["positive_bound_over_parent"] > 0 for row in native),
        "native_single_positive_reference_count": sum(row["positive_bound_over_reference"] > 0 for row in native),
        "by_parent_kind": summary, "cases": rows,
    })


def main():
    parser = argparse.ArgumentParser(description=__doc__)
    mode = parser.add_mutually_exclusive_group()
    mode.add_argument("--pilot-case")
    mode.add_argument("--worker", type=int, choices=CPUS)
    parser.add_argument("--output", type=Path, required=True)
    args = parser.parse_args()
    output = args.output.resolve()
    cases, _, _ = registered()
    if args.worker is not None:
        run_cases(cases[CPUS.index(args.worker)::len(CPUS)], output, args.worker)
        return
    if args.pilot_case:
        if args.pilot_case not in cases:
            parser.error("Expected a registered development case")
        cases = [args.pilot_case]
    memory = psutil.virtual_memory().available
    if memory < 1024**3:
        raise ValueError("Need at least 1 GiB available for the registered workers")
    output.mkdir(parents=True, exist_ok=False)
    write(output / "plan.json", {
        "cases": cases, "parent_kinds": PARENTS, "parent_seed": SEED, "selection_seed": SELECTION_SEED,
        "allocation": dict(zip(EXPOSURES, (128, 64, 64))), "cpus": CPUS[:1] if args.pilot_case else CPUS,
        "memory_available_before_bytes": memory, "pilot": bool(args.pilot_case),
    })
    start = perf_counter()
    if args.pilot_case:
        run_cases(cases, output, CPUS[0], args.pilot_case)
    else:
        with ThreadPoolExecutor(max_workers=len(CPUS)) as pool:
            workers = [pool.submit(run_worker, cpu, output) for cpu in CPUS]
            for job in workers:
                job.result()
    summarize(cases, output, perf_counter() - start)


if __name__ == "__main__":
    main()
