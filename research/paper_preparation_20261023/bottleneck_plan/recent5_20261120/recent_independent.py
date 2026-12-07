"""Audit the six-method comparison by reconstructing directed schedules locally."""
import argparse
import json
import math
from functools import lru_cache
from pathlib import Path
import sys

HERE = Path(__file__).resolve().parent
EXT = HERE.parents[3] / "C-VRP_Cold-chainVehicleRoutingProblem"
PREVIOUS = HERE.parent / "maskco_perishable_external_20261119"
RESULTS = HERE / "results/benchmark01"
METHODS = {"ORDER_SPLIT", "PyVRP", "RRNCO", "MVMoE", "RouteFinder", "CaDA"}
SEEDS = {33001, 33002, 33003}
TOLERANCE = 1e-6

sys.path.insert(0, str(EXT / "tools"))
from preflight_publication_model_v1 import independent_audit, nearest_neighbour_witness
from publication_model_v1_strict import PublicationModel, load_config


def read(path):
    return json.loads(path.read_text(encoding="utf-8"))


def require(condition, message):
    if not condition:
        raise ValueError(message)


def finite(value):
    return type(value) in (float, int) and math.isfinite(value)


def difference(observed, expected, field):
    require(finite(observed), f"Invalid {field}: {observed}")
    delta = abs(observed - expected)
    require(delta <= TOLERANCE, f"{field}: reported {observed}, recomputed {expected}")
    return delta


def original_panel():
    inputs, references = {}, {}
    for subdir, name, count in (("reserved_validation", "reserve02", 27),
                                ("xtw_low_overlap", "xtwsupp01", 3)):
        folder = PREVIOUS / subdir
        plan = read(folder / (name + ".json"))
        audit = read(folder / "results" / name / "independent_audit.json")
        data = read(folder / "heldout_sources.json")
        cases = set(data["cases"])
        require(len(cases) == count and not cases.intersection(inputs), "Archive case roster")
        require(plan["seconds"] == 60 and audit["status"] == "PASS" and
                audit["endpoints"] == count * 3 * 13, f"Incomplete archived panel {name}")
        for case in cases:
            inputs[case] = folder / data["derived_instances"][case]["file"]
        pairs = set()
        for i, block in enumerate(plan["blocks"]):
            key = (block["case"], block["seed"])
            require(key not in pairs and "ORDER_SPLIT" in block["arms"], f"Archive block {key}")
            pairs.add(key)
            references[key] = folder / "results" / name / "out" / f"{i}_ORDER_SPLIT.cell.json"
        require(pairs == {(c, s) for c in cases for s in SEEDS}, f"Archive pairing {name}")
    return inputs, references


@lru_cache(maxsize=30)
def original_model(path, case):
    data = read(path)
    rows = data["nodes"]
    require(data["case"] == case and [r[0] for r in rows] == list(range(101)), f"Case {case}")
    ins = dict(name=case, nodes=rows,
               distance=[[math.dist(a[1:3], b[1:3]) for b in rows] for a in rows])
    model = PublicationModel(ins, load_config(), "main_Product1", .8)
    initial = nearest_neighbour_witness(model, True)
    return model, [list(r.route) for r in initial], independent_audit(model, initial, True)


def checked_budget(r):
    clocks = [m["budget_s"] for m in (r, r.get("timing", {})) if "budget_s" in m]
    require(clocks and all(t == 60 for t in clocks), f"Expected 60 s, got {clocks}")
    t = r["selected_s"]
    require(finite(t) and 0 <= t <= 60, f"Out-of-budget incumbent at {t} s")


def reference(key, path, initial_routes, initial_u):
    hist = read(path)
    require((hist["case"], hist["seed"], hist["method"]) == (*key, "ORDER_SPLIT") and
            hist["status"] == "AUDITED" and hist["role"] == "external_test" and
            hist["initial_routes"] == initial_routes, f"Archived initializer {key}")
    checked_budget(hist)
    difference(hist["initial_U"], initial_u, "archived initial_U")


def replay(r, key, method, model, initial_routes, initial_u):
    require((r["case"], r["seed"], r["method"]) == (*key, method), "Receipt identity")
    require(r["status"] == "AUDITED" and r["role"] == "external_test", "Receipt status/role")
    checked_budget(r)
    require(len(r["cpu"]) == 1 and type(r["cpu"][0]) is int, "Single-core receipt")
    require(r["initial_routes"] == initial_routes, "Initial fleet differs from frozen initializer")
    initial_error = difference(r["initial_U"], initial_u, "initial_U")
    routes = r["routes"]
    visits = [i for route in routes for i in route]
    require(1 <= len(routes) <= 100 and all(routes) and all(type(i) is int for i in visits)
            and sorted(visits) == list(range(1, 101)), "Fleet coverage differs from 100 clients")
    scores = model.solution(routes)
    u = independent_audit(model, scores, True)
    error = difference(r["U"], u, "U")
    require(u >= initial_u - TOLERANCE, "Incumbent below common start")
    endpoint = r["endpoint"]
    require(endpoint["independently_audited"] is True and endpoint["used_vehicles"] == len(routes),
            "Endpoint audit/vehicle count")
    expected = {
        "net_benefit_U": u,
        "equivalent_loss_cost_U": model.price * sum(n[3] for n in model.ins["nodes"]) - u,
        "distance_km": math.fsum(v.distance for v in scores),
        "quality_loss_value_U": math.fsum(v.quality_loss_value for v in scores),
        "refrigeration_cost_U": math.fsum(v.refrigeration_cost for v in scores),
        "minimum_quality": min(v.min_quality for v in scores),
    }
    for field, value in expected.items():
        difference(endpoint[field], value, field)
    return len(routes), error, initial_error


