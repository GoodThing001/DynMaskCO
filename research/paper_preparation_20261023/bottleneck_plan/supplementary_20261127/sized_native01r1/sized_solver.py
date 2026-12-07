"""Run the frozen repair/Split controller on registered original-customer subsets."""
from contextlib import ExitStack
import datetime as dt
from functools import lru_cache
import inspect
import json
import math
import os
from pathlib import Path
import re
import resource
import shutil
import subprocess
import sys
import textwrap
import time
from unittest.mock import patch

import numpy as np

HERE = Path(__file__).resolve().parent
PROJECT = HERE.parents[1]


def read(path):
    return json.loads(path.read_text(encoding="utf8"))


def replaced(code, edits):
    for old, new in edits:
        if old not in code:
            raise ValueError("Missing dimensional substitution: "+old)
        code = code.replace(old, new)
    return code


def clone(function, edits, extra=None):
    namespace = dict(function.__globals__)
    namespace.update(extra or {})
    code = replaced(textwrap.dedent(inspect.getsource(function)), edits)
    exec(compile(code, str(HERE / "sized_functions.py"), "exec"), namespace)
    return namespace[function.__name__]


def stage():
    source = PROJECT / "_maskco_unified_external_20261120/prospective01"
    from p7_native import EXPORT
    for n in (10, 50, 100, 200, 500):
        folder = HERE / f"n{n}"
        folder.mkdir()
        for name in ("block_split.py", "split_order.cpp", "calibration.py", "calibrated.json"):
            shutil.copyfile(source / name, folder / name)
        native = (source / "masked_repair.cpp").read_text()
        native = replaced(native, [("constexpr int customers = 100;", f"constexpr int customers = {n};")])
        native = re.sub(r"\b101\b", "(customers + 1)", native)
        (folder / "masked_repair.cpp").write_text(native, encoding="utf8")
        (folder / "classical_insertion.cpp").write_text(native+EXPORT, encoding="utf8")
        for name in ("masked_repair", "split_order", "classical_insertion"):
            subprocess.run(["g++", "-O3", "-std=c++17", "-fPIC", "-shared", str(folder/f"{name}.cpp"),
                            "-o", str(folder/f"{name}.so")], check=True)
        solver = replaced((source / "pool_search.py").read_text(), [
            ('OLD = HERE.parents[1] / "_maskco_cross_dataset_20261119"',
             f'OLD = Path({str(PROJECT / "_maskco_cross_dataset_20261119")!r})'),
            ("np.full(201,", f"np.full({2*n+1},"),
            ("np.arange(1,101", f"np.arange(1,{n+1}"),
            ("size=40,", f"size={min(40,n)},"),
            ("40-len(hidden)", f"{min(40,n)}-len(hidden)"),
            ("rng.integers(1,22)", f"rng.integers(1,{min(n,21)+1})")])
        (folder / "pool_search.py").write_text(solver, encoding="utf8")
        classical = (HERE / "p7_native.py").read_text().replace("np.full(201,", f"np.full({2*n+1},").replace("np.empty(201,", f"np.empty({2*n+1},")
        classical = replaced(classical, [("        check_time(deadline)\n        if self.task is not task:",
            "        check_time(deadline)\n        if not routes:\n"
            "            single = task.route((customer,))\n"
            "            return [(single.net_benefit, 0, 0, (customer,))] if single.feasible else []\n"
            "        if self.task is not task:")])
        (folder / "p7_native.py").write_text(classical, encoding="utf8")


def task_factory(core, original, record):
    import publication_model_v1 as base_model
    import publication_model_v1_strict as strict_model
    import preflight_publication_model_v1 as preflight
    n = record["N"]
    route = clone(base_model.PublicationModel.route, [("i > 100", "i >= len(self.ins['nodes'])")])
    solution = clone(base_model.PublicationModel.solution, [("len(routes) > 100", "len(routes) >= len(self.ins['nodes'])"),
                     ("range(1, 101)", "range(1, len(self.ins['nodes']))")])
    sized_base = type("SizedPublicationModel", (base_model.PublicationModel,), dict(route=route, solution=solution))
    namespace = dict(vars(strict_model))
    namespace["OriginalPublicationModel"] = sized_base
    exec(inspect.getsource(strict_model.PublicationModel), namespace)
    model_type = namespace["PublicationModel"]
    independent = clone(preflight.independent_audit, [("range(1, 101)", "range(1, len(rows))")])
    witness = clone(preflight.nearest_neighbour_witness, [("range(1, 101)", "range(1, len(model.ins['nodes']))")])
    prototype = original(record["case"], fold=0, role="external_test")
    evaluate = clone(prototype.evaluate.__func__, [("len(routes) > 100", f"len(routes) > {n}"),
                     ("range(1,101)", f"range(1,{n+1})")], dict(independent_audit=independent))

    class SizedTask:
        def __init__(self, case, *, fold, role):
            parent = original(case, fold=fold, role=role)
            self.c, self.fold, self.role = parent.c, fold, role
            self.ins = dict(parent.ins)
            nodes = record["nodes"]
            self.ins.update(nodes=nodes, distance=[[math.dist(a[1:3], b[1:3]) for b in nodes] for a in nodes])
            self.model = model_type(self.ins, self.c, "main_Product1", .8)
            self.condition = dict(parent.condition, customer_count=n, fleet_limit=n)
            self.route = lru_cache(maxsize=30000)(self.model.route)

        def initial(self):
            from experiment_scope import require_operation
            require_operation("initialize")
            scores = witness(self.model, True)
            routes = tuple(r.route for r in scores)
            self.evaluate(routes, audit=True)
            return routes

    SizedTask.evaluate = evaluate
    SizedTask.identity = prototype.identity.__func__
    def factory(case, **kwargs):
        return SizedTask(case, **kwargs) if case == record["case"] else original(case, **kwargs)
    return factory, prototype


