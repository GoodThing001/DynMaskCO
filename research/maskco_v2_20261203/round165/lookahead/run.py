"""Full, fixed-budget comparison of independently computed cold-chain openings."""
from concurrent.futures import ThreadPoolExecutor
from importlib.util import module_from_spec,spec_from_file_location
from pathlib import Path
import json
import os
from random import Random
import subprocess
import sys
from time import perf_counter
from unittest.mock import patch
import numpy as np

HERE=Path(__file__).resolve().parent
STUDIES=HERE.parents[1]
sys.path.insert(0,str(STUDIES/"round165_reference/main01"))
SEEDS=(74061,74062)


def blocks():
    import trial
    return [(r,s) for r in trial.panel() if r["N"]==500 for s in SEEDS]


def lane(batch,index):
    import trial
    row,seed=blocks()[index]
    config=json.loads((HERE/"online_methods.json").read_text())
    spec=spec_from_file_location("registered_combination",STUDIES/"round165_combined/main01/recipe.py")
    recipe=module_from_spec(spec)
    spec.loader.exec_module(recipe)
    from rollout import Constructor,portfolio
    from contextlib import nullcontext
    ready=None
    if any(a.endswith("heat") for a in config["arms"]):
        from profit_neural import predict
        ready=trial.v1_native._ready()
        scope=ready.access.Scope("round165-horizon",frozenset({(0,"development",row["case"])}),
                                 frozenset({"initialize","infer"}))
        with ready.access.restricted_scope(scope):
            predict(ready.model,dict(features=np.zeros((1,51,16),np.float32),
                    adjacency=np.zeros((1,51,51),np.float32),timestep=np.zeros(1,np.float32)))
    recipe.operators(500,True)
    original=trial.economic
    for arm in Random(74060+index).sample(config["arms"],len(config["arms"])):
        params={k:np.asarray(v) for k,v in config["weights"][arm][row["case"]].items()} if arm in config["weights"] else None
        model=ready.model if arm.endswith("heat") else None
        def make(task,distance,original_model=None,**settings):
            if arm=="distance":
                return original(task,distance,None,**settings)
            if arm.startswith("nominate_"):
                return portfolio(task,distance,arm.removeprefix("nominate_"),seed,model,params)
            mode={"analytic":"greedy","verify8":"oracle"}.get(arm,arm)
            solver=Constructor(task,distance,mode,model,params)
            routes=solver.build()
            return routes,dict(candidates=solver.prices,counterfactual_prices=solver.counter_prices,
                               changed=solver.switched,executed=solver.executed,heatmap_s=solver.prior.seconds if solver.prior else 0.)
        tick=perf_counter()
        with (ready.access.restricted_scope(scope) if model else nullcontext()),patch.object(trial,"economic",make):
            result=recipe.solve({k:row[k] for k in trial.RAW_FIELDS},"reuse_spatial18",seed,cap=60)
        result.update(arm=arm,core=list(os.sched_getaffinity(0)),time_policy="fixed",through_replay_s=perf_counter()-tick)
        trial.write_result(HERE/batch/f"{row['case']}_{seed}_{arm}.json.gz",result)
        print(row["case"],seed,arm,round(result["terminal_U"],3),flush=True)


def main(batch,cores):
    out=HERE/batch
    out.mkdir()
    def worker(j):
        for index in range(j,len(blocks()),len(cores)):
            with (out/f"block{index:03}.log").open("x") as f:
                subprocess.run(["taskset","-c",str(cores[j]),sys.executable,"-B",str(Path(__file__).resolve()),
                                "lane",batch,str(index)],stdout=f,stderr=subprocess.STDOUT,check=True)
    with ThreadPoolExecutor(len(cores)) as executor:
        list(executor.map(worker,range(len(cores))))


if __name__=="__main__":
    if sys.argv[1]=="lane":
        lane(sys.argv[2],int(sys.argv[3]))
    else:
        main(sys.argv[1],list(map(int,sys.argv[2:])))
