"""Collect audited cross-route customer moves and replay fixed preference recipes."""

import argparse
import csv
import json
from pathlib import Path
from statistics import fmean
from time import perf_counter

from customer_opportunity import customer_relocations
from neighborhood_opportunity import (
    DATA, HERE, ROUND01, ROUND02, TOLERANCE, FreightDevTask, development_entries,
    exact, np, prepare_features, psutil, read_json,
)
from multigeometry_replay import PreferenceModel, TOP_K, design, fit_neural, make_pairs, read_jsonl
from rank_normalized_replay import normalized_contexts, rank_design


SEED_BASE = 72317
STATES = 4
POOL = 32
NEAREST = 16
MAX_SPLIT_CALLS = 1320
RECIPES = {"raw_uniform": (False, False), "raw_gap": (False, True), "rank_gap": (True, True)}
METHODS = ("distance", "economy", "route_block_model", *RECIPES)


def write_json(path, obj):
    path.write_text(json.dumps(obj, allow_nan=False, indent=2) + "\n", encoding="utf-8")


def candidate_pool(task, routes, rng):
    base, distance = customer_relocations(routes, task.ins["distance"])
    rank = sorted(distance, key=lambda order: (distance[order], order))
    if len(rank) < POOL:
        raise ValueError("Cross-route customer neighborhood cannot fill the registered candidate pool")
    remaining = rank[NEAREST:]
    selected = rank[:NEAREST]
    selected.extend(remaining[i] for i in rng.permutation(len(remaining))[:POOL - NEAREST])
    return base, selected, len(rank)


def collect_case(case, registration, admission, seed):
    task = FreightDevTask(case)
    if task.identity() != admission["case_identity"]:
        raise ValueError(f"Common initial case identity mismatch for {case}")
    routes = tuple(map(tuple, admission["initial_routes"]))
    value = task.evaluate(routes, audit=True)["net_benefit_U"]
    if abs(value - admission["initial_audit"]["net_benefit_U"]) > TOLERANCE:
        raise ValueError(f"Common initial objective mismatch for {case}")
    initial_value = value
    rng = np.random.default_rng(seed)
    seen, contexts, skipped = set(), [], []
    largest_error, calls = 0.0, 0
    for step in range(1, STATES + 1):
        started = perf_counter()
        base, pool, universe = candidate_pool(task, routes, rng)
        key = base, frozenset(pool)
        if key in seen:
            skipped.append(step)
            continue
        seen.add(key)
        parent_routes, parent_value = routes, value
        reference = exact(task, base)
        calls += 1
        if reference["strict_U"] < parent_value - TOLERANCE:
            raise ValueError(f"Unedited order Split fell below the feasible parent for {case}")
        if reference["strict_U"] > value + TOLERANCE:
            routes, value = reference["routes"], reference["strict_U"]
        score = prepare_features(task, base)
        actions, accepted = [], None
        for order, (distance, economy, features) in zip(pool, score.score_many(pool)):
            label = exact(task, order)
            calls += 1
            actions.append(dict(
                label, order=order, distance=distance, economy=economy, features=features,
                gain_U=label["strict_U"] - reference["strict_U"],
            ))
            if label["strict_U"] > value + TOLERANCE:
                routes, value = label["routes"], label["strict_U"]
                accepted = len(actions) - 1
        error = max([reference["audit_error_U"], *(a["audit_error_U"] for a in actions)])
        largest_error = max(largest_error, error)
        contexts.append({
            "case": case, "geometry": task.ins["geometry_sha256"], "state": f"{case}_seed{seed}",
            "bundle": step, "seed": seed, "country": registration["country"],
            "source_delivery_day": registration["source_delivery_day"],
            "base_order": base, "reference": reference, "parent_routes": parent_routes,
            "parent_U": parent_value, "base_split_lift_U": reference["strict_U"] - parent_value,
            "actions": actions, "eligible_move_orders": universe,
            "next_routes": routes, "next_U": value, "accepted_order_index_zero_based": accepted,
            "maximum_audit_error_U": error, "elapsed_s": perf_counter() - started,
        })
    task.route.cache_clear()
    return {
        "case_identity": admission["case_identity"], "source_node_ids": task.source_node_ids,
        "state_count": len(contexts), "skipped_duplicate_slots": skipped,
        "labeled_actions": sum(len(c["actions"]) for c in contexts), "exact_split_calls": calls,
        "independent_audits": calls + 1, "maximum_audit_error_U": largest_error,
        "initial_U": initial_value, "final_U": value, "contexts": contexts,
    }