def sized_inputs(core, locked, n):
    import base_inputs
    partial = clone(core.partial_batch, [("range(1,101)", f"range(1,{n+1})"),
                    ("/(100*", f"/({n}*")])
    namespace = dict(vars(base_inputs))
    namespace.update(partial_batch=partial, CUSTOMERS=frozenset(range(1,n+1)))
    code = replaced(inspect.getsource(locked.BaseInferenceInputs), [
        ("np.zeros((101,101)", f"np.zeros(({n+1},{n+1})"),
        ("sum()/200", f"sum()/{2*n}")])
    exec(code, namespace)
    return namespace["BaseInferenceInputs"], partial


def classical(core, case, seed, seconds, native, search):
    import timed_search
    import profit_search
    from run_dev72_clock import clock_type
    start = time.perf_counter()
    task = core.ProfitTask(case, fold=0, role="external_test")
    clock = clock_type(timed_search.SearchClock)(task, start=start, utc=dt.datetime.now(dt.timezone.utc), seconds=seconds)
    clock.candidate_source = "ALNS_NATIVE"
    def configured(task, **kwargs):
        return search(task, remove_count=min(10,len(task.ins["nodes"])-1), **kwargs)
    with patch.object(profit_search, "alns_search", configured), patch.object(profit_search, "insertion_options", native), \
            patch.object(timed_search, "SearchClock", lambda *a, **kw: clock):
        result = timed_search.classical_search(task, "alns", seconds=max(.01,clock.deadline-time.perf_counter()),
                                               iterations=1000000, seed=seed)
    if result["failure"] or not result["selected_incumbent_in_budget"]:
        raise ValueError(str(result["failure"]))
    final = clock.events[-1]
    audit = core.ProfitTask(case, fold=0, role="external_test").evaluate(final["routes"], audit=True)
    if final["elapsed_s"] > seconds or abs(audit["net_benefit_U"]-result["final"]["net_benefit_U"]) > 1e-6:
        raise ValueError("Sized classical cutoff or audit mismatch")
    return dict(case=case, seed=seed, method="ALNS_NATIVE", status="AUDITED", U=audit["net_benefit_U"],
                endpoint=audit, routes=final["routes"], initial_routes=clock.events[0]["routes"],
                initial_U=clock.events[0]["score"]["net_benefit_U"], selected_s=final["elapsed_s"],
                iterations=result["iterations"], timing=result["timing"],
                native_insertion_calls=native.calls, native_insertion_route_requests=native.route_requests)


