"""Run faithful frozen ORDER_SPLIT and the fixed v2 candidate in one Linux block."""

import argparse
from functools import lru_cache
import json
import os
from pathlib import Path
import shutil
import sys
from time import perf_counter
from types import ModuleType

for name in ("OMP_NUM_THREADS", "OPENBLAS_NUM_THREADS", "MKL_NUM_THREADS"):
    os.environ[name] = "1"
os.environ["JAX_PLATFORMS"] = "cpu"
os.environ["CUDA_VISIBLE_DEVICES"] = ""

HERE = Path(__file__).resolve().parent
CHECKPOINT_METADATA_SHA = "ee7b83ba1deeb89bbb77b075d187a984c21b10d8a1e6e9c3bfde6effab0f726c"


def read(path):
    return json.loads(path.read_text(encoding="utf-8"))


def write(path, value):
    path.write_text(json.dumps(value, indent=2, allow_nan=False) + "\n", encoding="utf-8")


def runtime(project, output, inputs):
    cross = project / "_maskco_cross_dataset_20261119"
    sys.path.insert(0, str(cross))
    import compare as study
    sys.path.insert(0, str(study.REPEAT / study.EXT / "scripts/static_profit"))
    import profit_core as core
    core._v2_export_base = core.ProfitTask
    access, core, _, locked = study.setup("SLOT")
    from exported_task import install
    factory = install(core, access, inputs)
    source = HERE / "frozen_solver"
    native = output / "native"
    native.mkdir()
    for path in source.iterdir():
        if path.is_file():
            shutil.copyfile(path, native / path.name)
    sys.path.insert(0, str(source))
    import pool_search
    import block_split
    pool_search.HERE = block_split.HERE = native
    library = pool_search.library()
    block_split.library()
    import jax
    if jax.default_backend() != "cpu":
        raise ValueError("Faithful CPU comparison requires JAX CPU")
    jax.config.update("jax_default_matmul_precision", "highest")
    checkpoint = project / ("C-VRP_Cold-chainVehicleRoutingProblem/research/"
                            "fixed_adapt_repeat_20261022/repeat02/outputs/panel/training/f0_r0/checkpoint")
    plan = read(checkpoint.parent / "training_plan.json")
    tasks = [dict(case=case, fold=0, role="train") for case in plan["cases"]]
    warm = tasks[0]["case"]
    scope = access.Scope.from_dict(dict(
        schema="static-profit-scope-v1", status="ACTIVE_ACCESS_POLICY", scope_id="v2-frozen-v1-matched-development",
        operations=["initialize", "infer", "search", "warmup"],
        allowed=[dict(case=case, fold=0, role="development") for case in inputs["cases"]] + [tasks[0]],
        artifacts=[dict(kind="checkpoint", path=str(checkpoint / "checkpoint.json"),
                        sha256=CHECKPOINT_METADATA_SHA, tasks=tasks)]))
    before = perf_counter()
    with access.restricted_scope(scope):
        models, loads = locked.panel.load_models({"BASE": checkpoint}, warm, 0)
    return core, access, locked, pool_search, library, factory, scope, models["BASE"], dict(
        frozen_model_load_and_warm_s=perf_counter() - before, original_load_record=loads,
        checkpoint=str(checkpoint), jax_version=jax.__version__, jax_backend=jax.default_backend())


def v2_modules(factory, inputs):
    import numpy as np
    import psutil
    for folder in ("round01", "round02", "round03", "round04"):
        sys.path.insert(0, str(HERE / "v2" / folder))
    sys.path.insert(0, str(HERE / "v2"))
    from incremental_split import split
    from neural_preference import PreferenceModel
    from vector_features import prepare_features
    entries = {case: dict(source_delivery_day=row["day"], country=row["country"])
               for case, row in inputs["cases"].items()}

    def exact(task, order):
        value, routes = split(task, order)
        if tuple(node for route in routes for node in route) != tuple(order):
            raise ValueError("Economic Split changed candidate order")
        audited = task.evaluate(routes, audit=True)["net_benefit_U"]
        if abs(value - audited) > 1e-7:
            raise ValueError("Economic Split disagrees with independent full-solution audit")
        return dict(split_U=value, strict_U=audited, routes=routes, audit_error_U=abs(value - audited))

    admission = ModuleType("admission_dev")
    admission.FreightDevTask = factory
    admission.development_entries = lambda: entries
    sys.modules["admission_dev"] = admission
    neighborhood = ModuleType("neighborhood_opportunity")
    for name, value in dict(DATA=HERE, HERE=HERE / "v2/round03", ROUND02=HERE / "v2/round02",
                            TOLERANCE=1e-7, FreightDevTask=factory, PreferenceModel=PreferenceModel,
                            development_entries=lambda: entries, exact=exact, np=np, psutil=psutil,
                            read_json=read, prepare_features=prepare_features).items():
        setattr(neighborhood, name, value)
    sys.modules["neighborhood_opportunity"] = neighborhood
    import staged
    return staged, PreferenceModel


