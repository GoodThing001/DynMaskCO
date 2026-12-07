"""Execute one registered comparison cell on one physical core."""
from contextlib import ExitStack
import datetime as dt
import importlib.util
import json
from pathlib import Path
import os
import random
import sys
import time
import traceback
from unittest.mock import patch

HERE=Path(__file__).resolve().parent
PROJECT=HERE.parent
EXT="C-VRP_Cold-chainVehicleRoutingProblem"
SLOT=PROJECT/"_maskco_distance_slot_20261119"
RUN10=PROJECT/EXT/"research/comparison_stage3_20261022/run10_six_methods_dev72/recovery_preparation/workspace"
REPEAT=PROJECT/EXT/"research/fixed_adapt_repeat_20261022/repeat02/workspace"
UNIFIED=PROJECT/"_unified_comparison_20261118"
CFG=json.loads((HERE/"matrix.json").read_text())
MASK_ARMS={"SLOT","MASK","DIST_SLOT","DIST"}

def file_module(name,path):
    spec=importlib.util.spec_from_file_location(name,path)
    module=importlib.util.module_from_spec(spec)
    spec.loader.exec_module(module)
    return module

def setup(arm):
    sys.path.insert(0,str(REPEAT/EXT/"scripts/static_profit"))
    import experiment_scope as access
    if arm not in MASK_ARMS:
        sys.path.insert(0,str(RUN10/EXT/"scripts/static_profit"))
    import profit_core as core
    sys.path.insert(0,str(SLOT))
    import xtw_adapter
    xtw_adapter.install(CFG)
    for path in ("scripts/comparison_methods","scripts/comparison_methods_v2","tools"):
        sys.path.append(str(RUN10/EXT/path))
    source=file_module("published_comparison",UNIFIED/"worker.py")
    locked=None
    if arm in MASK_ARMS:
        locked=file_module("locked_slot",SLOT/"worker.py")
    return access,core,source,locked

def load(arm,access,core,source,locked,case):
    import numpy as np
    train=access.Scope("warm",frozenset([(0,"train","r101")]),frozenset(["warmup","initialize","infer"]))
    if arm in ("SLOT","MASK"):
        import jax
        if jax.default_backend()!="cpu":raise RuntimeError("CPU-only benchmark")
        jax.config.update("jax_default_matmul_precision","highest")
        scope,ck,warm=locked.scope_for([case])
        with access.restricted_scope(scope):
            models,_=locked.panel.load_models({"BASE":ck},warm,0)
        return models["BASE"],scope
    target=access.Scope("one-cell",frozenset([(0,"validation",case)]),frozenset(["initialize","infer","search"]))
    if arm in ("DIST","DIST_SLOT","VNS","ALNS"):
        if arm=="ALNS":
            sys.path.insert(0,str(RUN10/EXT/"comparisons/static_coldchain/upstream/ALNS"))
            import alns
            from alns.accept import SimulatedAnnealing
            from alns.select import RouletteWheel
        return None,target
    import torch
    torch.set_num_threads(1);torch.set_num_interop_threads(1)
    torch.use_deterministic_algorithms(True)
    random.seed(1000);np.random.seed(1000);torch.manual_seed(1000)
    with access.restricted_scope(train),torch.no_grad():
        warm=core.ProfitTask("r101",fold=0,role="train")
        if arm=="NDS-Econ":
            from nds_economic import Destroy
            policy=Destroy()
            masks=policy.masks(policy.features(warm),warm.initial())
            if len(masks)!=5 or any(len(set(m))!=15 or min(m)<1 or max(m)>100 for m in masks):
                raise ValueError("Invalid pretrained NDS destroy outputs")
            return policy,target
        policy,rollout=source.load_policy(arm,CFG["bindings"][arm],RUN10)
        rollout(policy,warm,starts=4,sample=False,diagnostic=False)
        return (policy,rollout),target