def run(index, arm, admission=False):
    block = read(HERE / "panel.json")[index]
    record = read(HERE / "instances.json")[block["instance"]]
    n, case = record["N"], record["case"]
    if arm not in block["arms"] or sorted(os.sched_getaffinity(0)) != [block["core"]]:
        raise ValueError("Unregistered sized solver cell")
    sys.path.insert(0, str(HERE / f"n{n}"))
    deployed = PROJECT / "_maskco_unified_external_20261120" / ("retail01" if record["source"] == "RWVRP" else "prospective01")
    sys.path.append(str(deployed))
    import pool_search
    import external_common
    _, _, access, core, _, locked = external_common.install("ALNS" if arm == "ALNS_NATIVE" else "ORDER_SPLIT", read(deployed/"locked_method.json"), False)
    original = core.ProfitTask
    weight = read(HERE.parent / "p8_fixed_state.json")["weights"]["f0_r0"]
    path = Path(weight["remote_directory"])
    train = [dict(case=c, fold=0, role="train") for c in read(path.parent/"training_plan.json")["cases"]]
    scope = access.Scope.from_dict(dict(schema="static-profit-scope-v1", status="ACTIVE_ACCESS_POLICY", scope_id="sized-supplement",
        operations=["initialize", "infer", "search", "warmup"], allowed=[dict(case=case,fold=0,role="external_test"),train[0]],
        artifacts=[dict(kind="checkpoint",path=str(path/"checkpoint.json"),sha256=weight["metadata_sha256"],tasks=train)] if arm == "ORDER_SPLIT" else []))
    with access.restricted_scope(scope), ExitStack() as stack:
        setup = time.perf_counter()
        factory, prototype = task_factory(core, original, record)
        stack.enter_context(patch.object(core, "ProfitTask", factory))
        task = factory(case, fold=0, role="external_test")
        initial = task.initial()
        model = native = search = None
        kernel = pool_search.library()
        from block_split import library as split_library
        split_library()
        parity = {}
        if admission:
            parity["native_routes"] = pool_search.audit_kernel(kernel, task)
            if n == 100:
                if task.ins["nodes"] != prototype.ins["nodes"] or initial != prototype.initial() or task.evaluate(initial,audit=True) != prototype.evaluate(initial,audit=True):
                    raise ValueError("100-customer evaluator or initializer changed")
                parity["evaluator_100"] = True
        if arm == "ALNS_NATIVE":
            import profit_search
            from p7_native import NativeOptions
            native = NativeOptions()
            code = replaced(textwrap.dedent(inspect.getsource(profit_search.alns_search)), [
                ("1,101", f"1,{n+1}"), ("SimulatedAnnealing(temperature,0.01,0.98)", "SimulatedAnnealing(temperature,0.01,0.995)")])
            namespace = dict(profit_search.alns_search.__globals__)
            exec(code, namespace)
            search = namespace["alns_search"]
        else:
            import jax
            if jax.default_backend() != "cpu":
                raise ValueError("Sized experiment requires CPU")
            jax.config.update("jax_default_matmul_precision", "highest")
            builder, partial = sized_inputs(core, locked, n)
            stack.enter_context(patch.object(locked, "BaseInferenceInputs", builder))
            mask = tuple(range(1,min(n,40)+1))
            batch = builder(task).build(initial, mask)
            reference = partial(task, initial, mask, "maskco_base")[0]
            if any(not np.array_equal(batch[k],reference[k]) for k in batch):
                raise ValueError("Sized cached neural inputs differ from explicit features")
            if admission and n == 100:
                expected = core.partial_batch(prototype, initial, mask, "maskco_base")[0]
                if any(not np.array_equal(batch[k],expected[k]) for k in batch):
                    raise ValueError("100-customer neural feature parity failed")
                parity["features_100"] = True
            if arm == "ORDER_SPLIT":
                model = locked.panel.load_models({"BASE":path}, train[0]["case"], 0)[0]["BASE"]
                from profit_neural import predict
                warm_start = time.perf_counter()
                heat = predict(model, batch)
                parity.update(heat_shape=list(heat.shape), sized_warmup_s=time.perf_counter()-warm_start)
                if heat.shape != (n+1,n+1):
                    raise ValueError("Neural output did not scale with real customer count")
        setup_s = time.perf_counter()-setup
        seconds = 15 if admission else 60
        row = (classical(core, case, block["seed"], seconds, native, search) if native is not None else
               pool_search.solve(kernel,core,locked,model,case,"external_test",block["seed"],arm,seconds))
        if admission and (row["iterations"] < 1 or (arm == "ORDER_SPLIT" and row["forwards"] < 1)):
            raise ValueError("Sized full search did not execute")
        if record["panel"] == "P9":
            mapped = [tuple(record["customer_ids"][i-1] for i in route) for route in row["routes"]]
            excluded = [prototype.route((i,)) for i in range(1,101) if i not in record["customer_ids"]]
            import preflight_publication_model_v1
            reference = preflight_publication_model_v1.independent_audit(prototype.model,[prototype.route(r) for r in mapped]+excluded,True)-math.fsum(r.net_benefit for r in excluded)
            if abs(reference-row["U"]) > 1e-6 or row["U"] > record["optimal_U"]+1e-6:
                raise ValueError("Native small-instance route audit or exact upper bound failed")
            row.update(optimal_U=record["optimal_U"], optimal_L=record["optimal_L"],
                       economic_loss_gap_pct=100*(record["optimal_U"]-row["U"])/record["optimal_L"], original_routes=mapped)
        row.update(arm=arm, N=n, panel=record["panel"], source=record["source"], instance=block["instance"],
                   setup_s=setup_s, budget_s=seconds, core=[block["core"]], admission=admission, dimensional_checks=parity,
                   peak_rss_mib=resource.getrusage(resource.RUSAGE_SELF).ru_maxrss/1024)
        destination = HERE / ("admission" if admission else "outputs")
        destination.mkdir(exist_ok=True)
        with (destination / f"{index}_{arm}.json").open("x", encoding="utf8") as stream:
            json.dump(row,stream,allow_nan=False)
        print(json.dumps(dict(index=index,arm=arm,N=n,U=row["U"],admission=admission,iterations=row["iterations"])), flush=True)


if __name__ == "__main__":
    if sys.argv[1] == "stage":
        stage()
    else:
        run(int(sys.argv[1]),sys.argv[2],"--admission" in sys.argv)
