"""Validate and time incremental Split on 40 fixed archived and freight development orders."""

import argparse
from collections import Counter, defaultdict
import json
from pathlib import Path
import random
from statistics import median
import sys
from time import perf_counter

HERE = Path(__file__).resolve().parent
sys.path[:0] = [str(HERE.parent / "round01"), str(HERE.parent / "data")]
from replay import ProfitTask, Scope, exact_split, identity, restricted_scope
from admission_dev import FreightDevTask
from incremental_split import EPS, segment_values, split

import psutil

SEED = 72314
CORPORA = {
    "archived": HERE.parent / "round01/archive_result01/actions.jsonl",
    "freight": HERE / "freight_actions01/actions.jsonl",
}
ARCHIVED_CASES_PER_GEOMETRY = 5


def sample_orders():
    rng = random.Random(SEED)
    cases = []
    for source, path in CORPORA.items():
        grouped = defaultdict(lambda: defaultdict(list))
        with path.open(encoding="utf-8") as handle:
            for line in handle:
                row = json.loads(line)
                grouped[row["geometry"]][row["case"]].append(row)

        for geometry in sorted(grouped):
            by_case = grouped[geometry]
            selected = sorted(by_case)
            if source == "archived":
                selected = sorted(rng.sample(selected, ARCHIVED_CASES_PER_GEOMETRY))
            for case in selected:
                context = rng.choice(by_case[case])
                order = tuple(rng.choice(context["actions"])["order"])
                base = tuple(context["base_order"])
                cases.append(dict(source=source, case=case, geometry=geometry, state=context["state"],
                                  bundle=context["bundle"], orders=(base, order)))
    if Counter(item["source"] for item in cases) != {"archived": 10, "freight": 10}:
        raise ValueError("Validation input differs from the registered 20-case sample")
    return cases


def check_arcs(task, order):
    observed = {(start, stop): value for start, stop, value in segment_values(task, order)}
    max_error = 0.0
    checked = 0
    counts = Counter()
    for start in range(len(order)):
        for stop in range(start + 1, len(order) + 1):
            route = task.route(order[start:stop])
            actual = observed.get((start, stop))
            checked += 1
            if route.feasible != (actual is not None):
                raise ValueError(f"Feasibility mismatch for {task.ins['name']} {start}:{stop} "
                                 f"({route.reason}): {route.route}")
            counts[route.reason] += 1
            if route.feasible:
                error = abs(actual - route.net_benefit)
                if error > EPS:
                    raise ValueError(f"Economic arc mismatch ({error} U) for {task.ins['name']} {start}:{stop}")
                if any(stop_row["wait"] > EPS for stop_row in route.stops):
                    counts["feasible_with_waiting"] += 1
                max_error = max(max_error, error)
    return checked, counts, max_error


def time_pair(task, order, reverse):
    pair = (("reference", exact_split), ("incremental", split))
    values, results = {}, {}
    for name, solver in reversed(pair) if reverse else pair:
        task.route.cache_clear()
        started = perf_counter()
        results[name] = solver(task, order)
        values[name] = perf_counter() - started
    task.route.cache_clear()

    reference_value, reference_routes = results["reference"]
    value, routes = results["incremental"]
    if routes != reference_routes or abs(value - reference_value) > EPS:
        raise ValueError(f"Split endpoint differs for {task.ins['name']}")
    audited = task.evaluate(routes, audit=True)["net_benefit_U"]
    if abs(value - audited) > EPS or abs(reference_value - audited) > EPS:
        raise ValueError(f"Split endpoint audit mismatch for {task.ins['name']}")
    return values, max(abs(value - reference_value), abs(value - audited))


def verify_cases(cases):
    archived = frozenset(identity(item["case"], 0, "train") for item in cases if item["source"] == "archived")
    reports = []
    with restricted_scope(Scope("incremental_split_validation", archived)):
        for item in cases:
            case = item["case"]
            source = item["source"]
            task = FreightDevTask(case) if source == "freight" else ProfitTask(case, fold=0, role="train")
            if task.ins["geometry_sha256"] != item["geometry"]:
                raise ValueError(f"Development sample geometry mismatch for {case}")
            for kind, order in zip(("unedited", "relocation"), item["orders"]):
                task.route.cache_clear()
                arcs, reasons, arc_error = check_arcs(task, order)
                timings, endpoint_error = time_pair(task, order, reverse=kind == "relocation")
                reports.append(dict(case=case, source=source, state=item["state"], bundle=item["bundle"],
                                    kind=kind, order=order, arc_checks=arcs, arc_reasons=reasons,
                                    max_arc_abs_error_U=arc_error, max_endpoint_abs_error_U=endpoint_error,
                                    cold_cache_wall_s=timings))
            task.route.cache_clear()
            print(f"{case}: all segment checks and both exact cuts agree", flush=True)
    return reports


def summarize(reports):
    counts = Counter()
    for row in reports:
        counts.update(row["arc_reasons"])
    return {
        "orders": len(reports),
        "segment_checks": sum(row["arc_checks"] for row in reports),
        "segment_reasons": counts,
        "max_arc_abs_error_U": max(row["max_arc_abs_error_U"] for row in reports),
        "max_endpoint_abs_error_U": max(row["max_endpoint_abs_error_U"] for row in reports),
        "cold_cache_wall_s": {
            method: sum(row["cold_cache_wall_s"][method] for row in reports)
            for method in ("reference", "incremental")
        },
        "median_order_speedup": median(row["cold_cache_wall_s"]["reference"] /
                                      row["cold_cache_wall_s"]["incremental"] for row in reports),
    }


def main():
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument("--output", type=Path, required=True)
    args = parser.parse_args()
    if args.output.exists():
        parser.error("choose a new report file")
    psutil.Process().cpu_affinity([7])
    reports = verify_cases(sample_orders())
    summary = {
        "status": "PASS",
        "sample_seed": SEED,
        "logical_cpus": psutil.Process().cpu_affinity(),
        "corpora": {name: path.relative_to(HERE.parent).as_posix() for name, path in CORPORA.items()},
        "timing": "Wall time per Split call with the reference route cache cleared before each arm; "
                  "arc validation, input loading and terminal audits excluded.",
        "overall": summarize(reports),
        "by_source": {source: summarize([row for row in reports if row["source"] == source]) for source in CORPORA},
        "samples": reports,
    }
    args.output.write_text(json.dumps(summary, indent=2, allow_nan=False) + "\n", encoding="utf-8")
    print(json.dumps(summary["overall"], indent=2))


if __name__ == "__main__":
    main()
