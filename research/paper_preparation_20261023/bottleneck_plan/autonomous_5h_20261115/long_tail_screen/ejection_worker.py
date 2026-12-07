"""Bind the new tail to the frozen online worker and independent audit."""
import os
import time

import reinsertion
import candidate
import long_tail_exchange
import native_screen
import pilot_worker as worker
import xtw_adapter

configure_base = worker.configure_runtime


def configure_runtime(plan):
    import tail_kernel

    worker.ARMS = ("E0", "EJECTION", "ALNS")
    worker.budget = lambda cells: {key: plan[key] for key in
        ("limits", "stage_limits", "cell_limits", "post_limits", "state_limits")}
    configure_base(plan)
    xtw_adapter.install(plan)

    def polish(task, routes, value, mode, quota, cached, *, start, deadline):
        result = native_screen.native_polish(task, routes, value, "LABELLED", quota, cached,
                                             start=start, deadline=deadline)
        if mode == "LABELLED":
            return result
        expanded = True
        endpoint = result["history"][-1] if result["history"] else None
        if endpoint:
            routes, value = endpoint["routes"], endpoint["score"]["net_benefit_U"]
        quota.strict_cap = quota.operations["strict_requests"] + 600_000
        long_tail = long_tail_exchange.polish(task, routes, value, start=start, deadline=deadline)
        if long_tail["history"]:
            routes = long_tail["history"][-1]["routes"]
            value = long_tail["history"][-1]["score"]["net_benefit_U"]
        result["history"].extend(long_tail["history"])
        result["gain_U"] += sum(item["gain_U"] for item in long_tail["history"])
        result["long_tail"] = long_tail
        result["late"] = result["late"] or long_tail["late"]
        addon = reinsertion.polish(task, routes, value, 0, start=start, deadline=deadline, expanded=expanded)
        if mode == "EJECTION":
            endpoint = addon["history"][-1] if addon["history"] else None
            if endpoint:
                routes, value = endpoint["routes"], endpoint["score"]["net_benefit_U"]
            extra = candidate.polish(task, routes, value, start=start, deadline=min(deadline,time.perf_counter()+2))
            addon["history"].extend(extra["history"])
            addon["extra"] = extra
            addon["late"] = addon["late"] or extra["late"]
        result["history"].extend(addon["history"])
        result["gain_U"] += sum(item["gain_U"] for item in addon["history"])
        result.update(arm=mode, elapsed_s=time.perf_counter()-start,
                      late=result["late"] or addon["late"], ejection=addon)
        return result

    tail_kernel.polish = polish


if __name__ == "__main__":
    worker.WORKER_SECONDS = int(os.environ["ROUTE_WORKER_SECONDS"])
    worker.POST_SECONDS = int(os.environ["ROUTE_POST_SECONDS"])
    worker.configure_runtime = configure_runtime
    worker.main()
