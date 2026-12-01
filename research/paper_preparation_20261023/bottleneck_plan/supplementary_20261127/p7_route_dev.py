"""Compare a route-oriented destroy operator with the exact-objective ALNS."""
import inspect
import json
from pathlib import Path
import sys
from unittest.mock import patch

HERE=Path(__file__).resolve().parent
ROOT=HERE.parents[1]/"_maskco_cross_dataset_20261119"
SEEDS=(67281,67282)


def route_operator(function):
    code=inspect.getsource(function)
    branch="""        elif mode == 'route':
            route = state.routes[int(rng.integers(len(state.routes)))]
            start = int(rng.integers(len(route)))
            removed = list((route + route)[start:start + min(len(route), remove_count)])
            if len(removed) < remove_count:
                selected = set(removed)
                proximity = sorted(
                    (min(task.ins['distance'][j][i] for j in selected), i)
                    for i in range(1,101) if i not in selected
                )
                removed.extend(i for _,i in proximity[:remove_count-len(removed)])
"""
    operators="('random','related','worst')"
    weights="[25,5,1,0],0.8,3,2"
    old="        elif mode == 'worst':\n"
    if any(code.count(key)!=1 for key in (operators,weights,old)):
        raise ValueError("Unexpected frozen ALNS operator layout")
    code=code.replace(old,branch+old).replace(operators,"('random','related','worst','route')")
    code=code.replace(weights,"[25,5,1,0],0.8,4,2")
    namespace=dict(function.__globals__)
    exec(compile(code,str(HERE/"alns_route_operator.py"),"exec"),namespace)
    return namespace[function.__name__]


def main(index):
    sys.path.insert(0,str(ROOT))
    import compare
    access,core,_,_=compare.setup("ALNS")
    import profit_search
    import timed_search

    frozen=json.loads((HERE/"tuned.json").read_text())
    case=frozen["cases"][index]
    baseline=profit_search.alns_search
    extended=route_operator(baseline)
    scope=access.Scope("p7-route-development",frozenset([(0,"train",case)]),
                       frozenset(("search","initialize")))
    rows=[]
    for seed in SEEDS:
        order=(("default",baseline),("route",extended))
        if (index+seed)%2:
            order=order[::-1]
        for arm,search in order:
            def configured(task,**kwargs):
                return search(task,remove_count=frozen["remove_count"],**kwargs)
            with access.restricted_scope(scope),patch.object(profit_search,"alns_search",configured):
                task=core.ProfitTask(case,fold=0,role="train")
                result=timed_search.classical_search(task,"alns",seconds=30,iterations=1000000,seed=seed)
            if result["failure"] or not result["selected_incumbent_in_budget"]:
                raise ValueError(str(result["failure"]))
            init=result["history"][0]
            row=dict(case=case,seed=seed,arm=arm,initial_routes=init["routes"],
                     final_routes=result["routes"],initial_U=init["score"]["net_benefit_U"],
                     U=result["final"]["net_benefit_U"],iterations=result["iterations"],
                     independently_audited=result["final"]["independently_audited"])
            rows.append(row)
            print(json.dumps(row,allow_nan=False),flush=True)
    with (HERE/f"route_dev_{index}.json").open("x",encoding="utf8") as stream:
        json.dump(rows,stream,allow_nan=False)


if __name__=="__main__":
    main(int(sys.argv[1]))
