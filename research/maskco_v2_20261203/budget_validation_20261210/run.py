"""Run paired, independent cold-chain deadline and seed experiments."""
from argparse import ArgumentParser
from concurrent.futures import ThreadPoolExecutor
import ctypes
from functools import lru_cache
import gzip
import importlib.util
import json
import os
from pathlib import Path
from random import Random
import subprocess
import sys
from time import perf_counter
from types import SimpleNamespace
from unittest.mock import patch


HERE=Path(__file__).resolve().parent
ROOT=HERE.parent
REF=ROOT/"round165_reference/main01"
PANEL=ROOT/"all_panels_20261210/panel.json"
ARMS=("MASKCO_V2","ALNS_cached","ALNS_plus")
SEEDS=(74711,74712)


def load(name,path):
    spec=importlib.util.spec_from_file_location(name,path)
    module=importlib.util.module_from_spec(spec)
    spec.loader.exec_module(module)
    return module


class DeadlineReached(Exception):
    def __init__(self, started):
        self.started=started


def guard(task):
    if perf_counter()>=task.budget_deadline:
        raise DeadlineReached(task.budget_started)


def install(trial, v2_arms):
    from native_size import specialize
    trial.solve=specialize(trial.solve,[
        ("task = ProjectionTask(row)","task = ProjectionTask(row)\n    task.budget_started,task.budget_deadline=started,started+cap"),
        ("raise ValueError(f\"{arm} did not construct a feasible fleet in {cap} s\")","raise DeadlineReached(started)"),
        ("30 if dual else cap","min(30,cap) if dual else cap"),
        ("if dual:\n        second","if dual and cap>30 and perf_counter()<started+cap:\n        second"),
        ("if dual:\n        audit","if restart_history:\n        audit"),
        ("audit = replay(row, history, cap)","restart_history = [e for e in restart_history if e['elapsed_s']<=cap]\n    history = [e for e in history if e['elapsed_s']<=cap]\n    audit = replay(row, history, cap)")],
        dict(trial.solve.__globals__,DeadlineReached=DeadlineReached))
    from construct import economic, price_slots
    checked_price=specialize(price_slots,[("for slot in picks:\n","for slot in picks:\n        guard(task)\n")],
                             dict(price_slots.__globals__,guard=guard))
    anchored=specialize(economic,[("for step, id_ in enumerate(order):\n","for step, id_ in enumerate(order):\n        guard(task)\n")],
                        dict(economic.__globals__,guard=guard,price_slots=checked_price))
    trial.solve.__globals__["economic"]=anchored
    trial.solve.__globals__["improve"]=trial.improve
    # The ALNS branch can return a legal constructed incumbent even if no
    # iteration can complete under the independently selected short budget.
    v2_arms.run=specialize(v2_arms.run,[
        ("    initial_score = task.evaluate(initial, audit=True)",
         "    initial_score = task.evaluate(initial, audit=True)\n    initial_at = perf_counter()-started\n    if initial_at >= seconds: raise DeadlineReached(started)"),
        (" or not phase['iterations'] or phase['history'][-1]['global_elapsed_s'] > phase_cut",
         " or phase['history'][-1]['global_elapsed_s'] > phase_cut"),
        ("    if (phase.get('failure') or not phase['history']",
         """    if arm == 'alns60' and perf_counter() >= deadline-.01 and not phase.get('failure'):
        opening = event(initial, initial_U, initial_at, 'initial')
        verified = [event(entry['routes'],entry['score']['net_benefit_U'],entry['global_elapsed_s'],'alns')
                    for entry in phase.get('history',[]) if entry['global_elapsed_s']<=seconds and
                    entry['score']['net_benefit_U']>initial_U+1e-7]
        return dict(history=[opening,*verified],accepted_current=[event(r,u,t,'alns_walk')
                    for r,u,t in current_walk if t<=seconds],
                    telemetry=dict(alns_iterations=phase.get('iterations',0),alns_cutoff_s=seconds))
    if (phase.get('failure') or not phase['history']"""),
        ("raise ValueError('Enhanced ALNS returned no valid in-budget search trajectory')",
         "raise ValueError(f\"Enhanced ALNS returned no valid in-budget search trajectory: {phase.get('failure')}\")")],
        dict(v2_arms.run.__globals__,DeadlineReached=DeadlineReached))


