"""Bind depot cover to a dedicated copy of the audited XTW worker."""
import os
from pathlib import Path
import time

import depot_cover
import native_screen
import pilot_worker as worker
import xtw_adapter


ARMS = ("OFS_C", "TAIL_LABELLED", "TAIL_DEPOT_SINGLE", "TAIL_DEPOT_COVER", "ALNS")
EXTRA_ARMS = ARMS[2:4]
BASE_BUDGET = worker.budget
BASE_CONFIGURE = worker.configure_runtime


def budget(cells):
    base = BASE_BUDGET(cells)
    for arm in EXTRA_ARMS:
        online = base["cell_limits"][arm]
        online["core_strict"] += depot_cover.CELL_CALLS + 200
        online["independent"] += 200
        base["state_limits"][arm] += 2
        for key in ("post_closing_strict", "independent"):
            base["post_limits"][arm][key] += 200
    for stage, per_cell in (("online", "cell_limits"), ("post", "post_limits")):
        base["stage_limits"][stage] = {
            key: sum(base[per_cell][c["arm"]].get(key, 0) for c in cells) for key in worker.KEYS
        }
    base["limits"] = {key: sum(stage.get(key, 0) for stage in base["stage_limits"].values())
                      for key in worker.KEYS}
    base["limits"]["total"] = sum(base["limits"][key] for key in worker.KEYS[:-1])
    return base


def make_polish(neighbors, base):
    def polish(task, routes, value, mode, quota, cached, *, start, deadline):
        result = base(task, routes, value, "LABELLED", quota, cached, start=start, deadline=deadline)
        if mode == "LABELLED":
            return result
        if mode not in ("DEPOT_SINGLE", "DEPOT_COVER"):
            raise ValueError("Unknown depot-cover mode")
        history = result["history"]
        endpoint = history[-1] if history else None
        if endpoint:
            routes = endpoint["routes"]
            value = endpoint["score"]["net_benefit_U"]
        addon = depot_cover.polish(task, routes, value, neighbors=neighbors,
                                  joint=mode == "DEPOT_COVER", start=start, deadline=deadline)
        history.extend(addon["history"])
        if addon["history"]:
            result["gain_U"] += addon["history"][-1]["score"]["net_benefit_U"] - value
        result.update(arm=mode, elapsed_s=time.perf_counter()-start,
                      late=result["late"] or bool(addon["counts"].get("late")),
                      depot_cover={k: v for k, v in addon.items() if k != "history"})
        return result
    return polish


def configure_runtime(plan):
    import tail_kernel

    worker.ARMS = ARMS
    worker.budget = budget
    BASE_CONFIGURE(plan)
    tail_kernel.polish = make_polish(plan["receivers"], native_screen.native_polish)
    xtw_adapter.install(plan)


def qualify(workspace, plan):
    native_screen.qualify(workspace, plan)


if __name__ == "__main__":
    worker.WORKER_SECONDS = int(os.environ["DEPOT_WORKER_SECONDS"])
    worker.POST_SECONDS = int(os.environ["DEPOT_POST_SECONDS"])
    worker.configure_runtime = configure_runtime
    worker.main()
