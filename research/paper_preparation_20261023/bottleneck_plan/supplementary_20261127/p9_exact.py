"""Certify six 10-customer cold-chain projections by complete ordered-route enumeration."""
from functools import lru_cache
import json
import math
from pathlib import Path
import sys

import numpy as np

from p6_admission import HERE, SCENARIOS, make_model
from prepare_p8 import read


def exact(model, customers, compiled=False):
    nodes = model.ins["nodes"]
    distance = model.ins["distance"]
    speed = model.c["routing"]["speed_km_per_min"]
    capacity = model.c["routing"]["capacity_kg"]
    route_best = {}
    calls = 0

    def enumerate_routes(mask, last, route, mass, age):
        nonlocal calls
        for bit, customer in enumerate(customers):
            flag = 1 << bit
            if mask & flag:
                continue
            new_mass = mass + nodes[customer][3]
            new_age = age + distance[last][customer]/speed + nodes[customer][6]
            # These prefix bounds use nonnegative travel, demand, service and waiting.
            if new_mass > capacity + 1e-7 or 1-model.rate*new_age < model.minimum-1e-7:
                continue
            order = route+(customer,)
            covered = mask | flag
            score = model.route(order)
            calls += 1
            if score.feasible and (covered not in route_best or score.net_benefit > route_best[covered][0]):
                route_best[covered] = score.net_benefit, order
            # Strict route evaluation can reject a partial order for another reason.
            # Only the two monotone bounds above prune descendants.
            enumerate_routes(covered,customer,order,new_mass,new_age)

    @lru_cache(maxsize=None)
    def cover(mask):
        if not mask:
            return 0., ()
        first = mask & -mask
        subset = mask
        best = -math.inf, ()
        while subset:
            if subset & first and subset in route_best:
                value,route = route_best[subset]
                remainder,other = cover(mask ^ subset)
                if value + remainder > best[0]:
                    best = value+remainder,(route,)+other
            subset = (subset-1) & mask
        return best

    if compiled:
        from p9_numba import enumerate_compiled
        route_best,calls=enumerate_compiled(model,customers)
    else:
        enumerate_routes(0,0,(),0.,0.)
    optimum,routes = cover((1 << len(customers))-1)
    return optimum,routes,calls,len(route_best)


def main():
    root = next(p for p in HERE.parents if (p/"CC_Compare/configs/methods.json").is_file())
    ext = root/"C-VRP_Cold-chainVehicleRoutingProblem"
    sys.path[:0] = [str(ext/"tools"),str(ext/"comparisons/static_coldchain/adapters")]
    from preflight_publication_model_v1 import independent_audit
    from publication_model_v1_strict import PublicationModel, load_config

    phase = read(HERE/"p8_fixed_state.json")
    base = load_config()
    compiled = "--compiled" in sys.argv
    name = "p9_exact_10_compiled.jsonl" if compiled else "p9_exact_10.jsonl"
    with (HERE/name).open("x",encoding="utf8") as output:
        for index,(source,cases) in enumerate(phase["groups"].items()):
            inputs = HERE.parent/("final_paper_experiments/P2_retail_analysis/inputs" if source=="RWVRP"
                                  else "unified_external_20261120/new_panel/inputs")
            for selector,case in enumerate((min(cases),max(cases))):
                rng = np.random.default_rng([67491,index,selector])
                picked = tuple(sorted(rng.choice(np.arange(1,101),10,replace=False).tolist()))
                nodes = read(inputs/f"{case}.json")["nodes"]
                distance = [[math.dist(a[1:3],b[1:3]) for b in nodes] for a in nodes]
                model = make_model(dict(nodes=nodes,distance=distance),base,SCENARIOS[0],PublicationModel)
                optimum,routes,requests,columns = exact(model,picked,compiled)
                excluded = [model.route((i,)) for i in range(1,101) if i not in picked]
                reference = math.fsum(row.net_benefit for row in excluded)

                def audit(solution):
                    selected = [model.route(r) for r in solution]
                    if not all(r.feasible for r in selected):
                        return None
                    return independent_audit(model,selected+excluded,True)-reference

                if not math.isclose(audit(routes),optimum,rel_tol=0,abs_tol=1e-6):
                    raise ValueError(f"Exact cover cannot be independently replayed: {case}")
                nominal = model.price*sum(nodes[i][3] for i in picked)
                loss = nominal-optimum
                if loss <= 0:
                    raise ValueError("Nonpositive optimal economic loss")
                projections = {}
                for anchor in cases[case]:
                    projection = tuple(tuple(i for i in r if i in picked) for r in anchor["routes"])
                    candidate = audit(tuple(r for r in projection if r))
                    if candidate is not None and candidate > optimum + 1e-6:
                        raise ValueError(f"Projection exceeds certified optimum: {case}")
                    gap = 100*(optimum-candidate)/loss if candidate is not None else None
                    projections[anchor["anchor"]] = dict(U=candidate,economic_loss_gap_pct=gap)
                row = dict(case=case,source=source,customers=picked,optimal_U=optimum,optimal_L=loss,
                           routes=routes,evaluated_routes=requests,covered_subsets=columns,
                           audited=True,projections=projections)
                print(json.dumps(row,allow_nan=False), file=output,flush=True)
                print(f"{case}: {requests} routes, {columns} subsets, certified L={loss:.4f}",flush=True)


if __name__ == "__main__":
    main()