def execute(arm,case,seed,qualify):
    if arm not in CFG["ranked"]+CFG["ablations"] or case not in CFG["cases"] or seed not in CFG["seeds"]:
        raise ValueError("Unregistered cell")
    import numpy as np
    access,core,source,locked=setup(arm)
    import timed_search
    from run_dev72_clock import clock_type,semantic_check
    timed_search.single_cpu_guard()
    semantic_check(timed_search.SearchClock)
    started=time.perf_counter()
    policy,scope=load(arm,access,core,source,locked,case)
    loading=time.perf_counter()-started
    random.seed(seed);np.random.seed(seed)
    if "torch" in sys.modules:sys.modules["torch"].manual_seed(seed)
    role="validation"
    seconds=60
    if qualify:
        case,role,seconds="r101","train",2
        scope=access.Scope("train-smoke",frozenset([(0,role,case)]),frozenset(["initialize","infer","search"]))
    with access.restricted_scope(scope):
        access.require_case(case,0,role)
        start=time.perf_counter(); utc=dt.datetime.now(dt.timezone.utc); cpu=time.process_time()
        task=core.ProfitTask(case,fold=0,role=role)
        clock=clock_type(timed_search.SearchClock)(task,start=start,utc=utc,seconds=seconds)
        clock.candidate_source=arm
        if arm in MASK_ARMS:
            provider=locked.RepairProvider(arm,policy,arm in ("DIST","DIST_SLOT"))
            with ExitStack() as stack:
                if arm in ("SLOT","DIST_SLOT"):locked.setup_operators(stack,provider,"SLOT")
                stack.enter_context(patch.object(timed_search,"SearchClock",lambda *a,**kw:clock))
                result=timed_search.guided_search(task,provider,"maskco_base",seconds=seconds,iterations=1000000,seed=seed,remove_count=10,topk=8)
            forwards=provider.forward_calls
        elif arm in ("ALNS","VNS"):
            with patch.object(timed_search,"SearchClock",lambda *a,**kw:clock):
                result=timed_search.classical_search(task,arm.lower(),seconds=max(.01,clock.deadline-time.perf_counter()),iterations=1000000,seed=seed)
            forwards=0
        elif arm=="NDS-Econ":
            from nds_economic import search
            result=search(policy,task,clock,seed);forwards=None
        else:
            result=source.neural(*policy,task,clock);forwards=None
        if result["failure"] or not result["selected_incumbent_in_budget"]:raise ValueError(str(result["failure"]))
        final=clock.events[-1];fresh=core.ProfitTask(case,fold=0,role=role)
        audit=fresh.evaluate(final["routes"],audit=True)
        if (not audit["independently_audited"] or final["elapsed_s"]>seconds or
              abs(audit["net_benefit_U"]-result["final"]["net_benefit_U"])>1e-6):
            raise ValueError("Unverified 60-second endpoint")
        cache=task.route.cache_info()
        return dict(case=case,seed=seed,method=arm,status="QUALIFIED" if qualify else "AUDITED",U=audit["net_benefit_U"],endpoint=audit,
                    selected_s=final["elapsed_s"],source=final["source"],initial_U=clock.events[0]["score"]["net_benefit_U"],
                    initial_routes=clock.events[0]["routes"],routes=final["routes"],iterations=result["iterations"],
                    forwards=forwards,learned_proposals=result.get("learned_proposals"),setup_s=loading,
                    requests=cache.hits+cache.misses,cache_misses=cache.misses,cpu_s=time.process_time()-cpu,
                    timing=result["timing"],cpu=list(os.sched_getaffinity(0)))
if __name__=="__main__":
    arm,case,seed,out,mode=sys.argv[1:]
    path=Path(out)
    try:
        record=execute(arm,case,int(seed),mode=="qualify")
    except Exception:
        with path.with_suffix(".failure.json").open("x") as f:json.dump(dict(error=traceback.format_exc(),cpu_s=time.process_time()),f)
        raise
    with path.open("x") as f:json.dump(record,f,allow_nan=False)
