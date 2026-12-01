"""Solve and reprice the registered cold-chain scenario panel."""
import datetime as dt
from functools import lru_cache
import json
import os
from pathlib import Path
import sys
import time
from unittest.mock import patch

from p6_admission import SCENARIOS, make_model

HERE = Path(__file__).resolve().parent
PROJECT = HERE.parents[1]
ARMS = ("ORDER_SPLIT", "ORDER_SPLIT_D", "ALNS_NATIVE")


def read(path):
    return json.loads(path.read_text(encoding="utf8"))


def scenario_factory(original, condition):
    def factory(*args, **kwargs):
        task = original(*args, **kwargs)
        task.model = make_model(task.ins, task.c, condition, type(task.model))
        task.c = task.model.c
        task.condition = dict(scenario=condition[0], profile=condition[1],
                              minimum_quality=condition[2], value_multiplier=condition[3])
        task.route = lru_cache(maxsize=30000)(task.model.route)
        return task
    return factory


def classical(core, case, seed, native, search, remove_count):
    import timed_search
    import profit_search
    from run_dev72_clock import clock_type

    def configured(task, **kwargs):
        return search(task, remove_count=remove_count, **kwargs)
    start = time.perf_counter()
    task = core.ProfitTask(case, fold=0, role="external_test")
    clock = clock_type(timed_search.SearchClock)(task, start=start, utc=dt.datetime.now(dt.timezone.utc), seconds=60)
    clock.candidate_source = "ALNS_NATIVE"
    native.calls = native.route_requests = 0
    with patch.object(profit_search, "alns_search", configured), \
            patch.object(profit_search, "insertion_options", native), \
            patch.object(timed_search, "SearchClock", lambda *a, **kw: clock):
        result = timed_search.classical_search(task, "alns", seconds=max(.01, clock.deadline-time.perf_counter()),
                                               iterations=1000000, seed=seed)
    if result["failure"] or not result["selected_incumbent_in_budget"]:
        raise ValueError(str(result["failure"]))
    final = clock.events[-1]
    audit = core.ProfitTask(case, fold=0, role="external_test").evaluate(final["routes"], audit=True)
    if final["elapsed_s"] > 60 or abs(audit["net_benefit_U"]-result["final"]["net_benefit_U"]) > 1e-6:
        raise ValueError("Scenario endpoint or cutoff audit mismatch")
    return dict(case=case, seed=seed, method="ALNS_NATIVE", status="AUDITED", U=audit["net_benefit_U"],
                endpoint=audit, routes=final["routes"], initial_routes=clock.events[0]["routes"],
                initial_U=clock.events[0]["score"]["net_benefit_U"], selected_s=final["elapsed_s"],
                iterations=result["iterations"], timing=result["timing"],
                native_insertion_calls=native.calls, native_insertion_route_requests=native.route_requests)


