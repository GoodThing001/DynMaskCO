"""Paired, cold-cache, 60-second MASKCO reconstruction with frozen decoders."""
import sys
import time

from train import HERE, REPEAT, read, event
from panel_report import paired_summary


def number(case):
    return int(case.split("_")[1][1:])


class DistanceProvider:
    arm="DIST"

    def __init__(self,task):
        self.task=task
        self.matrix=None
        self.forward_seconds=0.

    def sync(self):
        pass

    def heatmap(self,task,routes,removed,variant,step):
        import numpy as np
        if self.matrix is None:
            self.matrix=-np.asarray(task.ins["distance"],dtype=np.float64)
        return self.matrix


def configuration(repeat):
    import xtw_adapter
    from experiment_scope import Scope
    dev=read(HERE/"development.json")
    xtw_adapter.install(dev)
    stage=read(HERE/"budget.json")["stage_A"]
    cases=sorted(dev["derived_instances"],key=number)
    if [number(c) for c in cases]!=stage["geometries"]:
        raise ValueError("Incorrect panel membership")
    archived=REPEAT/f"outputs/panel/training/f0_r{repeat}"
    train=read(archived/"training_plan.json")
    baseline=read(HERE/"checkpoints.json")[f"f0_r{repeat}"]
    candidate=HERE/f"train_{repeat}"
    complete=read(candidate/"completion.json")
    paths={"BASE":archived/"checkpoint","BALANCED":candidate/"checkpoint"}
    hashes={"BASE":baseline["metadata_sha256"],"BALANCED":complete["checkpoint_metadata_sha256"]}
    if complete["steps"]!=1440 or complete["reference_checkpoint"]!=hashes["BASE"]:
        raise ValueError("Matched training job is incomplete")
    tasks=[dict(case=c,fold=0,role="train") for c in train["cases"]]
    allowed=[dict(case=c,fold=0,role="validation") for c in cases]+[tasks[0]]
    artifacts=[dict(path=str(path/"checkpoint.json"),kind="checkpoint",tasks=tasks,sha256=hashes[arm]) for arm,path in paths.items()]
    scope=Scope.from_dict(dict(schema="static-profit-scope-v1",status="ACTIVE_ACCESS_POLICY",
        scope_id="paired-reconstruction-"+str(repeat),operations=["search","infer","initialize","warmup"],
        allowed=allowed,artifacts=artifacts))
    return cases,paths,scope,tasks[0]["case"]


def neural_provider(arm,models,seed):
    from diagnostics import Provider
    return Provider(arm,models[arm],models[arm],seed=seed)


def load_models(paths,case,repeat):
    import jax
    from profit_core import ProfitTask,partial_batch
    from profit_neural import load_checkpoint,CompiledPredictor,predict
    warm=ProfitTask(case,fold=0,role="train")
    batch,_=partial_batch(warm,warm.initial(),tuple(range(1,11)),"maskco_base")
    models={}
    loads={}
    for arm,path in paths.items():
        start=time.perf_counter()
        trainer,meta=load_checkpoint(path)
        if meta["steps"]!=1440 or meta["model"]!=dict(variant="maskco_base",profile="maskco_256",seed=2000+10*repeat):
            raise ValueError("Wrong checkpoint")
        pred=CompiledPredictor(trainer.model)
        jax.block_until_ready(pred.state)
        models[arm]=pred
        del trainer
        tick=time.perf_counter()
        predict(pred,batch)
        loads[arm]=dict(load_s=tick-start,warm_s=time.perf_counter()-tick,train_case=case)
    return models,loads


def run_cell(case,seed,arm,models):
    from profit_core import ProfitTask
    from timed_search import guided_search
    task=ProfitTask(case,fold=0,role="validation")
    provider=DistanceProvider(task) if arm=="DIST" else neural_provider(arm,models,seed)
    cpu=time.process_time()
    result=guided_search(task,provider,"maskco_base",seconds=60,iterations=1_000_000,seed=seed,remove_count=10,topk=8)
    used_cpu=time.process_time()-cpu
    info=task.route.cache_info()
    if (result["failure"] or result["anytime"]["60"]["status"]!="VALID" or not result["selected_incumbent_in_budget"] or result["status"]!="BUDGET_EXHAUSTED"):
        raise ValueError("Incomplete timed cell: "+str((result["status"],result["failure"])))
    inc=result["anytime"]["60"]["incumbent"]
    fresh=ProfitTask(case,fold=0,role="validation")
    test=fresh.evaluate(inc["routes"],audit=True)
    value=test["net_benefit_U"]
    if not test["independently_audited"] or abs(inc["score"]["net_benefit_U"]-value)>1e-6 or abs(value-result["final"]["net_benefit_U"])>1e-6:
        raise ValueError("Cold independent endpoint audit differs")
    return dict(status="AUDITED",case=case,seed=seed,arm=arm,U=value,initial_U=result["initial"]["net_benefit_U"],
                routes=inc["routes"],selected_s=inc["elapsed_s"],initial_routes=result["history"][0]["routes"],
                iterations=result["iterations"],attempts=len(result["attempts"]),operators=result["operator_counts"],
                requests=info.hits+info.misses,misses=info.misses,closing_audit_routes=len(inc["routes"]),
                cpu_s=used_cpu,forward_s=provider.forward_seconds,timing=result["timing"],
                endpoint_audit=test,forwards=0 if arm=="DIST" else len(result["attempts"]))