def collect(output):
    entries = development_entries()
    admission = read_json(DATA / "admission_dev01.json")
    if len(entries) != 10 or admission["status"] != "PASS" or set(entries) != set(admission["cases"]):
        raise ValueError("Registered ten-day development-only admission is required")
    output.mkdir(parents=True, exist_ok=False)
    started = perf_counter()
    summaries = {}
    with (output / "actions.jsonl").open("w", encoding="utf-8") as handle:
        for index, (case, entry) in enumerate(entries.items()):
            collected = collect_case(case, entry, admission["cases"][case], SEED_BASE + index)
            states = collected.pop("contexts")
            write_json(output / f"{case}.json", dict(collected, contexts=states))
            for context in states:
                line = dict(context, source_node_ids=collected["source_node_ids"],
                            case_identity=collected["case_identity"])
                handle.write(json.dumps(line, allow_nan=False) + "\n")
            handle.flush()
            summaries[case] = {key: value for key, value in collected.items()
                               if key not in ("source_node_ids", "case_identity")}
            print("Collected", case, len(states), "states", collected["labeled_actions"], "labels", flush=True)
    total_calls = sum(row["exact_split_calls"] for row in summaries.values())
    if total_calls > MAX_SPLIT_CALLS:
        raise ValueError("More Split calls than registered")
    write_json(output / "metrics.json", {
        "status": "COMPLETE", "evidence_role": "existing VRPPDL development days; new directed customer actions",
        "cases": summaries, "candidate_pool": POOL, "registered_slots": len(entries) * STATES,
        "contexts": sum(row["state_count"] for row in summaries.values()),
        "labeled_actions": sum(row["labeled_actions"] for row in summaries.values()),
        "exact_split_calls": total_calls, "split_call_limit": MAX_SPLIT_CALLS,
        "independent_audits": sum(row["independent_audits"] for row in summaries.values()),
        "maximum_audit_error_U": max(row["maximum_audit_error_U"] for row in summaries.values()),
        "logical_cpus": psutil.Process().cpu_affinity(), "elapsed_s": perf_counter() - started,
    })


def ranker_day_metrics(rows):
    by_day = {}
    for day in sorted({row["source_delivery_day"] for row in rows}):
        subset = [row for row in rows if row["source_delivery_day"] == day]
        by_day[day] = {
            "country": subset[0]["country"], "case": subset[0]["case"], "geometry": subset[0]["geometry"],
            "regret_U": {
                method: {k: fmean(r["regret_U"] for r in subset if r["method"] == method and r["k"] == k)
                         for k in TOP_K}
                for method in METHODS
            },
        }
    def average(days):
        return {method: {k: fmean(day[method][k] for day in days) for k in TOP_K} for method in METHODS}
    by_country = {
        country: average([value["regret_U"] for value in by_day.values() if value["country"] == country])
        for country in sorted({value["country"] for value in by_day.values()})
    }
    return by_day, by_country, average(list(by_country.values()))


def predict_case(context, learned, block_model, rows, scores):
    actions = context["actions"]
    raw = np.asarray([design(action, "learned") for action in actions])
    ranked = rank_design(raw)
    values = {method: -np.asarray([action[method] for action in actions]) for method in ("distance", "economy")}
    values["route_block_model"] = block_model.predict(raw)
    values.update({name: model.predict(ranked if RECIPES[name][0] else raw) for name, model in learned.items()})
    fields = {key: context[key] for key in ("case", "country", "source_delivery_day", "geometry", "state", "bundle")}
    target = np.asarray([action["gain_U"] for action in actions])
    oracle = max(0.0, float(target.max()))
    scores.append(dict(fields, orders=[a["order"] for a in actions], gain_U=target.tolist(),
                       scores={method: estimate.tolist() for method, estimate in values.items()}))
    for method, estimate in values.items():
        order = np.argsort(-estimate, kind="stable")
        for k in TOP_K:
            gain = max(0.0, float(target[order[:k]].max()))
            rows.append(dict(fields, method=method, k=k, oracle_U=oracle,
                             best_gain_U=gain, regret_U=oracle - gain))


