"""Local no-model checks for insertion, recombination and selection."""
import ast
from itertools import product
import json
from pathlib import Path
from types import SimpleNamespace
import time

import numpy as np
from operators import slot_order,best_components,masked_relocation
from decisions import contrast

HERE=Path(__file__).resolve().parent


def run():
    for p in HERE.glob("*.py"):ast.parse(p.read_text(encoding="utf8"))
    neural=np.arange(12)[::-1]
    distance=np.arange(12)[::-1]
    indices,changed=slot_order(neural,distance,8,lambda j:j!=11)
    assert changed and list(indices)==[0,1,2,3,4,5,6,10]
    distance[7]=distance[10]
    assert not slot_order(neural,distance,8,lambda j:j!=11)[1]
    assert not slot_order(neural,distance,8,lambda j:False)[1]
    old=((1,2),(3,4),(5,),(6,7))
    new=((2,1),(3,),(4,5),(6,7))
    opts={r:i for r,i in zip(old+new,(1,5,5,2,7,1,2,2))}
    combo,excess,parts=best_components(old,new,opts.__getitem__)
    assert parts==2 and set(combo)=={(2,1),(3,4),(5,),(6,7)} and abs(excess-6)<1e-9
    rng=np.random.default_rng(22)
    def partition():
        seq=list(map(int,rng.permutation(8)));cuts=sorted(map(int,rng.choice(range(1,8),3,replace=False)))
        return tuple(tuple(seq[a:b]) for a,b in zip([0]+cuts,cuts+[8]))
    for _ in range(24):
        old,new=partition(),partition()
        pool=list(set(old+new));scores={r:rng.uniform(-8,8) for r in pool}
        solution,_,_=best_components(old,new,scores.__getitem__)
        best=max(sum(scores[r] for r,choose in zip(pool,selection) if choose)
                 for selection in product((0,1),repeat=len(pool))
                 if sorted(i for r,ch in zip(pool,selection) if ch for i in r)==list(range(8)))
        assert abs(sum(map(scores.__getitem__,solution))-best)<1e-7
    def route(r):
        return SimpleNamespace(feasible=True,net_benefit=-5+10*((1,2) in list(zip(r,r[1:]))))
    proposed,gain,_=masked_relocation(SimpleNamespace(route=route),((1,),(2,),(3,4)),(1,2),time.perf_counter()+1.)
    assert gain>0 and sorted(sum(proposed,()))==[1,2,3,4]
    score=lambda arm,u:dict(arm=arm,case="toy",seed=1,U=u,status="AUDITED",selected_s=59.9,initial_routes=[[1]],endpoint_audit=dict(independently_audited=True))
    assert contrast([score("X",1.01),score("DIST",1.)],"X","DIST",["toy"],[1])["passed"]
    assert not contrast([score("X",-1),score("DIST",-2)],"X","DIST",["toy"],[1])["passed"]
    assert not contrast([score("X",2),score("DIST",2)],"X","DIST",["toy"],[1])["passed"]
    cfg=json.loads((HERE/"protocol.json").read_text())
    max_units=sum(len(x)*len(cfg["dev"])*len(cfg["dev_seeds"]) for x in cfg["development_arms"])+sum(len(a)*len(s)*3 for a,s in zip(cfg["confirmation_panels"],cfg["confirm_seeds"]))
    assert max_units==cfg["max_cells"]
    print("PASS: feasible distance ties, unchanged shortlist, exact common-cover recombination, profitable masked move, positive-U gate, budget and syntax")


if __name__=="__main__":run()