def audit(report):
    require(__debug__, "Run Python without -O: the independent schedule checker uses assertions")
    matrix = read(HERE / "matrix.json")
    inputs, references = original_panel()
    blocks = matrix["blocks"]
    pairs = {(b["case"], b["seed"]) for b in blocks}
    require(matrix["seconds"] == 60 and len(blocks) == 90 and pairs == set(references),
            "Matrix differs from the 90 frozen 60-second case/seed pairs")
    for b in blocks:
        require(len(b["methods"]) == 6 and set(b["methods"]) == METHODS, "Six methods per pair")
    files = {f"{i}_{m}.json" for i, b in enumerate(blocks) for m in b["methods"]}
    received = {p.name for p in (RESULTS / "out").glob("*.json")}
    report.update(received=len(received), missing=sorted(files - received), unexpected=sorted(received - files))
    require(not report["unexpected"], f"Unexpected endpoint files: {len(report['unexpected'])}")
    if report["missing"]:
        raise FileNotFoundError(f"Missing {len(report['missing'])}/540 official endpoints")
    state = read(RESULTS / "status.json")
    if not state.get("end") or state["failed"] or state["active"] or \
            (state["complete"], state["total"], state["cells"], state["total_cells"]) != (90, 90, 540, 540):
        raise FileNotFoundError("Missing complete 90-block / 540-cell controller receipt")
    for i, b in enumerate(blocks):
        key = b["case"], b["seed"]
        common = original_model(inputs[key[0]], key[0])
        reference(key, references[key], *common[1:])
        cores = set()
        for method in b["methods"]:
            name = f"{i}_{method}.json"
            r = read(RESULTS / "out" / name)
            try:
                nr, err, init_err = replay(r, key, method, *common)
            except (AssertionError, KeyError, TypeError, ValueError) as exc:
                raise ValueError(f"{name} {key}: {type(exc).__name__} {exc}") from exc
            cores.add(r["cpu"][0])
            report["routes"] += nr
            report["endpoints"] += 1
            report["maximum_absolute_U_error"] = max(report["maximum_absolute_U_error"], err)
            report["maximum_initial_U_error"] = max(report["maximum_initial_U_error"], init_err)
        require(len(cores) == 1, f"Methods did not share one core in {key}")
        report["blocks"] += 1
    require(report["endpoints"] == 540 and report["blocks"] == 90, "Incomplete audit")
    report.update(status="PASS", cases=len(inputs))


def main(historical):
    if historical:
        require(__debug__, "Run with assertions enabled")
        inputs, refs = original_panel()
        key, path = next(iter(refs.items()))
        common = original_model(inputs[key[0]], key[0])
        reference(key, path, *common[1:])
        nr, err, init_err = replay(read(path), key, "ORDER_SPLIT", *common)
        print(json.dumps(dict(status="HISTORICAL_DECODER_CHECK", case=key[0], seed=key[1],
                              routes=nr, error_U=err, initial_error_U=init_err, formal_endpoints=0)))
        return 0
    report = dict(status="NOT_COMPLETE", expected_endpoints=540, endpoints=0, blocks=0, routes=0,
                  maximum_absolute_U_error=0., maximum_initial_U_error=0.)
    try:
        audit(report)
    except FileNotFoundError as exc:
        report.update(status="NOT_COMPLETE", reason=str(exc))
    except (AssertionError, KeyError, TypeError, ValueError) as exc:
        report.update(status="FAIL", reason=f"{type(exc).__name__} {exc}")
    if not report["endpoints"]:
        report.update(maximum_absolute_U_error=None, maximum_initial_U_error=None)
    RESULTS.mkdir(parents=True, exist_ok=True)
    (RESULTS / "independent_audit.json").write_text(json.dumps(report, indent=2), encoding="utf-8")
    print(json.dumps({k: v for k, v in report.items() if k not in ("missing", "unexpected")}))
    return 0 if report["status"] == "PASS" else 1


if __name__ == "__main__":
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument("--check-historical", action="store_true", help="decode one archived route set")
    sys.exit(main(parser.parse_args().check_historical))
