"""One mid-repair conditional forward with a matched same-input replay control."""
from contextlib import contextmanager
import time

import numpy as np


class MidpointProvider:
    def __init__(self,arm,model,*,record_prefix=False):
        if arm not in ("SINGLE","REPLAY","REFRESH"):
            raise ValueError("Unknown decoder")
        self.arm=arm
        self.model=model
        self.record_prefix=record_prefix
        self.forward_seconds=0.
        self.first_calls=0
        self.second_calls=0
        self.prefix=None

    def sync(self):
        import jax
        jax.block_until_ready(self.model.state)

    def predict_heat(self,batch):
        from profit_neural import predict
        logits=predict(self.model,batch)
        shifted=logits-logits.max(axis=1,keepdims=True)
        return shifted-np.log(np.exp(shifted).sum(axis=1,keepdims=True))

    def heatmap(self,task,routes,removed,variant,step):
        from profit_core import partial_batch
        started=time.perf_counter()
        self.first_calls+=1
        self.index_calls=0
        self.removed=tuple(removed)
        self.task=task
        self.first_batch,_=partial_batch(task,routes,removed,variant)
        self.matrix=self.predict_heat(self.first_batch)
        self.forward_seconds+=time.perf_counter()-started
        return self.matrix

    def for_partial(self,routes):
        self.index_calls+=1
        if self.index_calls!=6:
            return self.matrix
        if self.record_prefix:
            self.prefix=tuple(tuple(r) for r in routes)
        if self.arm=="SINGLE":
            return self.matrix
        from profit_core import partial_batch
        started=time.perf_counter()
        visible={i for r in routes for i in r}
        pending=tuple(i for i in self.removed if i not in visible)
        if len(pending)!=5:
            raise ValueError("Second forward must follow exactly five placements")
        # Singleton placeholders supply coverage to the existing batch constructor.
        # Masking all pending customers removes every placeholder edge from its inputs.
        witness=tuple(routes)+tuple((i,) for i in pending)
        updated,_=partial_batch(self.task,witness,pending,"maskco_base")
        self.second_calls+=1
        self.matrix=self.predict_heat(updated if self.arm=="REFRESH" else self.first_batch)
        self.forward_seconds+=time.perf_counter()-started
        return self.matrix


@contextmanager
def bind_decoder(provider):
    import profit_search
    original=profit_search.InsertionIndex
    if provider.arm=="SINGLE" and not provider.record_prefix:
        yield
        return

    class MidpointIndex(original):
        def __init__(self,task,routes,heatmap,topk,deadline=float("inf"),stats=None,fallback=True):
            super().__init__(task,routes,provider.for_partial(routes),topk,deadline,stats,fallback)

    profit_search.InsertionIndex=MidpointIndex
    try:
        yield
    finally:
        profit_search.InsertionIndex=original


def assess(rows,cases,seeds):
    from statistics import mean
    arms=("SINGLE","REPLAY","REFRESH")
    lookup={(r["case"],r["seed"],r["arm"]):r for r in rows}
    if len(lookup)!=len(rows) or set(lookup)!={(c,s,a) for c in cases for s in seeds for a in arms}:
        raise ValueError("Incomplete decoder panel")
    if not all(r["status"]=="AUDITED" and r["selected_s"]<=60 for r in rows):
        raise ValueError("Missing in-budget audit")
    for case in cases:
        for seed in seeds:
            if any(lookup[case,seed,a]["initial_routes"]!=lookup[case,seed,"SINGLE"]["initial_routes"] for a in arms):
                raise ValueError("Initial solution differs across arms")
    def contrast(a,b):
        observations={(c,s):lookup[c,s,a]["U"]-lookup[c,s,b]["U"] for c in cases for s in seeds}
        geo={c:mean(observations[c,s] for s in seeds) for c in cases}
        seed_means={s:mean(observations[c,s] for c in cases) for s in seeds}
        wc,ws=min(observations,key=observations.get)
        return dict(mean_U=mean(geo.values()),positive=sum(v>1e-7 for v in geo.values()),geometries=geo,
                    seeds=seed_means,worst_block=[wc,ws,observations[wc,ws]])
    pairs={a+"-"+b:contrast(a,b) for a,b in (("REFRESH","REPLAY"),("REFRESH","SINGLE"),("REPLAY","SINGLE"))}
    passed=all(pairs[k]["mean_U"]>=bound and pairs[k]["positive"]>=7 and min(pairs[k]["seeds"].values())>0
               for k,bound in (("REFRESH-REPLAY",15.),("REFRESH-SINGLE",25.)))
    return dict(status="COMPLETE",pass_gate=passed,pairs=pairs,cells=len(rows),
                means={a:{k:mean(r[k] for r in rows if r["arm"]==a) for k in
                       ("U","iterations","forward_s","first_forwards","second_forwards","cpu_s")} for a in arms})

