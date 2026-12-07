"""Equal-work replay and common-mask strict insertion comparison on development cases."""
from contextlib import ExitStack
import json
import math
from pathlib import Path
from statistics import mean
import sys
import time

import numpy as np

HERE=Path(__file__).resolve().parent
OLD=HERE.parents[1]/"_maskco_cross_dataset_20261119"
sys.path.insert(0,str(OLD))
import compare as study

def read(p):return json.loads(p.read_text())
def prior(case,seed,arm):return read(OLD/"crossmain01/cells"/f"{case}_{seed}_{arm}.json")

def fixed_path(core,locked,policy,case,seed,baseline,work):
    import timed_search
    task=core.ProfitTask(case,fold=0,role="validation")
    provider=locked.RepairProvider("distance" if baseline else "neural",policy,baseline)
    with ExitStack() as stack:
        locked.setup_operators(stack,provider,"SLOT")
        result=timed_search.guided_search(task,provider,"maskco_base",seconds=400,iterations=work,seed=seed,remove_count=10,topk=8)
    if result["failure"] or result["iterations"]!=work:raise ValueError(str(result["failure"]))
    return dict(history=[(e["iteration"],e["score"]["net_benefit_U"]) for e in result["history"]],
                forward_s=provider.forward_seconds,forwards=provider.forward_calls,measured_s=result["timing"]["total_measured_s"],
                U=result["final"]["net_benefit_U"])

def opportunities(core,locked,model,case,seed,previous):
    import profit_search as ps
    task=core.ProfitTask(case,fold=0,role="validation")
    neural=locked.RepairProvider("N",model,False);dist=-np.asarray(task.ins["distance"])
    idx=locked.make_slot_index(ps.InsertionIndex,-dist)
    records=[]
    for k,(name,routes) in enumerate(previous):
        routes=tuple(tuple(r) for r in routes)
        incumbent=task.evaluate(routes,audit=True)["net_benefit_U"]
        rng=np.random.default_rng(900000+seed+100*k)
        for _ in range(3):
            mask=tuple(map(int,rng.choice(np.arange(1,101),10,False)))
            part=ps.remove_customers(routes,mask)
            heat=neural.heatmap(task,routes,mask,"maskco_base",0)
            gold=[ps.insertion_options(task,part,j)[0][0] for j in mask]
            arms={}
            for a,h in (("SLOT",heat),("DIST_SLOT",dist)):
                index=idx(task,part,h,8,math.inf,None,False)
                regrets=[max(0.,target-index.options(j)[0][0]) for j,target in zip(mask,gold)]
                with ExitStack() as stack:
                    locked.setup_operators(stack,neural,"SLOT")
                    repaired=ps.repair(task,part,mask,heatmap=h,topk=8,regret=True,implementation="vectorized",fallback=False)
                value=task.evaluate(repaired,audit=True)["net_benefit_U"]
                arms[a]=dict(regret=mean(regrets),hits=sum(v<1e-7 for v in regrets),raw_gain=value-incumbent,retained_gain=max(0.,value-incumbent))
            records.append(dict(anchor=name,**arms))
    return records

def run(case,seed):
    access,core,src,locked=study.setup("SLOT")
    model,scope=study.load("SLOT",access,core,src,locked,case)
    old_n=prior(case,seed,"SLOT");old_d=prior(case,seed,"DIST_SLOT")
    k=old_n["iterations"];entry=old_d["iterations"]
    with access.restricted_scope(scope):
        n=fixed_path(core,locked,model,case,seed,False,k+1)
        d=fixed_path(core,locked,None,case,seed,True,max(k+1,entry+1 if seed==1000 else 0))
        def at(run,work):return max(v for i,v in run["history"] if i<=work)
        candidates=[i for i in (k,k+1) if abs(at(n,i)-old_n["U"])<=1e-6]
        if not candidates:raise ValueError(f"Neural path mismatch {case}/{seed}: {old_n['U']}, {at(n,k)}, {at(n,k+1)}")
        if seed==1000 and min(abs(at(d,i)-old_d["U"]) for i in (entry,entry+1))>1e-6:
            raise ValueError(f"Distance path mismatch {case}/{seed}")
        work=candidates[0]
        anchors=(("initial",old_n["initial_routes"]),("distance_terminal",old_d["routes"]),("neural_terminal",old_n["routes"]))
        blocks=opportunities(core,locked,model,case,seed,anchors)
    return dict(case=case,seed=seed,count=work,dist_count=entry,neural_time=n["measured_s"],forward_time=n["forward_s"],
                original_gap=old_n["U"]-old_d["U"],equal_work_gain=old_n["U"]-at(d,work),distance_extra=old_d["U"]-at(d,work),
                ambiguous_extra_step_U=at(d,k+1)-at(d,k) if len(candidates)==2 else 0.,distance_replay_checked=seed==1000,common_masks=blocks)

if __name__=="__main__":
    i=int(sys.argv[1]);b=read(HERE/"phase.json")["blocks"][i]
    result=run(b["case"],b["seed"])
    (HERE/"out"/f"{i}.json").write_text(json.dumps(result,allow_nan=False))
