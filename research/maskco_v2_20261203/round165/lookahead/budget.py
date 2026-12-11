"""Use a learned value of a strict eight-customer rollout to allocate at most 64 calls."""
from importlib.util import module_from_spec,spec_from_file_location
from pathlib import Path
import json
import gzip
from time import perf_counter
from unittest.mock import patch

HERE=Path(__file__).resolve().parent
spec=spec_from_file_location("horizon_experiment",HERE/"experiment.py")
ex=module_from_spec(spec)
spec.loader.exec_module(ex)
import numpy as np
import pandas as pd
from rollout import portfolio



def main():
    import psutil,v1_native
    p=psutil.Process()
    p.cpu_affinity([p.cpu_affinity()[0]])
    out=HERE/"budget01"
    out.mkdir(exist_ok=True)
    model=ex.load_model()
    data={f.stem:dict(np.load(f)) for f in (HERE/"labels").glob("*.npz")}
    records=[]
    for case in [*data,"full"]:
        for arm,k in (("economic",33),("heat",41)):
            weights=ex.train([d for c,d in data.items() if c!=case],k,positive_value=True)
            np.savez_compressed(out/f"{case}_{arm}.npz",**weights)
    src=ex.ROOT/"research/paper_preparation_20261023/bottleneck_plan/maskco_masked_reconstruction_20261118/inference_inputs"
    for row in ex.panel():
        case=row["case"]
        for seed in (74061,74062):
            for arm in ("random","ties","economic","heat"):
                params=dict(np.load(out/f"{case}_{arm}.npz")) if arm in ("economic","heat") else None
                scope=ex.Scope("round165-lookahead-allocation",frozenset({(0,"development",case)}),frozenset({"initialize","infer"}))
                task=ex.ProjectionTask(row)
                d=np.asarray(task.ins["distance"])
                with ex.restricted_scope(scope),patch.object(v1_native,"ASSETS",src):
                    tick=perf_counter()
                    routes,stats=portfolio(task,d,arm,seed,model if arm=="heat" else None,params)
                    wall=perf_counter()-tick
                rec=dict(case=case,mother=row["mother"],source=row["source"],seed=seed,arm=arm,wall_s=wall,
                         U=ex.ProjectionTask(row).evaluate(routes,audit=True)["net_benefit_U"],**stats)
                with gzip.open(out/f"{case}_{seed}_{arm}.json.gz","wt") as f:
                    json.dump(dict(**rec,routes=routes),f)
                records.append(rec)
        print(case,flush=True)
    a=pd.DataFrame(records)
    a.to_csv(out/"endpoints.csv",index=False)
    old=pd.read_csv(HERE/"construct01/endpoints.csv")
    tab=a.groupby(["source","mother","arm"]).U.mean().unstack()
    tab["greedy"]=old[old.arm=="greedy"].set_index(["source","mother"]).U
    decisions=[]
    comparisons=[]
    for arm in ("economic","heat"):
        passed=True
        references=["random","ties","greedy"]+(["economic"] if arm=="heat" else [])
        for ref in references:
            diff=tab[arm]-tab[ref]
            strata=diff.groupby("source").mean().to_dict()
            wins=int((diff>.01).sum())
            comparisons.append(dict(arm=arm,ref=ref,delta_U=diff.mean(),wins=wins,**strata))
            passed &= min(strata.values())>0 and wins>=5
        if passed:
            decisions.append(arm)
    (out/"decision.json").write_text(json.dumps(dict(selected=decisions,comparisons=comparisons),indent=2))
    print(decisions)


if __name__=="__main__":
    main()