@lru_cache(maxsize=3)
def kernel(n):
    import trial
    trial.sized_evaluator(n)
    trial.nearest_constructor(n)
    normal=trial.search_kernel(n)
    folder="medium01" if n==500 else "scales01"
    lib=ctypes.CDLL(str(ROOT/"round165_kernel"/folder/f"strict{n}.so"))
    fast=lib.granular_reuse
    fast.argtypes,fast.restype=normal.granular_step.argtypes,None
    return normal,fast


def instance_blocks(rows,mode):
    middle=[r for r in rows if r["group"]=="XLTW独立500"]
    large=[r for r in rows if r["group"]=="XLTW" and r["N"]==1000]
    small=[r for r in rows if r["group"]=="XLTW" and r["N"]==100]
    slow=[r for r in rows if r["group"]=="Routific几何" and r["N"]==1000]
    if mode=="pilot01":
        return [(r,74701,cap,arms) for r,cap,arms in [
            (middle[0],5,ARMS),(large[0],5,ARMS),(small[0],5,ARMS),
            (slow[-1],5,(*ARMS,"V2_quick_first")),(slow[0],10,("MASKCO_V2","V2_quick_first"))]]
    if mode=="production60":
        return [(r,74701,cap,ARMS) for r in [*small,*middle,*large,*slow] for cap in (5,10,30,60)]+[
            (r,s,60,ARMS) for r in [*middle,*large] for s in SEEDS]
    if mode=="quick01":
        return [(r,s,cap,("MASKCO_V2","V2_quick_first")) for r in slow for s in SEEDS for cap in (5,10,60)]
    if mode=="production_recovery":
        return [(r,74701,5,("MASKCO_V2","ALNS_plus")) for r in large if r["case"]=="fresh_xltw-test-n1748_p1000"]
    raise ValueError(mode)


def v2(row,seed,cap,normal,fast,combined,quick):
    import trial
    from native_size import ProjectionTask
    raw={k:row[k] for k in trial.RAW_FIELDS}
    n=row["N"]
    base=trial.solve
    # combined.solve patches trial.improve for the spatial restart. Resolve that
    # module attribute at call time while keeping the deadline-guarded constructor.
    globals_=base.__globals__
    old_improve=globals_["improve"]
    if n!=100:
        globals_["improve"]=lambda *a,**k: trial.improve(*a,**k)
    opened=perf_counter() if quick else None
    first=None
    try:
        if quick:
            task=ProjectionTask(row)
            near=trial.nearest(task)
            if len(near)<=row["K"]:
                score=task.evaluate(near,audit=True)["net_benefit_U"]
                first=dict(routes=near,U=score,elapsed_s=perf_counter()-opened,origin="quick_nearest")
        offset=perf_counter()-opened if quick else 0
        remaining=cap-offset
        if remaining<=.01:
            raise DeadlineReached(opened)
        if n==100:
            result=base(raw,"dual_economic",seed,remaining,
                        SimpleNamespace(granular_step=fast,repair_exact_cached=normal.repair_exact_cached),None)
        else:
            with patch.object(combined,"operators",return_value=(fast,normal.repair_exact_cached)):
                result=combined.solve(raw,"reuse_spatial18",seed,cap=remaining)
        if quick:
            result["history"]=[dict(e,elapsed_s=e["elapsed_s"]+offset) for e in result["history"]]
            result["wall_s"]+=offset
    except DeadlineReached as exc:
        result=dict(history=[],wall_s=perf_counter()-(opened if quick else exc.started),
                    construct_stats={},search={},constructor_cutoff=True)
    finally:
        globals_["improve"]=old_improve
    if first and first["elapsed_s"]<=cap:
        result["history"]=[first,*[e for e in result["history"] if e["U"]>first["U"]+1e-7]]
    return result


