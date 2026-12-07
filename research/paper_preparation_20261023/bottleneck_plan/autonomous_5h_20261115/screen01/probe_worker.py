"""Evaluate the registered route elimination branches on identical archived routes."""
from contextlib import ExitStack
import sys
import time
import traceback
from pathlib import Path

import ejection
import reinsertion
import pair_repair
import receiver_reorder
import swap_economic


def run(root, out, plan):
    from canonical_split_bindings import audit_cell, meter_new
    from canonical_split_entry import produce
    from canonical_split_report import reconstruct
    from canonical_split_runtime import Pools, protection, read, write
    from experiment_scope import Scope, restricted_scope
    from ofs_accounting import instrument
    from profit_core import ProfitTask
    from swap_split_core import solution_mileage
    from xtw_adapter import admit

    started = time.perf_counter()
    deadline = started + 1580
    quota = Pools(plan["limits"], plan["stage_limits"])
    ledger = dict(load_sessions=0, search_starts=0, complete=0, audited=0)
    phase, current = "load", None

    def state():
        return dict(phase=phase, current=current, ledger=ledger, quota=quota.snapshot(),
                    elapsed_s=time.perf_counter()-started)

    try:
        for folder in ("loads", "cells", "audit"):
            (out / folder).mkdir()
        with restricted_scope(Scope.from_dict(read(plan["scope_file"]))):
            with protection(300, deadline-1280):
                admit(plan, quota, out)
            phase = "search"
            for i, cell in enumerate(plan["cells"]):
                current = cell["id"]
                folder = out / "cells" / current
                folder.mkdir()
                write(out / "progress.json", state())
                if deadline-time.perf_counter() < 300:
                    raise TimeoutError("Replay matrix and post audit cannot fit")
                before, meter = quota.snapshot(), meter_new()
                quota.begin(current, domain="online", limits=plan["cell_limits"][cell["arm"]])
                result, error = None, None
                ledger["search_starts"] += 1
                cell_start = time.perf_counter()
                try:
                    with protection(10, deadline-300), ExitStack() as stack:
                        source = read(root / cell["source"])
                        routes = tuple(map(tuple, source["routes"]))
                        task = ProfitTask(cell["case"], fold=cell["fold"], role=cell["role"])
                        identity = task.identity()
                        for key, value in identity.items():
                            if cell["task_identity"].get(key, value) != value:
                                raise ValueError("Replay task identity differs: " + key)
                        cached = instrument(task, quota, meter, stack)
                        initial = task.evaluate(routes, audit=True)
                        for key, value in initial.items():
                            if abs(value-source["final"][key]) > 1e-7:
                                raise ValueError("Archived endpoint differs: " + key)
                        cached.cache_clear()
                        start = time.perf_counter()
                        if cell["arm"] in ("PAIR","REORDER","SWAP"):
                            kernel={"PAIR":pair_repair,"REORDER":receiver_reorder,"SWAP":swap_economic}[cell["arm"]]
                            tail = kernel.polish(task, routes, initial["net_benefit_U"], start=start, deadline=start+cell["seconds"])
                        else:
                            source_limit, receiver_limit = cell["widths"]
                            tail = reinsertion.polish(task, routes, initial["net_benefit_U"], 0,
                                start=start, deadline=start+cell["seconds"], expanded=source_limit==12,
                                receiver_limit=receiver_limit, sweeps=1 if cell["arm"]=="CONTINUE" else 2)
                        history = [dict(routes=routes, score=initial, elapsed_s=0), *tail["history"]]
                        final = history[-1]
                        distance = task.ins["distance"]
                        for previous, accepted in zip(history, history[1:]):
                            if accepted.get("retained_after_cut"):
                                accepted["previous_distance"] = solution_mileage(
                                    previous["routes"], distance, previous["score"]["distance_km"])
                        result = dict(task=identity, research_arm=cell["arm"], history=history,
                                      anytime={}, final=final["score"], routes=final["routes"],
                                      distance_decomposition=solution_mileage(
                                          final["routes"], distance, final["score"]["distance_km"]),
                                      initial_distance=solution_mileage(routes, distance, initial["distance_km"]),
                                      timing=dict(budget_s=cell["seconds"]), ejection=tail,
                                      failure=None, selected_incumbent_in_budget=True)
                        write(folder / "terminal.json.gz", result, new=True)
                except BaseException:
                    result = None
                    error = traceback.format_exc()
                    raise
                finally:
                    try:
                        produce(out, "search", current, before, quota, meter,
                                status="COMPLETE" if result is not None else "FAILED", error=error)
                        write(folder / "controller.json", dict(
                            status="COMPLETE" if result is not None else "NOT_COMPLETE",
                            elapsed_s=time.perf_counter()-cell_start), new=True)
                    finally:
                        quota.end()
                ledger["complete"] += 1
            phase = "post"
            with protection(300, deadline):
                for cell in plan["cells"]:
                    current = cell["id"]
                    audit_cell(cell, read(out / "cells" / current / "terminal.json.gz"), quota, out)
                    ledger["audited"] += 1
                accounting = reconstruct(out, quota.snapshot(), plan)
                if accounting["status"] != "PASS":
                    raise ValueError("Replay accounting: " + str(accounting["issues"]))
        phase, current = "complete", None
        write(out / "completion.json", dict(status="COMPLETE", accounting=accounting, **state()), new=True)
    except BaseException:
        write(out / "failure.json", dict(status="NOT_COMPLETE", error=traceback.format_exc(),
                                         **state()), new=True)
        raise
    finally:
        write(out / "progress.json", state())


def main(root, out):
    import json

    plan = json.loads((root / "plan.json").read_text())
    sys.path.insert(0, str(Path(plan["frozen_root"]) /
                          "C-VRP_Cold-chainVehicleRoutingProblem/scripts/static_profit"))
    import canonical_split_runtime as runtime
    import xtw_adapter

    for attr, key in (("LIMITS", "limits"), ("STAGES", "stage_limits"), ("CELL", "cell_limits"),
                      ("POST", "post_limits"), ("STATE_LIMIT", "state_limits")):
        getattr(runtime, attr).update(plan[key])
    xtw_adapter.install(plan)
    run(root, out, plan)


if __name__ == "__main__":
    main(Path(sys.argv[1]), Path(sys.argv[2]))
