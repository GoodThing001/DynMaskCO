"""Single submitted campaign for positive 60-second MASKCO profit over DIST."""
from collections import Counter
from contextlib import ExitStack
import datetime as dt
import json
from pathlib import Path
import sys
import time
import traceback
from unittest.mock import patch

import numpy as np

HERE=Path(__file__).resolve().parent
OLD=HERE.parent/"_maskco_reconstruction_balance_20261118"
sys.path.insert(0,str(OLD))
import panel
from train import REPEAT,read,event
from operators import make_slot_index,best_components,masked_relocation
from decisions import contrast
from base_inputs import BaseInferenceInputs

OUT=HERE/"out"
CFG=read(HERE/"protocol.json")


def save(path,record):
    path.parent.mkdir(parents=True,exist_ok=True)
    with path.open("x",encoding="utf8") as f:json.dump(record,f,indent=2,allow_nan=False)


def scope_for(cases):
    from experiment_scope import Scope
    p=REPEAT/"outputs/panel/training/f0_r0"
    archived=read(p/"training_plan.json")
    tasks=[dict(case=c,fold=0,role="train") for c in archived["cases"]]
    ck=read(OLD/"checkpoints.json")["f0_r0"]
    scope=Scope.from_dict(dict(schema="static-profit-scope-v1",status="ACTIVE_ACCESS_POLICY",scope_id="masked-repair-20261119",
       operations=["initialize","infer","search","warmup"],allowed=[dict(case=c,fold=0,role="validation") for c in cases]+[tasks[0]],
       artifacts=[dict(kind="checkpoint",path=str(p/"checkpoint/checkpoint.json"),sha256=ck["metadata_sha256"],tasks=tasks)]))
    return scope,p/"checkpoint",tasks[0]["case"]


class RepairProvider:
    def __init__(self,arm,model,distance_only):
        self.arm,self.model,self.distance_only=arm,model,distance_only
        self.inputs=None;self.distance=None;self.current=None;self.step=None
        self.forward_seconds=0.;self.forward_calls=0
        self.counts=Counter()

    def sync(self):
        if not self.distance_only:
            import jax
            jax.block_until_ready(self.model.state)

    def heatmap(self,task,routes,removed,variant,step):
        self.current=routes;self.step=step
        if self.distance_only:
            if self.distance is None:self.distance=-np.asarray(task.ins["distance"],dtype=np.float64)
            return self.distance
        from profit_neural import predict
        started=time.perf_counter()
        if self.inputs is None:self.inputs=BaseInferenceInputs(task)
        logits=predict(self.model,self.inputs.build(routes,removed))
        self.forward_calls+=1
        shifted=logits-logits.max(axis=1,keepdims=True)
        heat=shifted-np.log(np.exp(shifted).sum(axis=1,keepdims=True))
        self.forward_seconds+=time.perf_counter()-started
        return heat


def setup_operators(stack,p,op):
    import timed_search
    import profit_search
    original=profit_search.InsertionIndex
    if op=="SLOT":
        class BoundSlot:
            actual=None
            def __new__(cls,task,*args,**kwargs):
                if cls.actual is None:
                    cls.actual=make_slot_index(original,np.asarray(task.ins["distance"],dtype=float))
                return cls.actual(task,*args,**kwargs)
        stack.enter_context(patch.object(profit_search,"InsertionIndex",BoundSlot))
        return
    original_repair=timed_search.repair
    def finish_repair(task,partial,removed,**kw):
        rebuilt=original_repair(task,partial,removed,**kw)
        def value(r):return task.route(r).net_benefit
        solution,excess,groups=best_components(p.current,rebuilt,value)
        p.counts["recombined_calls"]+=1
        p.counts["multi_component"]+=int(groups>=2)
        p.counts["strictly_better_than_both"]+=int(excess>1e-7)
        if op=="LOCAL" and p.step%16==0:
            solution,gain,attempts=masked_relocation(task,solution,removed,min(kw["deadline"],time.perf_counter()+.065))
            p.counts["relocation_calls"]+=1;p.counts["relocations_tested"]+=attempts;p.counts["relocations_improving"]+=int(gain>1e-7)
        return solution
    stack.enter_context(patch.object(timed_search,"repair",finish_repair))


def cell(case,seed,arm,model,locked):
    if arm in ("DIST","BASE"):
        return panel.run_cell(case,seed,arm,{"BASE":model})
    distance_only=arm=="DIST_MATCHED"
    op=locked if distance_only else arm
    p=RepairProvider(arm,model,distance_only)
    with ExitStack() as stack:
        setup_operators(stack,p,op)
        stack.enter_context(patch.object(panel,"neural_provider",lambda *args:p))
        r=panel.run_cell(case,seed,arm,{})
    r.update(forwards=p.forward_calls,mechanism=dict(p.counts),candidate_operator=op,neural=not distance_only)
    return r