def evaluate(row,arm,seed,cap,normal,fast,combined,strong):
    import references
    import trial
    import v2_arms
    from native_size import ProjectionTask
    if arm in ("MASKCO_V2","V2_quick_first"):
        result=v2(row,seed,cap,normal,fast,combined,arm=="V2_quick_first")
    else:
        search=v2_arms.core.staged.jit_alns.profit_search
        ctx=patch.object(search,"repair",strong.ExactRepair(normal)) if arm=="ALNS_cached" else patch.object(search,"repair",search.repair)
        try:
            with ctx:
                result=references.run(row,seed,"ALNS+",(None,None,None,None),cap=cap)
        except DeadlineReached as exc:
            result=dict(history=[],wall_s=perf_counter()-exc.started,construct_stats={},search={},constructor_cutoff=True)
    history=[e for e in result["history"] if e["elapsed_s"]<=cap]
    audit=trial.replay(row,history,cap) if history else dict(states=0,routes=0)
    terminal=ProjectionTask(row).evaluate(history[-1]["routes"],audit=True) if history else None
    status="FEASIBLE" if terminal else "NO_FEASIBLE_INCUMBENT"
    first=history[0] if history else {}
    last=history[-1] if history else {}
    for e in history:
        if len(e["routes"])>row["K"]:
            raise ValueError(f"Original fleet bound exceeded for {row['case']}")
    return dict(case=row["case"],source=row["source"],mother=row["mother"],N=row["N"],group=row["group"],
                arm=arm,seed=seed,budget_s=cap,status=status,wall_s=result["wall_s"],
                first_s=first.get("elapsed_s"),first_U=first.get("U"),first_origin=first.get("origin"),
                last_s=last.get("elapsed_s"),terminal_U=last.get("U"),terminal_score=terminal,
                terminal_routes=last.get("routes"),audit=audit,construct_stats=result.get("construct_stats"),
                constructor_cutoff=result.get("constructor_cutoff",False),
                history=[{k:e[k] for k in ("elapsed_s","U","origin") if k in e} for e in history])


def lane(items,core,folder):
    os.sched_setaffinity(0,{core})
    sys.path.insert(0,str(REF))
    import trial
    import references
    import v2_arms
    torch=references.external.torch
    torch.set_num_threads(1)
    torch.set_num_interop_threads(1)
    v2_arms.load_pinned_alns()
    install(trial,v2_arms)
    combined=load("current_combined",ROOT/"round165_combined/main01/recipe.py")
    strong=load("current_cached",REF/"run.py")
    for row,seed,cap,arms in items:
        normal,fast=kernel(row["N"])
        arms=list(arms)
        Random(seed+cap+sum((i+1)*ord(c) for i,c in enumerate(row["case"]))).shuffle(arms)
        for arm in arms:
            item=evaluate(row,arm,seed,cap,normal,fast,combined,strong)
            item.update(cpu=core)
            name=f"{row['case']}_{seed}_{cap}_{arm}.json.gz"
            with gzip.open(folder/name,"xt",encoding="utf-8") as handle:
                json.dump(item,handle,allow_nan=False)
            print(name,item["status"],item["terminal_U"],flush=True)


def main():
    parser=ArgumentParser(description=__doc__)
    parser.add_argument("mode")
    parser.add_argument("cores",nargs="+",type=int)
    parser.add_argument("--lane",type=int)
    args=parser.parse_args()
    items=instance_blocks(json.loads(PANEL.read_text(encoding="utf-8")),args.mode)
    Random(74701).shuffle(items)
    items.sort(key=lambda b:b[2]*len(b[3]),reverse=True)
    folder=HERE/args.mode
    if args.lane is not None:
        lane(items[args.lane::len(args.cores)],args.cores[args.lane],folder)
        return
    folder.mkdir()
    def launch(i):
        with (folder/f"lane{i}.log").open("x",encoding="utf-8") as log:
            return subprocess.run([sys.executable,"-B",__file__,args.mode,*map(str,args.cores),"--lane",str(i)],
                                  stdout=log,stderr=subprocess.STDOUT).returncode
    with ThreadPoolExecutor(max_workers=len(args.cores)) as pool:
        codes=list(pool.map(launch,range(len(args.cores))))
    complete=len(list(folder.glob("*.json.gz")))
    expected=sum(len(arms) for _,_,_,arms in items)
    (folder/"receipt.json").write_text(json.dumps(dict(completed=complete,expected=expected,returncodes=codes)),encoding="utf-8")
    raise SystemExit(0 if complete==expected and not any(codes) else 1)


if __name__=="__main__":
    main()
