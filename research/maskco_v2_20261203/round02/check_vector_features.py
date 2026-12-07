"""Validate all archived feature rows and time fixed-size P10 candidate pools."""

import argparse
from collections import defaultdict
import json
from pathlib import Path
from statistics import median
from time import perf_counter

from check_incremental_p10 import ROOT, STUDY, KnownP10Prototype, load_size_adapter, read
from check_incremental_split import CORPORA, FreightDevTask, ProfitTask, Scope, identity, restricted_scope
from directed_features import prepare_features as scalar_prepare
from route_pool import pool
from vector_features import prepare_features as vector_prepare

import numpy as np
import psutil


REPEATS = 20
SEED = 72318
SIZES = (50, 100, 200, 500)
FIELDS = (
    "distance_U", "economy_U", "distance_km", "pair_exposure_U", "triple_exposure_U",
    "peak_exposure_U", "window_lateness_min", "minimum_window_slack_min", "age_overage_min",
    "incompatible_pairs", "slack_weighted_exposure", "introduced_arcs",
)
REL_TOL = 1e-12
ABS_TOL = 1e-7


def flatten(scores):
    return np.asarray([(distance, economy, *features) for distance, economy, features in scores])


def compare(expected, actual):
    if not np.isfinite(expected).all() or not np.isfinite(actual).all():
        raise ValueError("Non-finite feature value")
    np.testing.assert_allclose(actual, expected, rtol=REL_TOL, atol=ABS_TOL)
    np.testing.assert_array_equal(actual[:, (9, 11)], expected[:, (9, 11)])
    return np.max(np.abs(actual - expected), axis=0)


def verify_context(task, base, orders, stored=None):
    scalar = scalar_prepare(task, base)
    vector = vector_prepare(task, base)
    expected = flatten([scalar(order) for order in orders])
    scalar_error = compare(expected, flatten([vector(order) for order in orders]))
    batch_error = compare(expected, flatten(vector.score_many(orders)))
    saved_error = compare(expected, flatten(stored)) if stored else np.zeros(len(FIELDS))
    return np.maximum(scalar_error, batch_error), saved_error


def verify_corpus(source, path):
    by_case = defaultdict(list)
    with path.open(encoding="utf-8") as handle:
        for line in handle:
            row = json.loads(line)
            by_case[row["case"]].append(row)

    max_error = np.zeros(len(FIELDS))
    saved_error = np.zeros(len(FIELDS))
    actions = contexts = 0
    allowed = frozenset(identity(case, 0, "train") for case in by_case) if source == "archived" else frozenset()
    with restricted_scope(Scope("maskco_v2_vector_feature_parity", allowed)):
        for case, rows in by_case.items():
            task = ProfitTask(case, fold=0, role="train") if source == "archived" else FreightDevTask(case)
            for context in rows:
                candidates = context["actions"]
                errors, saved = verify_context(
                    task, context["base_order"], [action["order"] for action in candidates],
                    [(action["distance"], action["economy"], action["features"]) for action in candidates],
                )
                max_error = np.maximum(max_error, errors)
                saved_error = np.maximum(saved_error, saved)
                actions += len(candidates)
                contexts += 1
    expected = (538, 8608) if source == "archived" else (40, 640)
    if (contexts, actions) != expected:
        raise ValueError(f"{source} corpus differs from the registered input")
    return {"contexts": contexts, "actions": actions, "max_abs_error": dict(zip(FIELDS, max_error.tolist())),
            "stored_vs_scalar_max_abs_error": dict(zip(FIELDS, saved_error.tolist()))}


def timings(task, base, orders):
    def compute(name):
        prepare = scalar_prepare if name == "scalar" else vector_prepare
        scorer = prepare(task, base)
        return scorer.score_many(orders) if name == "vector_batch" else [scorer(order) for order in orders]

    names = ("scalar", "vector_single", "vector_batch")
    values = {name: [] for name in names}
    for repetition in range(REPEATS):
        offset = repetition % len(names)
        for name in names[offset:] + names[:offset]:
            started = perf_counter()
            compute(name)
            values[name].append(perf_counter() - started)

    first_vector = {}
    for name in ("vector_single", "vector_batch"):
        del task._vector_feature_inputs
        started = perf_counter()
        compute(name)
        first_vector[name] = perf_counter() - started
    return {name: median(samples) for name, samples in values.items()}, first_vector


def p10():
    rows = []
    instances = read(STUDY / "instances.json")
    prototypes = {r["case"]: r for r in instances if r["panel"] == "P10" and r["N"] == 100}
    adapter = load_size_adapter()
    for block, placement in enumerate(read(STUDY / "panel.json")):
        record = instances[placement["instance"]]
        if record["panel"] != "P10" or placement["replicate"] != 0:
            continue
        case = record["case"]
        prototype = KnownP10Prototype(prototypes[case])

        def original(requested, *, fold, role):
            if requested != case or fold != prototype.fold or role != prototype.role:
                raise ValueError("P10 evaluator requested a different exposed case")
            return prototype

        factory, _ = adapter(None, original, record)
        task = factory(case, fold=0, role="external_test")
        source = STUDY / "outputs" / f"{block}_ORDER_SPLIT_D.json"
        endpoint = read(source)
        if endpoint["case"] != case or endpoint["N"] != record["N"] or endpoint["instance"] != placement["instance"]:
            raise ValueError("Archived P10 common initial identity differs")
        routes = tuple(tuple(route) for route in endpoint["initial_routes"])
        base, orders = pool(task, routes, np.random.default_rng(SEED + block))
        if len(orders) != 16:
            raise ValueError("Expected 16 fixed P10 route-block candidate orders")
        errors, _ = verify_context(task, base, orders)
        repeat, first = timings(task, base, orders)
        rows.append({"case": case, "N": record["N"], "source": source.relative_to(ROOT).as_posix(),
                     "candidates": len(orders), "seed": SEED + block,
                     "max_abs_error": dict(zip(FIELDS, errors.tolist())),
                     "prepared_median_seconds_per_pool": repeat,
                     "first_pool_seconds_with_input_preparation": first})
    if len(rows) != 12:
        raise ValueError("Expected one pool for each P10 mother case and scale")
    return rows


def main():
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument("--output", type=Path, required=True)
    args = parser.parse_args()
    if args.output.exists():
        parser.error("choose a new report file")
    psutil.Process().cpu_affinity([7])
    corpora = {source: verify_corpus(source, path) for source, path in CORPORA.items()}
    sizes = p10()
    report = {
        "status": "PASS",
        "logical_cpus": psutil.Process().cpu_affinity(),
        "rtol": REL_TOL, "atol": ABS_TOL, "exact_count_fields": ["incompatible_pairs", "introduced_arcs"],
        "archival_corpora": corpora,
        "p10_candidate_orders": sum(row["candidates"] for row in sizes),
        "p10_timings": {"protocol": "20 interleaved repeats per case; includes base-order preparation and "
                                    "return conversion; candidate generation and model scoring excluded. "
                                    "First-pool rows separately include task-array preparation.",
                        "cases": sizes,
                        "median_by_N": {n: {
                            method: median(row["prepared_median_seconds_per_pool"][method] for row in sizes if row["N"] == n)
                            for method in ("scalar", "vector_single", "vector_batch")
                        } for n in SIZES}},
    }
    args.output.write_text(json.dumps(report, indent=2, allow_nan=False) + "\n", encoding="utf-8")
    print(json.dumps(report["p10_timings"]["median_by_N"], indent=2))


if __name__ == "__main__":
    main()