def run(index, arm):
    block = read(HERE/"scenario_panel.json")[index]
    case, source, seed = block["case"], block["source"], block["seed"]
    if arm not in ARMS or sorted(os.sched_getaffinity(0)) != [block["core"]]:
        raise ValueError("Unregistered scenario arm or CPU")
    deployed = PROJECT/"_maskco_unified_external_20261120"/("retail01" if source == "RWVRP" else "prospective01")
    sys.path.append(str(deployed))
    import external_common
    import pool_search
    key = "ALNS" if arm == "ALNS_NATIVE" else "ORDER_SPLIT"
    _, _, access, core, _, locked = external_common.install(key, read(deployed/"locked_method.json"), False)
    original = core.ProfitTask
    artifacts = []
    allowed = [dict(case=case, fold=0, role="external_test")]
    weight = read(HERE.parent/"p8_fixed_state.json")["weights"]["f0_r0"]
    if arm == "ORDER_SPLIT":
        path = Path(weight["remote_directory"])
        train = [dict(case=c, fold=0, role="train") for c in read(path.parent/"training_plan.json")["cases"]]
        allowed.append(train[0])
        artifacts.append(dict(kind="checkpoint", path=str(path/"checkpoint.json"),
                              sha256=weight["metadata_sha256"], tasks=train))
    scope = access.Scope.from_dict(dict(schema="static-profit-scope-v1", status="ACTIVE_ACCESS_POLICY",
        scope_id="p6-extended-scenarios", operations=["initialize", "search", "infer", "warmup"],
        allowed=allowed, artifacts=artifacts))
    with access.restricted_scope(scope):
        setup = time.perf_counter()
        model = native = search = kernel = None
        if arm == "ALNS_NATIVE":
            import profit_search
            from p7_native import NativeOptions, configured_search, DECAYS
            decision = read(HERE/"locked_alns.json")
            if decision["status"] != "LOCK_FOR_EXTERNAL_COMPARISON":
                raise ValueError("Classical baseline must be locked on training data")
            native = NativeOptions()
            search = configured_search(profit_search.alns_search, DECAYS[decision["selected"]])
        else:
            import jax
            from block_split import library as split_library
            if jax.default_backend() != "cpu":
                raise ValueError("CPU backend required")
            jax.config.update("jax_default_matmul_precision", "highest")
            kernel = pool_search.library()
            split_library()
            if arm == "ORDER_SPLIT":
                model = locked.panel.load_models({"BASE": path}, train[0]["case"], 0)[0]["BASE"]
        setup_s = time.perf_counter()-setup
        rotation = (index+ARMS.index(arm)) % len(SCENARIOS)
        conditions = SCENARIOS[rotation:]+SCENARIOS[:rotation]
        for condition in conditions:
            scenario = condition[0]
            factory = scenario_factory(original, condition)
            with patch.object(core, "ProfitTask", factory):
                if native is None:
                    row = pool_search.solve(kernel, core, locked, model, case, "external_test", seed, arm, 60)
                else:
                    row = classical(core, case, seed, native, search, decision["remove_count"])
            row.update(source=source, scenario=scenario, scenario_parameters=condition, arm=arm,
                       budget_s=60, core=list(os.sched_getaffinity(0)), setup_s=setup_s)
            with (HERE/f"{index}_{scenario}_{arm}.json").open("x", encoding="utf8") as stream:
                json.dump(row, stream, allow_nan=False)
            print(f"{case} {seed} {scenario} {arm} U={row['U']:.6f}", flush=True)
        base_routes = tuple(tuple(r) for r in read(HERE/f"{index}_base_{arm}.json")["routes"])
        repriced = []
        for condition in SCENARIOS[1:]:
            task = scenario_factory(original, condition)(case, fold=0, role="external_test")
            feasible = all(task.route(route).feasible for route in base_routes)
            old = task.evaluate(base_routes, audit=True) if feasible else None
            new = read(HERE/f"{index}_{condition[0]}_{arm}.json")
            repriced.append(dict(case=case, source=source, seed=seed, arm=arm, scenario=condition[0],
                                 old_feasible=feasible, old_U=old["net_benefit_U"] if old else None,
                                 new_U=new["U"], replanning_U=new["U"]-old["net_benefit_U"] if old else None,
                                 old_endpoint=old, new_endpoint=new["endpoint"]))
        with (HERE/f"reprice_{index}_{arm}.json").open("x", encoding="utf8") as stream:
            json.dump(repriced, stream, allow_nan=False)


def check(index):
    block = read(HERE/"scenario_panel.json")[index]
    for condition in SCENARIOS:
        rows = [read(HERE/f"{index}_{condition[0]}_{arm}.json") for arm in ARMS]
        first = rows[0]
        for row in rows:
            if (row["initial_routes"] != first["initial_routes"] or row["initial_U"] != first["initial_U"] or
                    row["core"] != [block["core"]] or not row["endpoint"]["independently_audited"]):
                raise ValueError("Scenario initial state, affinity or audit mismatch")
    (HERE/f"block_{index}.json").write_text(json.dumps(dict(index=index, paired=True, endpoints=27)), encoding="utf8")


if __name__ == "__main__":
    if sys.argv[1] == "stage":
        from p8_wall import stage as stage_solver
        from p7_native import stage as stage_classical
        stage_solver()
        stage_classical()
    elif sys.argv[1] == "check":
        check(int(sys.argv[2]))
    else:
        run(int(sys.argv[1]), sys.argv[2])