def v2_solve(staged, task_factory, model, case, initial_u, seed, seconds, first_seconds, refine=True):
    staged.SEED = seed
    # Model and machine-code readiness have already been established. Instance,
    # insertion arrays and initial audit use the same end-to-end solve clock as v1.
    started = perf_counter()
    task = task_factory(case)
    initial = task.initial()
    audit = task.evaluate(initial, audit=True)
    if abs(audit["net_benefit_U"] - initial_u) > 1e-6:
        raise ValueError("V2 changed the common initial economic value")
    insertion = staged.jit_alns.JitOptions(task)
    configured = staged.jit_alns.configured_search(staged.jit_alns.profit_search.alns_search, .995)
    phase_one = staged.alns_phase(task, initial, insertion, configured, started + first_seconds, started)
    selected = dict(routes=initial, U=initial_u, global_elapsed_s=0.0)
    if phase_one["history"]:
        last = phase_one["history"][-1]
        selected = dict(routes=last["routes"], U=last["score"]["net_benefit_U"],
                        global_elapsed_s=last["global_elapsed_s"])
    if selected["global_elapsed_s"] > first_seconds:
        raise ValueError("V2 accepted a late ALNS handoff")
    handoff = selected
    phase_two = (staged.refine(task, handoff["routes"], handoff["U"], model, "hybrid", started, started + seconds)
                 if refine else None)
    if phase_two and phase_two["history"]:
        selected = phase_two["history"][-1]
    fresh = task_factory(case)
    final = fresh.evaluate(selected["routes"], audit=True)
    if selected["global_elapsed_s"] > seconds or abs(final["net_benefit_U"] - selected["U"]) > 1e-6:
        raise ValueError("V2 final audit or acceptance deadline differs")
    return dict(method="v2_fixed45_hybrid224" if refine else "alns60", case=case, seed=seed, U=selected["U"], routes=selected["routes"],
                initial_routes=initial, initial_U=initial_u, endpoint=final, selected_s=selected["global_elapsed_s"],
                handoff=handoff, phase_one=phase_one, phase_two=phase_two)


def qualify_jit(staged, task):
    from unittest.mock import patch
    import numpy as np
    search = staged.jit_alns.profit_search
    initial = task.initial()
    options = staged.jit_alns.JitOptions(task)
    original = search.insertion_options
    routes_checked = 0
    maximum_route_error = maximum_gain_error = 0.0
    for route in initial:
        for candidate in (route, route[::-1]):
            strict = task.route(candidate)
            estimate = staged.jit_alns._route_value(options.nodes, options.distances, options.params,
                                                    np.asarray(candidate, dtype=np.int32), len(candidate))
            if np.isfinite(estimate) != strict.feasible:
                raise ValueError("Linux JIT route feasibility differs from strict model")
            if strict.feasible:
                maximum_route_error = max(maximum_route_error, abs(estimate - strict.net_benefit))
            routes_checked += 1
    insertion_sets = 0
    repair_audits = 0
    for seed in (72335, 72336):
        removed = tuple(map(int, np.random.default_rng(seed).choice(np.arange(1, 101), 10, replace=False)))
        partial = search.remove_customers(initial, removed)
        for customer in removed:
            expected = original(task, partial, customer)
            actual = options(task, partial, customer)
            if [v[1:] for v in expected] != [v[1:] for v in actual]:
                raise ValueError("Linux JIT changed feasible insertions or strict tie order")
            maximum_gain_error = max(maximum_gain_error,
                                     max((abs(a[0] - b[0]) for a, b in zip(expected, actual)), default=0.0))
            insertion_sets += 1
        for regret in (False, True):
            expected = search.repair(task, partial, removed, regret=regret)
            with patch.object(search, "insertion_options", options):
                actual = search.repair(task, partial, removed, regret=regret)
            if expected != actual:
                raise ValueError("Linux JIT changed the complete strict repair")
            task.evaluate(actual, audit=True)
            repair_audits += 1
    if max(maximum_route_error, maximum_gain_error) > 1e-6:
        raise ValueError("Linux JIT route or insertion arithmetic differs")
    return dict(route_orders_checked=routes_checked, insertion_sets_checked=insertion_sets,
                full_repair_audits=repair_audits, maximum_route_error_U=maximum_route_error,
                maximum_insertion_gain_error_U=maximum_gain_error)