def fit(output, corpus):
    freight = read_jsonl(corpus / "actions.jsonl")
    old = read_jsonl(ROUND01 / "result01/actions.jsonl")
    if len(old) != 68 or sum(len(c["actions"]) for c in old) != 2137:
        raise ValueError("Expected the registered 68 local customer-action feature pools")
    days = sorted({c["source_delivery_day"] for c in freight})
    old_geometry = {c["geometry"] for c in old}
    freight_geometry = {c["geometry"] for c in freight}
    if len(days) != 10 or len(freight_geometry) != 10 or old_geometry & freight_geometry or any(
        c["case_identity"]["role"] != "development" or len(c["actions"]) != POOL for c in freight
    ):
        raise ValueError("Corpus differs from registered non-overlapping development days")
    output.mkdir(parents=True, exist_ok=False)
    started = perf_counter()
    levels = {False: {"R_RC": old, "VRPPDL": freight},
              True: {"R_RC": normalized_contexts(old), "VRPPDL": normalized_contexts(freight)}}
    folds, rows, predictions = [], [], []
    reference = ROUND02 / "multigeometry01"
    baseline = {row["held_out_day"]: row for row in read_json(reference / "metrics.json")["folds"]}
    for day in days:
        holdout = [c for c in freight if c["source_delivery_day"] == day]
        geometry, = {c["geometry"] for c in holdout}
        directory = output / day
        directory.mkdir()
        learned, reports = {}, {}
        registered = baseline[day]
        if registered["held_out_geometry"] != geometry or geometry in registered["training_freight_geometries"]:
            raise ValueError(f"Whole-route reference did not leave {day} geometry out")
        block_path = reference / day / registered["fits"]["mixed_neural_full"]["artifact"]
        block = PreferenceModel.load(block_path)
        training_days = [other for other in days if other != day]
        for method, (ranked, economic) in RECIPES.items():
            source = levels[ranked]
            matching = [context for context in source["VRPPDL"] if context["source_delivery_day"] in training_days]
            if any(context["geometry"] == geometry for context in matching):
                raise ValueError(f"Held-out geometry appeared in training for {day}")
            X, winner, loser, weights, metadata = make_pairs(
                {"R_RC": source["R_RC"], "VRPPDL": matching}, "learned", economic=economic,
            )
            model, trace = fit_neural(X, winner, loser, weights)
            artifact = f"{method}.npz"
            model.save(directory / artifact)
            learned[method] = model
            reports[method] = {
                "artifact": artifact, "sources": metadata, "loss_trace": trace, "inputs": X.shape[1],
            }
        for context in holdout:
            predict_case(context, learned, block, rows, predictions)
        folds.append({
            "held_out_day": day, "held_out_geometry": geometry, "training_freight_days": training_days,
            "route_block_model": block_path.relative_to(HERE.parent).as_posix(), "fits": reports,
        })
        print("Completed customer action holdout", day, flush=True)
    by_day, by_country, aggregate = ranker_day_metrics(rows)
    wins = {}
    for method in METHODS:
        values = [data["regret_U"][method][4] - data["regret_U"]["distance"][4] for data in by_day.values()]
        better = sum(value < -TOLERANCE for value in values)
        worse = sum(value > TOLERANCE for value in values)
        wins[method] = {"wins": better, "ties": len(values) - better - worse, "losses": worse}
    write_json(output / "metrics.json", {
        "evidence_role": "repeated VRPPDL development days; newly labeled customer actions; leave one day and geometry out",
        "days": len(days), "contexts": len(predictions),
        "labeled_actions": sum(len(p["orders"]) for p in predictions), "folds": folds,
        "regret_U_by_day": by_day, "regret_U_by_country": by_country,
        "regret_U_equal_country": aggregate, "top4_day_counts_versus_distance": wins,
        "logical_cpus": psutil.Process().cpu_affinity(), "elapsed_s": perf_counter() - started,
    })
    (output / "predictions.jsonl").write_text(
        "".join(json.dumps(row, allow_nan=False) + "\n" for row in predictions), encoding="utf-8",
    )
    with (output / "paired.csv").open("w", encoding="utf-8", newline="") as handle:
        writer = csv.DictWriter(handle, fieldnames=list(rows[0]))
        writer.writeheader()
        writer.writerows(rows)
    print(json.dumps(aggregate, indent=2), flush=True)


def main():
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument("--phase", choices=("collect", "fit", "all"), default="all")
    parser.add_argument("--corpus", type=Path, default=HERE / "customer_training01")
    parser.add_argument("--fits", type=Path, default=HERE / "customer_rankers01")
    args = parser.parse_args()
    psutil.Process().cpu_affinity([5])
    if args.phase in ("collect", "all"):
        collect(args.corpus)
    if args.phase in ("fit", "all"):
        fit(args.fits, args.corpus)


if __name__ == "__main__":
    main()
