"""Check incremental Split on the twelve previously evaluated P10 initial orders."""

import argparse
import ast
from functools import lru_cache
import inspect
import json
import math
from pathlib import Path
import textwrap

from check_incremental_split import ProfitTask, check_arcs, summarize, time_pair
from publication_model_v1_strict import PublicationModel, load_config

import psutil

HERE = Path(__file__).resolve().parent
ROOT = HERE.parents[2]
STUDY = ROOT / "research/paper_preparation_20261023/bottleneck_plan/supplementary_20261127/sized_native01r1"
SIZES = (50, 100, 200, 500)


def read(path):
    return json.loads(path.read_text(encoding="utf-8"))


def load_size_adapter():
    # Load the original evaluator factory and its helpers without the Linux-only
    # resource, neural, or timed-search dependencies of the historical runner.
    source = STUDY / "sized_solver.py"
    parsed = ast.parse(source.read_text(encoding="utf-8"), filename=str(source))
    keep = ("replaced", "clone", "task_factory")
    portable = ast.Module(body=[item for item in parsed.body if isinstance(item, ast.FunctionDef)
                                and item.name in keep], type_ignores=[])
    namespace = dict(HERE=STUDY, inspect=inspect, textwrap=textwrap, lru_cache=lru_cache, math=math)
    exec(compile(portable, str(source), "exec"), namespace)
    return namespace["task_factory"]


class KnownP10Prototype(ProfitTask):
    def __init__(self, record):
        self.c, self.fold, self.role = load_config(), 0, "external_test"
        self.condition = dict(profile="main_Product1", minimum_quality=.8, value_multiplier=1)
        nodes = record["nodes"]
        self.ins = dict(name=record["case"], nodes=nodes,
                        distance=[[math.dist(a[1:3], b[1:3]) for b in nodes] for a in nodes])
        self.model = PublicationModel(self.ins, self.c)
        self.route = lru_cache(maxsize=30000)(self.model.route)


def benchmark():
    instances = read(STUDY / "instances.json")
    cases = {index: instance for index, instance in enumerate(instances) if instance["panel"] == "P10"}
    protos = {record["case"]: record for record in cases.values() if record["N"] == 100}
    if len(protos) != 3 or len(cases) != 12 or {record["N"] for record in cases.values()} != set(SIZES):
        raise ValueError("Archived P10 scale panel differs")
    adapter = load_size_adapter()
    reports = []
    for block, placement in enumerate(read(STUDY / "panel.json")):
        if placement["instance"] not in cases or placement["replicate"] != 0:
            continue
        record = cases[placement["instance"]]
        case = record["case"]
        endpoint_file = STUDY / "outputs" / f"{block}_ORDER_SPLIT_D.json"
        endpoint = read(endpoint_file)
        if endpoint["case"] != case or endpoint["N"] != record["N"] or endpoint["instance"] != placement["instance"]:
            raise ValueError("Archived P10 common initial identity differs")
        prototype = KnownP10Prototype(protos[case])

        def original(requested, *, fold, role):
            if requested != case or fold != prototype.fold or role != prototype.role:
                raise ValueError("P10 evaluator requested a different exposed case")
            return prototype

        factory, _ = adapter(None, original, record)
        task = factory(case, fold=0, role="external_test")
        routes = tuple(tuple(route) for route in endpoint["initial_routes"])
        initial = task.evaluate(routes, audit=True)
        if abs(initial["net_benefit_U"] - endpoint["initial_U"]) > 1e-6:
            raise ValueError("Archived P10 common initial objective differs")
        order = tuple(customer for route in routes for customer in route)
        task.route.cache_clear()
        arcs, reasons, arc_error = check_arcs(task, order)
        timings, endpoint_error = time_pair(task, order, reverse=bool(len(reports) % 2))
        reports.append(dict(case=case, N=record["N"], order=order,
                            initial_endpoint_file=endpoint_file.relative_to(ROOT).as_posix(),
                            initial_U=initial["net_benefit_U"], arc_checks=arcs, arc_reasons=reasons,
                            max_arc_abs_error_U=arc_error, max_endpoint_abs_error_U=endpoint_error,
                            cold_cache_wall_s=timings))
        task.route.cache_clear()
        prototype.route.cache_clear()
        print(f"{case}, {record['N']} customers: {arcs} strict arcs, same cuts", flush=True)
    return reports


def main():
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument("--output", type=Path, required=True)
    args = parser.parse_args()
    if args.output.exists():
        parser.error("choose a new report file")
    psutil.Process().cpu_affinity([7])
    reports = benchmark()
    summary = {
        "status": "PASS",
        "scope": "already exposed P10 archived common initial schedules, first paired replicate only",
        "logical_cpus": psutil.Process().cpu_affinity(),
        "timing": "Wall clock per exact Split call with cold reference route cache.",
        "overall": summarize(reports),
        "by_N": {n: summarize([row for row in reports if row["N"] == n]) for n in SIZES},
        "samples": reports,
    }
    args.output.write_text(json.dumps(summary, indent=2, allow_nan=False) + "\n", encoding="utf-8")
    print(json.dumps(summary["overall"], indent=2))


if __name__ == "__main__":
    main()