def fixed(cases,model):
    from profit_core import ProfitTask
    import profit_search
    refs=read(OLD/"references.json")
    results=[]
    for case in cases:
        task=ProfitTask(case,fold=0,role="validation")
        r=refs[case];original=tuple(tuple(x) for x in r["routes"])
        if abs(task.evaluate(original,audit=True)["net_benefit_U"]-r["score"])>1e-6:raise ValueError("Reference differs")
        p=RepairProvider("SLOT",model,False)
        for seed in CFG["dev_seeds"]:
            mask=tuple(map(int,np.random.default_rng(seed).choice(np.arange(1,101),10,replace=False)))
            heat=p.heatmap(task,original,mask,"maskco_base",0)
            partial=profit_search.remove_customers(original,mask)
            record=dict(case=case,seed=seed,mask=mask)
            for arm in ("BASE","SLOT"):
                stats={}
                with ExitStack() as stack:
                    if arm=="SLOT":setup_operators(stack,p,"SLOT")
                    routes=profit_search.repair(task,partial,mask,heatmap=heat,topk=8,regret=True,implementation="vectorized",stats=stats,fallback=False)
                record[arm]=dict(routes=routes,score=task.evaluate(routes,audit=True),counts=stats)
            results.append(record)
    save(OUT/"mechanism.json",results)
    event(OUT,"fixed_done",blocks=len(results))


def run_stage(stage,cases,seeds,arms,candidate,model):
    from experiment_scope import restricted_scope
    rows=[]
    scope,_,_=scope_for(cases)
    remaining=(dt.datetime.fromisoformat(CFG["deadline_utc"])-dt.datetime.now(dt.timezone.utc)).total_seconds()
    if remaining<60.5*len(cases)*len(seeds)*len(arms)+30:return None
    event(OUT,"stage_start",stage=stage,arms=arms,units=len(cases)*len(seeds)*len(arms))
    with restricted_scope(scope):
        for ci,case in enumerate(cases):
            for si,seed in enumerate(seeds):
                shift=(ci+si)%len(arms)
                ordered=arms[shift:]+arms[:shift]
                if (ci+si)//len(arms)%2:ordered=list(reversed(ordered))
                for arm in ordered:
                    tag=f"{stage}_{case}_{seed}_{arm}"
                    event(OUT,"cell_start",stage=stage,cell=tag,completed=len(rows))
                    result=cell(case,seed,arm,model,candidate)
                    result.update(stage=stage)
                    save(OUT/"cells"/(tag+".json"),result);rows.append(result)
                    event(OUT,"cell_done",stage=stage,cell=tag,completed=len(rows))
    main=contrast(rows,candidate,"DIST",cases,seeds)
    extra={a:contrast(rows,candidate,a,cases,seeds) for a in arms if a not in (candidate,"DIST")}
    result=dict(stage=stage,status="COMPLETE",candidate=candidate,units=len(rows),main=main,secondary=extra)
    save(OUT/(stage+".json"),result)
    event(OUT,"stage_closed",stage=stage,delta=main["mean_delta_U"],passed=main["passed"])
    return result


def run():
    import jax
    import xtw_adapter
    from timed_search import single_cpu_guard
    from experiment_scope import restricted_scope
    single_cpu_guard()
    if jax.default_backend()!="gpu":raise RuntimeError("GPU inference backend")
    jax.config.update("jax_default_matmul_precision","highest")
    entries=read(HERE/"inputs.json")
    xtw_adapter.install(entries)
    names={panel.number(c):c for c in entries["derived_instances"]}
    dev=[names[k] for k in CFG["dev"]]
    scope,path,warm=scope_for(dev)
    with restricted_scope(scope):
        models,loading=panel.load_models({"BASE":path},warm,0)
        model=models["BASE"]
        save(OUT/"model.json",dict(metadata=read(OLD/"checkpoints.json")["f0_r0"],loading=loading))
        fixed(dev,model)
    confirms=0;stages=[];decision="STOP_REGISTERED_CANDIDATES";winner=None
    for i,candidate in enumerate(CFG["ordered_candidates"]):
        stage="dev_"+candidate
        result=run_stage(stage,dev,CFG["dev_seeds"],CFG["development_arms"][i],candidate,model)
        if result is None:decision="STOP_TIME_BUDGET";break
        stages.append(stage)
        if not result["main"]["passed"]:continue
        if confirms==len(CFG["confirmation_panels"]):decision="STOP_CONFIRMATION_PANELS";break
        confirm=[names[k] for k in CFG["confirmation_panels"][confirms]]
        save(OUT/f"lock_{confirms+1}.json",dict(candidate=candidate,trigger=stage,confirm_cases=confirm,seeds=CFG["confirm_seeds"][confirms],utc=dt.datetime.now(dt.timezone.utc).isoformat()))
        stage=f"check_{confirms+1}_{candidate}"
        result=run_stage(stage,confirm,CFG["confirm_seeds"][confirms],[candidate,"DIST","DIST_MATCHED"],candidate,model)
        if result is None:decision="STOP_TIME_BUDGET";break
        confirms+=1;stages.append(stage)
        if result["main"]["passed"]:
            winner=candidate;decision="POSITIVE_OVER_DIST_CONFIRMED";break
    save(OUT/"close.json",dict(decision=decision,selected=winner,stages=stages,closed_utc=dt.datetime.now(dt.timezone.utc).isoformat(),
             cpu_s=time.process_time(),cells=len(list((OUT/"cells").glob("*.json")))))
    event(OUT,"closed",decision=decision)


if __name__=="__main__":
    OUT.mkdir(exist_ok=False)
    try:run()
    except BaseException:
        save(OUT/"failure.json",dict(error=traceback.format_exc(),cpu_s=time.process_time(),
             completed_cells=len(list((OUT/"cells").glob("*.json")))))
        raise

