"""Exhaustively label single-customer moves at fixed nonlearning terminal states."""

import argparse
from pathlib import Path
import sys
from time import perf_counter

HERE = Path(__file__).resolve().parent
ROOT = HERE.parent
sys.path[:0] = [str(ROOT / name) for name in ("round05", "round03")]
import alns_customer_labels as collector
from state_search import neighborhood, np


def main():
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument("--output", type=Path, required=True)
    args = parser.parse_args()
    collector.psutil.Process().cpu_affinity([1])
    collector.CPU = 1
    source = ROOT / "round18/certified_online01"
    if collector.read(source / "complete.json")["branches"] != 120:
        raise ValueError("Expected the complete four-arm common-prefix study")
    plans = [b for b in collector.read(source / "plan.json")["blocks"] if b["seed"] == 72319]
    if len(plans) != 10:
        raise ValueError("Expected all ten registered development days")
    args.output.mkdir(parents=True, exist_ok=False)
    collector.write(args.output / "plan.json", dict(seed=72319, parents=[b["case"] for b in plans],
                                                    cpu=[1], split_call_limit=100000,
                                                    source="round18/certified_online01 bound_only", learned_acquisition=False))
    started = perf_counter()
    reports = []
    for block in plans:
        case = block["case"]
        task = collector.FreightDevTask(case)
        path = source / f"{case}_72319/bound_only.json"
        row = collector.read(path)
        routes = tuple(map(tuple, row["routes"]))
        score = task.evaluate(routes, audit=True)
        if row["arm"] != "bound_only" or row["seed"] != 72319 or row["selected_s"] > 60 or (
            abs(score["net_benefit_U"] - row["U"]) > 1e-7
        ):
            raise ValueError("The fixed nonlearning terminal source differs")
        base, moves = neighborhood(routes)
        report = collector.collect(case, args.output / case, task, path, routes, score, base,
                                   np.asarray(moves, dtype=np.intp))
        reports.append(report)
        task.route.cache_clear()
    calls = sum(r["exact_calls"] for r in reports)
    if calls > 100000:
        raise ValueError("Registered full-neighborhood allowance exceeded")
    collector.write(args.output / "summary.json", dict(status="COMPLETE", cases=reports,
                                                        exact_split_calls=calls,
                                                        positive_edit_actions=sum(r["positive_moves"] for r in reports),
                                                        cases_with_positive_edit=sum(r["positive_moves"] > 0 for r in reports),
                                                        cpu=[1], elapsed_s=perf_counter() - started))


if __name__ == "__main__":
    main()