def mechanism(task,case,reference,seed,models):
    import numpy as np
    from profit_search import insertion_options, InsertionIndex,remove_customers,repair
    from profit_core import partial_batch
    routes=tuple(tuple(r) for r in reference["routes"])
    original=task.evaluate(routes,audit=True)["net_benefit_U"]
    if abs(original-reference["score"])>1e-6:
        raise ValueError("Archived reference could not be independently reproduced")
    mask=tuple(int(x) for x in np.random.default_rng(seed).choice(np.arange(1,101),10,replace=False))
    batch,_=partial_batch(task,routes,mask,"maskco_base")
    partial=remove_customers(routes,mask)
    targets=batch["targets"][0]; hidden=(batch["adjacency"][0]==0)*targets
    hidden[0]=0
    options={i:insertion_options(task,partial,i,heatmap=None) for i in mask}
    rows=[]
    for arm in ("BASE","BALANCED","DIST"):
        provider=DistanceProvider(task) if arm=="DIST" else neural_provider(arm,models,seed)
        heat=provider.heatmap(task,routes,mask,"maskco_base",0)
        allowed=np.array(heat,copy=True)
        np.fill_diagonal(allowed,-np.inf)
        top=np.argsort(-allowed,axis=1,kind="stable")[:,:2]
        mass=float(np.take_along_axis(hidden,top,axis=1).sum())
        ix=InsertionIndex(task,partial,heat,8,fallback=False)
        hits=eligible=single_best=0
        for i in mask:
            all_positions=[x for x in options[i] if x[1]<len(partial)]
            if not all_positions:continue
            eligible+=1
            best=all_positions[0][0]
            single_best+=int(options[i][0][1]==len(partial))
            shortlist=[x for x in ix.options(i) if x[1]<len(partial)]
            hits+=int(any(abs(x[0]-best)<=1e-7 for x in shortlist))
        fixed=repair(task,partial,mask,heatmap=heat,topk=8,regret=True,implementation="vectorized",fallback=False)
        repaired=task.evaluate(fixed,audit=True)["net_benefit_U"]
        rows.append(dict(case=case,seed=seed,arm=arm,hidden_hit_mass=mass,hidden_total_mass=float(hidden.sum()),
                         economic_hits=hits,economic_eligible=eligible,singleton_best_among_eligible=single_best,
                         repair_U=repaired,reference_U=original,forward_s=provider.forward_seconds))
    return rows


def run(stage):
    import jax
    from experiment_scope import restricted_scope
    from fixed_repeat import save
    from timed_search import single_cpu_guard
    repeat=0 if stage=="A" else 1
    if repeat and not read(HERE/"A/summary.json")["pass_gate"]:
        raise ValueError("Stage B requires complete passing A")
    single_cpu_guard()
    if jax.default_backend()!="gpu":
        raise RuntimeError("Registered inference backend required")
    jax.config.update("jax_default_matmul_precision","highest")
    cases,paths,scope,warmcase=configuration(repeat)
    from profit_core import ProfitTask
    out=HERE/stage
    out.mkdir(exist_ok=False)
    started=time.perf_counter()
    budget=read(HERE/"budget.json")
    arms=budget["stage_"+stage]["arms"]
    seeds=budget["stage_A"]["search_seeds"]
    with restricted_scope(scope):
        models,loads=load_models(paths,warmcase,repeat)
        event(out,"models_ready",loads=loads)
        if stage=="A":
            refs=read(HERE/"references.json")
            diagnostics=[]
            for case in cases:
                for seed in seeds:
                    task=ProfitTask(case,fold=0,role="validation")
                    diagnostics.extend(mechanism(task,case,refs[case],seed,models))
            save(out/"mechanism.json",diagnostics)
            event(out,"mechanism_done",rows=len(diagnostics))
        rows=[]
        for ci,case in enumerate(cases):
            for si,seed in enumerate(seeds):
                offset=(ci+si)%len(arms)
                ordered=arms[offset:]+arms[:offset]
                if (ci+si)//len(arms)%2:ordered=list(reversed(ordered))
                for arm in ordered:
                    result=run_cell(case,seed,arm,models)
                    save(out/"cells"/f"{case}_{seed}_{arm}.json",result)
                    rows.append(result)
                    event(out,"cell",completed=len(rows),case=case,seed=seed,arm=arm)
        summary=paired_summary(rows,cases,seeds,arms)
        summary.update(wall_s=time.perf_counter()-started,cpu_s=time.process_time(),loads=loads)
        save(out/"summary.json",summary)
        event(out,"closed",passed=summary["pass_gate"])


if __name__=="__main__":
    run(sys.argv[1])