def qualify_native_split(task):
    import block_split
    import pool_search
    from incremental_split import split
    fn = block_split.library()
    base = tuple(node for route in task.initial() for node in route)
    orders = (base, base[1:4] + base[:1] + base[4:], base[:5][::-1] + base[5:])
    results = []
    for order in orders:
        value, routes, requests = block_split.split(fn, pool_search.inputs(task), order)
        expected, _ = split(task, order)
        audit = task.evaluate(routes, audit=True)
        error = max(abs(value - expected), abs(value - audit["net_benefit_U"]))
        if tuple(node for route in routes for node in route) != order or error > 1e-6:
            raise ValueError("Frozen native Split differs from exact strict economic partition")
        results.append(dict(native_U=value, independent_U=audit["net_benefit_U"],
                            incremental_U=expected, maximum_error_U=error, route_requests=requests))
    return dict(status="PASS", exact_orders=len(results), results=results)


def main():
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument("--project", type=Path, default=Path("/home/hzeng/project/MASKCO-Main"))
    parser.add_argument("--case", required=True)
    parser.add_argument("--seed", type=int, default=72319)
    parser.add_argument("--cpu", type=int, required=True)
    parser.add_argument("--block-index", type=int, default=0)
    parser.add_argument("--smoke", action="store_true")
    parser.add_argument("--output", type=Path, required=True)
    args = parser.parse_args()
    os.sched_setaffinity(0, {args.cpu})
    inputs = read(HERE / "development_inputs.json")
    if args.case not in inputs["cases"]:
        parser.error("case is outside the ten admitted development days")
    # This imports no optional kernel until the explicit complete worker starts.
    import numba
    import numpy as np
    args.output.mkdir(parents=True, exist_ok=False)
    before = perf_counter()
    core, access, locked, pool, library, factory, scope, predictor, load = runtime(args.project, args.output, inputs)
    staged, preference = v2_modules(factory, inputs)
    row = inputs["cases"][args.case]
    fold = next(f for f in read(HERE / "models/folds.json")["folds"] if f["held_out_day"] == row["day"])
    if fold["held_out_geometry"] != row["geometry"] or row["day"] in fold["training_freight_days"]:
        raise ValueError("V2 model must exclude the compared day and geometry")
    model = preference.load(HERE / "models" / row["day"] / "raw_gap.npz")
    with access.restricted_scope(scope):
        task = factory(args.case)
        initial = task.initial()
        initial_audit = task.evaluate(initial, audit=True)
        if initial != tuple(map(tuple, row["initial_routes"])) or abs(
            initial_audit["net_benefit_U"] - row["initial_audit"]["net_benefit_U"]
        ) > 1e-6:
            raise ValueError("Exported initial changed under the original Linux evaluator")
        checked_routes = pool.audit_kernel(library, task)
        staged.jit_alns.load_pinned_alns()
        jit_qualification = qualify_jit(staged, task)
        write(args.output / "jit_qualification.json", jit_qualification)
        write(args.output / "native_split_qualification.json", qualify_native_split(task))
    seconds, first = (4.0, 2.0) if args.smoke else (60.0, 45.0)
    arms = ["v1", "v2", "alns60"]
    np.random.default_rng(72336 + args.block_index).shuffle(arms)
    write(args.output / "plan.json", dict(case=args.case, seed=args.seed, cpu=[args.cpu], seconds=seconds,
                                          first_seconds=first, smoke=args.smoke, arms=arms, block_index=args.block_index,
                                          initial_routes=initial, initial_audit=initial_audit,
                                          setup_s=perf_counter() - before, original_native_route_checks=checked_routes,
                                          numba_version=numba.__version__, **load))
    results = {}
    for arm in arms:
        with access.restricted_scope(scope):
            result = (pool.solve(library, core, locked, predictor, args.case, "development", args.seed,
                                 "ORDER_SPLIT", seconds) if arm == "v1" else
                      v2_solve(staged, factory, model, args.case, initial_audit["net_benefit_U"],
                               args.seed, seconds, seconds if arm == "alns60" else first, refine=arm != "alns60"))
            if tuple(map(tuple, result["initial_routes"])) != initial or abs(
                result["initial_U"] - initial_audit["net_benefit_U"]
            ) > 1e-6 or result["selected_s"] > seconds:
                raise ValueError("Matched initial or budget changed")
            final = factory(args.case).evaluate(result["routes"], audit=True)
            if abs(final["net_benefit_U"] - result["U"]) > 1e-6:
                raise ValueError("Fresh independent terminal audit disagrees")
        result.update(matched_cpu=list(os.sched_getaffinity(0)), matched_seconds=seconds,
                      matched_initial_audit=initial_audit, fresh_terminal_audit=final)
        results[arm] = result
        write(args.output / f"{arm}.json", result)
        print(arm, args.case, result["U"], flush=True)
    write(args.output / "complete.json", dict(status="COMPLETE", endpoints=3,
                                              v2_minus_v1_U=results["v2"]["U"] - results["v1"]["U"],
                                              v2_minus_alns_U=results["v2"]["U"] - results["alns60"]["U"]))


if __name__ == "__main__":
    main()
