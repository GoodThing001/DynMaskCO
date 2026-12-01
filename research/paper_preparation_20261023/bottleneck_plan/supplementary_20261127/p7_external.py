"""Compare the locked classical adaptation and ORDER_SPLIT on the external panel."""
import datetime as dt
import json
import os
from pathlib import Path
import sys
import time
from unittest.mock import patch

HERE = Path(__file__).resolve().parent
PROJECT = HERE.parents[1]


def read(path):
    return json.loads(path.read_text(encoding="utf8"))


def check(index):
    block = read(HERE/"external_panel.json")[index]
    rows = [read(HERE/f"{index}_{arm}.json") for arm in block["arms"]]
    first = rows[0]
    for row in rows:
        if row["initial_routes"] != first["initial_routes"] or row["initial_U"] != first["initial_U"]:
            raise ValueError("External comparison has unequal common initial states")
        if not row["endpoint"]["independently_audited"] or row["cpu"] != [block["core"]]:
            raise ValueError("Independent audit or single-core identity differs")
    (HERE/f"block_{index}.json").write_text(json.dumps(dict(index=index, paired=True, endpoints=4)), encoding="utf8")


def run(index, arm):
    block = read(HERE/"external_panel.json")[index]
    case, source, seed = block["case"], block["source"], block["seed"]
    if arm not in block["arms"] or sorted(os.sched_getaffinity(0)) != [block["core"]]:
        raise ValueError("Unregistered arm or CPU")
    deployed = PROJECT/"_maskco_unified_external_20261120"/("retail01" if source == "RWVRP" else "prospective01")
    sys.path.append(str(deployed))
    import external_common
    if arm in ("ORDER_SPLIT", "ORDER_SPLIT_D"):
        import jax
        if jax.default_backend() != "cpu":
            raise ValueError("CPU backend required")
        jax.config.update("jax_default_matmul_precision", "highest")
        row = external_common.endpoint(arm, case, seed, dict(training_only=False, seconds=60))
    else:
        _, _, access, core, _, _ = external_common.install("ALNS", read(deployed/"locked_method.json"), False)
        import timed_search
        import profit_search
        from run_dev72_clock import clock_type
        from p7_native import NativeOptions, configured_search, DECAYS

        started = time.perf_counter()
        native = NativeOptions() if arm == "ALNS_NATIVE" else None
        decision = read(HERE/"locked_alns.json")
        if decision["status"] != "LOCK_FOR_EXTERNAL_COMPARISON":
            raise ValueError("Classical development gate did not pass")
        selected = decision["selected"]
        search = configured_search(profit_search.alns_search, DECAYS[selected]) if native else profit_search.alns_search
        def configured(task, **kwargs):
            return search(task, remove_count=decision["remove_count"], **kwargs)
        setup_s = time.perf_counter()-started
        scope = access.Scope("p7-locked-external", frozenset([(0, "external_test", case)]),
                             frozenset(("initialize", "search")))
        with access.restricted_scope(scope):
            started = time.perf_counter()
            cpu_started = time.process_time()
            task = core.ProfitTask(case, fold=0, role="external_test")
            clock = clock_type(timed_search.SearchClock)(task, start=started, utc=dt.datetime.now(dt.timezone.utc), seconds=60)
            clock.candidate_source = arm
            from contextlib import ExitStack
            with ExitStack() as stack:
                stack.enter_context(patch.object(profit_search, "alns_search", configured))
                stack.enter_context(patch.object(timed_search, "SearchClock", lambda *a, **kw: clock))
                if native:
                    stack.enter_context(patch.object(profit_search, "insertion_options", native))
                result = timed_search.classical_search(task, "alns", seconds=max(.01, clock.deadline-time.perf_counter()),
                                                       iterations=1000000, seed=seed)
            if result["failure"] or not result["selected_incumbent_in_budget"]:
                raise ValueError(str(result["failure"]))
            final = clock.events[-1]
            audit = core.ProfitTask(case, fold=0, role="external_test").evaluate(final["routes"], audit=True)
            if final["elapsed_s"] > 60 or abs(audit["net_benefit_U"]-result["final"]["net_benefit_U"]) > 1e-6:
                raise ValueError("External classical endpoint or cutoff audit differs")
            row = dict(case=case, seed=seed, method=arm, status="AUDITED", U=audit["net_benefit_U"],
                       endpoint=audit, routes=final["routes"], initial_routes=clock.events[0]["routes"],
                       initial_U=clock.events[0]["score"]["net_benefit_U"], selected_s=final["elapsed_s"],
                       iterations=result["iterations"], timing=result["timing"], setup_s=setup_s,
                       cpu=list(os.sched_getaffinity(0)), cpu_s=time.process_time()-cpu_started,
                       native_insertion_calls=native.calls if native else 0,
                       native_insertion_route_requests=native.route_requests if native else 0,
                       decay=DECAYS[selected] if native else .98)
    row.update(source=source, arm=arm, budget_s=60)
    with (HERE/f"{index}_{arm}.json").open("x", encoding="utf8") as stream:
        json.dump(row, stream, allow_nan=False)
    print(f"{case} {seed} {arm} U={row['U']:.6f}", flush=True)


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
