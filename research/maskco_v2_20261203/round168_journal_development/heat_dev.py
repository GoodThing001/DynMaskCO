"""Compare four first openings on two previously used development mothers."""
import argparse
from contextlib import nullcontext
import json
import os
from random import Random
from time import perf_counter
from unittest.mock import patch

os.environ["JAX_PLATFORMS"]="cpu"
import numpy as np

from exact_panel import HERE, solve, trial
import construct
import experiment_scope as access
from profit_neural import CompiledPredictor, load_checkpoint, predict


def candidate(mother_index,cpu,seconds):
    path=HERE.parent/"external_scale01/panel.json"
    panel=json.loads(path.read_text(encoding="utf-8"))
    choices=[next(r for r in panel if r["source"]==source and r["N"]==100) for source in ("GH","XLTW")]
    row=choices[mother_index]
    block=HERE / ("heat_development" if seconds==60 else "heat_setup")
    block.mkdir(exist_ok=True)
    seed=74431
    options=("nearest","screened_economic","screened_heat","screened_permuted")
    checkpoint=(HERE.parent/"round142/deployment01/bundle/research/maskco_v2_20261203/round142/v1/f0_r0")
    trial.v1_native.ASSETS=checkpoint.parent
    record=json.loads((checkpoint/"checkpoint.json").read_text(encoding="utf-8"))
    checkpoint_scope=access.Scope.from_dict({"schema":"static-profit-scope-v1","status":"ACTIVE_ACCESS_POLICY",
        "scope_id":"round168-open-heat-development","operations":["initialize","warmup","infer","search"],
        "allowed":[record["metadata"]["task"]],
        "artifacts":[{"kind":"checkpoint","path":str(checkpoint/"checkpoint.json"),
                      "sha256":trial.v1_native.CHECKPOINT_SHA,"tasks":record["metadata"]["training_tasks"]}]})
    with solve.on_cpu(cpu):
        library=solve.kernel(solve.binary(100),True)
        trial.sized_evaluator(100)
        trial.nearest_constructor(100)
        with access.restricted_scope(checkpoint_scope):
            trainer,meta=load_checkpoint(checkpoint)
            if meta["steps"]!=1440 or meta["model"]["seed"]!=2000:
                raise ValueError("Unexpected frozen checkpoint")
            model=CompiledPredictor(trainer.model)
            predict(model,dict(features=np.zeros((1,51,16),np.float32),adjacency=np.zeros((1,51,51),np.float32),
                               timestep=np.zeros(1,np.float32)))
        scope=access.Scope("round168-external-development",frozenset({(0,"development",row["case"])}),
                           frozenset({"initialize","infer","search"}))
        for arm in Random(seed+mother_index).sample(options,len(options)):
            path=block/f"{row['case']}_{arm}.json.gz"
            if path.exists():
                continue
            first=True
            stats={}
            rng=np.random.default_rng(seed+155)
            refresh=construct.LocalPrior.refresh
            ordinary=trial.economic

            def starting(task,dist,model_arg=None,**kwargs):
                nonlocal first
                if not first:
                    return ordinary(task,dist,model_arg,**kwargs)
                first=False
                if arm=="nearest":
                    return trial.nearest(task),{}
                result=ordinary(task,dist,model if arm in options[2:] else None,
                                **(kwargs|dict(screened=True,visible_quota=16)))
                stats.update(result[1])
                return result

            def shuffle(prior,*args):
                refresh(prior,*args)
                start=perf_counter()
                selected=np.r_[0,rng.permutation(np.arange(1,len(prior.edge)))]
                prior.edge=prior.edge[np.ix_(selected,selected)]
                prior.seconds+=perf_counter()-start

            raw={key:row[key] for key in trial.RAW_FIELDS}
            with (access.restricted_scope(scope), patch.object(trial,"economic",starting),
                  patch.object(construct.LocalPrior,"refresh",shuffle) if arm=="screened_permuted" else nullcontext()):
                recipe="dual_economic" if seconds==60 else "economic"
                result=trial.solve(raw,recipe,seed,seconds,library,None)
            result.update(arm=arm,cpu=cpu,screening=stats,seed=seed)
            verifier=trial.ProjectionTask(raw)
            for event in result["history"]:
                score=verifier.evaluate(event["routes"],audit=True)["net_benefit_U"]
                if abs(score-event["U"])>1e-6 or event["elapsed_s"]>seconds:
                    raise ValueError("An accepted result fails source replay")
            trial.write_result(path,result)
            print(row["case"],arm,result.get("construct_U"),result.get("terminal_U"),flush=True)


if __name__=="__main__":
    parser=argparse.ArgumentParser(description=__doc__)
    parser.add_argument("mother",type=int,choices=(0,1))
    parser.add_argument("--cpu",type=int,default=6)
    parser.add_argument("--seconds",type=float,default=60.)
    args=parser.parse_args()
    candidate(args.mother,args.cpu,args.seconds)
