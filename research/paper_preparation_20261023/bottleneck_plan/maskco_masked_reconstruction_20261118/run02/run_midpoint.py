"""Evaluate one preregistered decoder fallback after the loss-screen business stop."""
from pathlib import Path
import sys
import time
from unittest.mock import patch

LOCAL=Path(__file__).resolve().parent
sys.path.insert(0,str(LOCAL.parent))
import panel
from midpoint import MidpointProvider,assess,bind_decoder
from train import HERE,read,event


def fixed_repair(case,seed,arm,reference,model):
    import numpy as np
    from profit_core import ProfitTask
    from profit_search import remove_customers,repair
    task=ProfitTask(case,fold=0,role="validation")
    routes=tuple(tuple(r) for r in reference["routes"])
    if abs(task.evaluate(routes,audit=True)["net_benefit_U"]-reference["score"])>1e-6:
        raise ValueError("Mismatched reference score")
    mask=tuple(int(i) for i in np.random.default_rng(seed).choice(np.arange(1,101),10,replace=False))
    part=remove_customers(routes,mask)
    provider=MidpointProvider(arm,model,record_prefix=True)
    with bind_decoder(provider):
        heat=provider.heatmap(task,routes,mask,"maskco_base",0)
        final=repair(task,part,mask,heatmap=heat,topk=8,regret=True,implementation="vectorized",fallback=False)
    if provider.first_calls!=1 or provider.second_calls!=int(arm!="SINGLE") or provider.prefix is None:
        raise ValueError("Fixed repair did not consume its registered forwards")
    return dict(case=case,seed=seed,arm=arm,prefix=provider.prefix,routes=final,
                U=task.evaluate(final,audit=True)["net_benefit_U"],reference_U=reference["score"])


def run():
    import jax
    from experiment_scope import restricted_scope
    from timed_search import single_cpu_guard
    from fixed_repeat import save
    a=read(HERE/"A/summary.json")
    if a["status"]!="COMPLETE" or a["pass_gate"] or (HERE/"train1.reserved").exists():
        raise ValueError("Decoder alternative requires a complete loss-screen business stop")
    spec=read(LOCAL/"plan.json")
    single_cpu_guard()
    if jax.default_backend()!="gpu":raise RuntimeError("GPU inference backend required")
    jax.config.update("jax_default_matmul_precision","highest")
    cases,paths,scope,warm=panel.configuration(0)
    out=LOCAL/"outputs"
    out.mkdir(exist_ok=False)
    start=time.perf_counter()
    seeds=spec["search_seeds"];arms=spec["arms"]
    refs=read(HERE/"references.json")
    if [panel.number(c) for c in cases]!=spec["geometries"]:
        raise ValueError("Unregistered geometry")
    with restricted_scope(scope):
        models,loads=panel.load_models({"BASE":paths["BASE"]},warm,0)
        model=models["BASE"]
        result=[]
        for c in cases:
            for s in seeds:
                triple=[fixed_repair(c,s,arm,refs[c],model) for arm in arms]
                if any(v["prefix"]!=triple[0]["prefix"] for v in triple):
                    raise ValueError("Five placements before the intervention differ")
                if triple[0]["routes"]!=triple[1]["routes"]:
                    raise ValueError("Sham forward changed fixed repair")
                result.extend(triple)
        save(out/"mechanism.json",result)
        event(out,"fixed_controls_passed",blocks=len(result)//3)
        rows=[]
        for ci,c in enumerate(cases):
            for si,s in enumerate(seeds):
                shift=(ci+si)%3
                order=arms[shift:]+arms[:shift]
                if (ci+si)//3%2:order=list(reversed(order))
                for arm in order:
                    provider=MidpointProvider(arm,model)
                    with bind_decoder(provider),patch.object(panel,"neural_provider",lambda *args:provider):
                        r=panel.run_cell(c,s,arm,models)
                    if (r["attempts"]!=provider.first_calls or provider.second_calls>provider.first_calls
                        or provider.second_calls<r["iterations"]*int(arm!="SINGLE")):
                        raise ValueError("Decoder call accounting differs")
                    r.update(first_forwards=provider.first_calls,second_forwards=provider.second_calls,
                             forwards=provider.first_calls+provider.second_calls)
                    save(out/"cells"/f"{c}_{s}_{arm}.json",r)
                    rows.append(r)
                    event(out,"cell",completed=len(rows),case=c,seed=s,arm=arm)
        summary=assess(rows,cases,seeds)
        summary.update(wall_s=time.perf_counter()-start,cpu_s=time.process_time(),loads=loads)
        save(out/"summary.json",summary)
        event(out,"closed",passed=summary["pass_gate"])


if __name__=="__main__":
    run()

