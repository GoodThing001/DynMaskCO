"""Qualify native cold-chain feasibility and paired scoring on archived development cases."""
import json
import math
from functools import lru_cache
from pathlib import Path
import sys
import time
from types import SimpleNamespace
import numpy as np
from recent_or import build_data,prepare,search

ROOT = Path(__file__).resolve().parent
DEV = ROOT.parent / "maskco_perishable_external_20261119"
sys.path.insert(0, str(DEV))
from prepare_panel import core,nearest_neighbour_witness,independent_audit


class Clock:
    def __init__(self, task):
        self.task = task
        self.events = []
        self.deadline = time.perf_counter() + 4.

    def offer(self, routes, iteration):
        values = [self.task.route(tuple(v)) for v in routes]
        u = independent_audit(self.task.model, values, True)
        if time.perf_counter() > self.deadline:
            return False
        self.events.append(dict(score=dict(net_benefit_U=u), routes=[list(v) for v in routes]))
        return True

    def initialize(self):
        routes = [v.route for v in nearest_neighbour_witness(self.task.model, True)]
        if not self.offer(routes, 0):
            raise ValueError("Could not audit common initial solution")


def main():
    api = prepare("PyVRP", ROOT)
    meta = json.loads((DEV / "heldout_sources.json").read_text("utf8"))
    states = json.loads((DEV / "archived_states.json").read_text("utf8"))
    cases = {}
    for case in ("dk_data100_a","xtw_n298_p100","gh_c1_6_1_p100"):
        entry = meta["derived_instances"][case]
        nodes = json.loads((DEV/entry["file"]).read_text("utf8"))["nodes"]
        dist = [[math.dist(a[1:3],b[1:3]) for b in nodes] for a in nodes]
        ins = dict(name=case,nodes=nodes,distance=dist)
        m = core.PublicationModel(ins,core.load_config(),"main_Product1",.8)
        task = SimpleNamespace(ins=ins,c=m.c,model=m,route=lru_cache(maxsize=30000)(m.route))
        data = build_data(api[0], task)
        rng = np.random.default_rng(567)
        pool = {tuple(r) for rs in states[case].values() for r in rs}
        for r in list(pool):
            pool.add(r[::-1])
            for n in (1, 2, 4):
                seq = list(r)
                ids = sorted(set(range(1,101)).difference(seq))
                for i in rng.choice(ids,n,replace=False):
                    seq.insert(int(rng.integers(len(seq)+1)),int(i))
                pool.add(tuple(seq))
        for _ in range(750):
            pool.add(tuple(map(int,rng.choice(np.arange(1,101),size=rng.integers(1,21),replace=False))))
        table = {"both_feasible":0,"both_infeasible":0,"native_only":0,"exact_only":0}
        rounding_excess = 0.
        for r in pool:
            strict = task.route(r)
            native = api[0].Route(data, list(r), 0)
            nf = native.is_feasible()
            key = ("both_feasible" if nf else "both_infeasible") if nf==strict.feasible else ("native_only" if nf else "exact_only")
            table[key]+=1
            if nf and strict.feasible:
                native_cost=(native.distance()+native.duration())/10000.
                exact_cost=sum(nodes[i][3] * m.price for i in r)-strict.net_benefit
                rounding_excess=max(rounding_excess,native_cost-exact_cost)
        if table["native_only"] or table["exact_only"] or rounding_excess>.02:
            raise ValueError((case,table,rounding_excess))
        clock=Clock(task)
        counts=search(api,task,clock,567)
        if not counts["iterations"] or not counts["strict_feasible"]:raise ValueError((case,counts))
        cases[case]=dict(check_routes=len(pool), feasibility=table, max_proxy_excess_U=rounding_excess,
                         **counts,initial_U=clock.events[0]['score']['net_benefit_U'],final_U=clock.events[-1]['score']['net_benefit_U'])
        print(case,counts,table,flush=True)
    (ROOT/"pyvrp_acceptance.json").write_text(json.dumps(dict(role="development interface qualification",seconds_per_case=4,seed=567,cases=cases),indent=2),encoding="utf8")

if __name__=="__main__":
    main()
