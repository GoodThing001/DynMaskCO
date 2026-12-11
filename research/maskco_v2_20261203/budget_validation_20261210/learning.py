"""Paired comparison of optional frozen heatmap guidance from one raw parent."""
from argparse import ArgumentParser
from concurrent.futures import ThreadPoolExecutor
from copy import copy
import gzip
import json
import os
from random import Random
import subprocess
import sys
from time import perf_counter
from types import SimpleNamespace
from unittest.mock import patch

import numpy as np

import run as budget


ARMS=("economic","permuted","learned")


def continuation(trial,combined,row,parent,normal,fast,seed,arm,model):
    from native_size import ProjectionTask, specialize
    from construct import continuation_peers
    started=perf_counter()-45
    task=ProjectionTask(row)
    initial=parent["history"][-1]
    history=[dict(routes=initial["routes"],U=initial["U"],elapsed_s=45.,origin="common_parent")]
    distance=np.asarray(task.ins["distance"],dtype=np.float64)
    options=SimpleNamespace(granular_step=fast,repair_exact_cached=normal.repair_exact_cached)
    edits=[]
    namespace=trial.improve.__globals__.copy()
    n=row["N"]
    if n>100:
        with patch.object(combined,"operators",return_value=(fast,normal.repair_exact_cached)):
            options=combined.TimedOperators(n,"reuse_spatial18")
        edits.append((
            '            anchor = int(rng.integers(1, n + 1))\n            ids = [anchor, *map(int, peers[anchor, :int(rng.integers(3, 10))])]',
            '            ids = choose(rng, near, peers, distance, history[-1]["routes"])'))
        namespace["choose"]=options.choose
    if arm=="permuted":
        shuffled=specialize(continuation_peers,[(
            "ranked = ids[np.argsort(-scores, kind=\"stable\")]",
            "ranked = ids[np.argsort(-rng.permutation(scores), kind=\"stable\")]")],
            dict(continuation_peers.__globals__,rng=np.random.default_rng(seed+100000)))
        namespace["continuation_peers"]=shuffled
    search=specialize(trial.improve,edits,namespace)
    counts=search(task,distance,options,history,seed,started,60,tail_model=model if arm!="economic" else None)
    wall=perf_counter()-started-45
    terminal=history[-1]
    audit=trial.replay(row,history,60)
    if any(len(e["routes"])>row["K"] for e in history):
        raise ValueError("Fleet limit violated during the matched search")
    return dict(case=row["case"],mother=row["mother"],group=row["group"],N=n,seed=seed,arm=arm,cpu=min(os.sched_getaffinity(0)),
                status="FEASIBLE",budget_s=60,continuation_seconds=15,continuation_wall_s=wall,
                parent_U=initial["U"],parent_routes=initial["routes"],
                terminal_U=terminal["U"],terminal_routes=terminal["routes"],last_s=terminal["elapsed_s"],
                search=counts,audit=audit)


def lane(items,core,out):
    os.sched_setaffinity(0,{core})
    sys.path.insert(0,str(budget.REF))
    import trial
    import v1_native
    import v2_arms
    from profit_neural import predict
    budget.install(trial,v2_arms)
    fixed=copy(v1_native._ready())
    combined=budget.load("controlled_combined",budget.ROOT/"round165_combined/main01/recipe.py")
    for row,seed in items:
        scope=fixed.access.Scope("budget-learning",frozenset({(0,"development",row["case"])}),
                                frozenset({"initialize","infer","search"}))
        with fixed.access.restricted_scope(scope):
            predict(fixed.model,dict(features=np.zeros((1,51,16),np.float32),
                    adjacency=np.zeros((1,51,51),np.float32),timestep=np.zeros(1,np.float32)))
            normal,fast=budget.kernel(row["N"])
            parent=budget.v2(row,seed,45,normal,fast,combined,False)
            if not parent["history"]:
                raise ValueError("No common parent under 45 seconds")
            arms=Random(seed+sum(map(ord,row["case"]))).sample(ARMS,len(ARMS))
            for arm in arms:
                r=continuation(trial,combined,row,parent,normal,fast,seed,arm,fixed.model)
                name=f"{row['case']}_{seed}_{arm}.json.gz"
                with gzip.open(out/name,"xt",encoding="utf-8") as f:
                    json.dump(r,f,allow_nan=False)
                print(name,r["terminal_U"],r["search"].get("heatmap_calls",0),flush=True)


def main():
    p=ArgumentParser(description=__doc__)
    p.add_argument("mode",choices=("learning_pilot","learning_pilot02","learning01"))
    p.add_argument("cores",nargs="+",type=int)
    p.add_argument("--lane",type=int)
    args=p.parse_args()
    rows=json.loads(budget.PANEL.read_text(encoding="utf-8"))
    items=[(r,seed) for r in rows if r["group"]=="XLTW" for seed in budget.SEEDS]
    if args.mode.startswith("learning_pilot"):
        items=[next(x for x in items if x[0]["N"]==n) for n in (100,500,1000)]
    Random(74711).shuffle(items)
    out=budget.HERE/args.mode
    if args.lane is not None:
        lane(items[args.lane::len(args.cores)],args.cores[args.lane],out)
        return
    out.mkdir()
    def launch(i):
        with (out/f"lane{i}.log").open("x",encoding="utf-8") as log:
            return subprocess.run([sys.executable,"-B",__file__,args.mode,*map(str,args.cores),"--lane",str(i)],
                                  stdout=log,stderr=subprocess.STDOUT).returncode
    with ThreadPoolExecutor(max_workers=len(args.cores)) as pool:
        codes=list(pool.map(launch,range(len(args.cores))))
    done=len(list(out.glob("*.json.gz")))
    total=3*len(items)
    (out/"receipt.json").write_text(json.dumps(dict(completed=done,expected=total,returncodes=codes)),encoding="utf-8")
    raise SystemExit(0 if done==total and not any(codes) else 1)


if __name__=="__main__":
    main()
