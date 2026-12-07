"""One contemporary method, one route instance, one seed and one physical core."""
from datetime import datetime,timezone
from pathlib import Path
import json
import os
import random
import sys
import time
import numpy as np
import external_common as common

HERE=Path(__file__).resolve().parent


def execute(method,case,seed,seconds):
    random.seed(seed)
    np.random.seed(seed)
    if len(os.sched_getaffinity(0))!=1:raise RuntimeError("Expected one pinned core")
    if method=="ORDER_SPLIT":
        import pool_search
        key,_,access,core,source,locked=common.install(method,{"candidate":method,"matched":method+"_D"},False)
        lib=pool_search.library()
        setup=time.perf_counter()
        policy,_=common.study.load(key,access,core,source,locked,"c205")
        setup=time.perf_counter()-setup
        scope=access.Scope("recent-five-maskco",frozenset([(0,"external_test",case)]),frozenset(["initialize","infer","search"]))
        with access.restricted_scope(scope):out=pool_search.solve(lib,core,locked,policy,case,"external_test",seed,method,seconds)
        out.update(setup_s=setup,cpu=sorted(os.sched_getaffinity(0)),budget_s=seconds)
        return out
    if method=="PyVRP":
        import recent_or as adapter
    elif method in ("MVMoE","RRNCO"):
        import other_methods as adapter
    elif method in ("CaDA","RouteFinder"):
        import neural_methods as adapter
    else:raise ValueError(method)
    if method!="PyVRP":
        import torch
        torch.set_num_threads(1)
        torch.set_num_interop_threads(1)
        torch.manual_seed(seed)
    setup=time.perf_counter()
    prepared=adapter.prepare(method,HERE.parents[1])
    _,_,access,core,_,_=common.install("VNS",{"candidate":"ORDER_SPLIT","matched":"ORDER_SPLIT_D"},False)
    from timed_search import SearchClock
    from run_dev72_clock import clock_type
    setup=time.perf_counter()-setup
    scope=access.Scope("recent-five-comparison",frozenset([(0,"external_test",case)]),frozenset(["initialize","infer","search"]))
    with access.restricted_scope(scope):
        start=time.perf_counter(); cpu=time.process_time()
        utc=datetime.now(timezone.utc)
        task=core.ProfitTask(case,fold=0,role="external_test")
        clock=clock_type(SearchClock)(task,start=start,utc=utc,seconds=seconds)
        clock.candidate_source=method
        first=clock.initialize()
        metrics=adapter.search(prepared,task,clock,seed)
        final=clock.events[-1]
        fresh=core.ProfitTask(case,fold=0,role="external_test")
        independent=fresh.evaluate(final["routes"],audit=True)
        if not independent["independently_audited"] or abs(independent["net_benefit_U"]-final["score"]["net_benefit_U"])>1.e-6 or final["elapsed_s"]>seconds:
            raise ValueError("Selected endpoint failed time or independent route audit")
        counts=task.route.cache_info()
        return dict(case=case,method=method,seed=seed,role="external_test",status="AUDITED",U=independent["net_benefit_U"],
                    routes=final["routes"],endpoint=independent,initial_routes=first,initial_U=clock.events[0]["score"]["net_benefit_U"],
                    selected_s=final["elapsed_s"],accepted=len(clock.events)-1,setup_s=setup,cpu_s=time.process_time()-cpu,
                    wall_s=time.perf_counter()-start,budget_s=seconds,cpu=sorted(os.sched_getaffinity(0)),source=final["source"],
                    requests=counts.misses+counts.hits,adapter=metrics)


if __name__=="__main__":
    ix,method=sys.argv[1:]
    cfg=common.read(HERE/"phase.json")
    block=cfg["blocks"][int(ix)]
    if method not in block["methods"]:raise ValueError(method)
    receipt=execute(method,block["case"],block["seed"],cfg["seconds"])
    with (HERE/"out"/f"{ix}_{method}.json").open("x") as f:json.dump(receipt,f,allow_nan=False)
