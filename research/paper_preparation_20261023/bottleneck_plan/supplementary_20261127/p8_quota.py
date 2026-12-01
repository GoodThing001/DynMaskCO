"""Measure strict route-evaluation efficiency of matched greedy repair."""
import json
import math
from pathlib import Path
import sys
from time import perf_counter

import numpy as np

from p8_wall import ARMS, DATA, HERE, UNIFIED, read

QUOTA = 10000


class QuotaReached(Exception):
    pass


def repair(routes, removed, distance, scores, strict, capacity, nodes):
    from profit_search import remove_customers

    partial = list(remove_customers(routes, removed))
    values = [strict(route) for route in partial]
    if not all(value.feasible for value in values):
        return None
    loads = [sum(nodes[i][3] for i in route) for route in partial]
    for customer in removed:
        q = nodes[customer][3]
        positions = []
        for rid, (route, load) in enumerate(zip(partial, loads)):
            if load + q > capacity + 1e-7:
                continue
            for pos, (a,b) in enumerate(zip((0,) + route, route + (0,))):
                detour = distance[a,customer] + distance[customer,b] - distance[a,b]
                priority = scores[a,customer] + scores[customer,b] - scores[a,b]
                positions.append((detour,rid,pos,priority))
        positions.sort()
        selected = positions[:6] + sorted(positions[6:], key=lambda s:(-s[3],s[1],s[2]))[:6]
        singleton = strict((customer,))
        gain = singleton.net_benefit if singleton.feasible and len(partial) < 100 else -math.inf
        best = (len(partial), (customer,), singleton)
        for _,rid,pos,_ in selected:
            route = partial[rid]
            upgraded = route[:pos] + (customer,) + route[pos:]
            score = strict(upgraded)
            if score.feasible and score.net_benefit - values[rid].net_benefit > gain:
                best = (rid, upgraded, score)
                gain = score.net_benefit - values[rid].net_benefit
        if not math.isfinite(gain):
            raise ValueError("Mandatory customer has no feasible repair")
        rid, upgraded, score = best
        if rid == len(partial):
            partial.append(upgraded)
            values.append(score)
            loads.append(q)
        else:
            partial[rid] = upgraded
            values[rid] = score
            loads[rid] += q
    return tuple(partial), math.fsum(r.net_benefit for r in values)


def search(task, initial, arm, provider, seed):
    rng = np.random.default_rng(seed)
    nodes = task.ins["nodes"]
    distance = np.asarray(task.ins["distance"])
    capacity = task.c["routing"]["capacity_kg"]
    edge = -distance
    if arm == "economy":
        distance_cost = task.c["money"]["distance_U_per_km"]
        speed = task.c["routing"]["speed_km_per_min"]
        age_cost = task.model.rate * task.model.price * np.asarray(nodes)[:,3]
        edge = -distance * (distance_cost + (task.model.cold + age_cost) / speed)
    before = task.evaluate(initial, audit=True)["net_benefit_U"]
    best, best_u = initial, before
    requests = rounds = 0
    start = perf_counter()

    def strict(route):
        nonlocal requests
        if requests == QUOTA:
            raise QuotaReached
        requests += 1
        return task.route(route)

    try:
        while True:
            hidden = rng.choice(np.arange(1,101),40,replace=False)
            removed = tuple(map(int,rng.choice(hidden,10,replace=False)))
            scores = edge if provider is None else provider.heatmap(task,best,hidden,"maskco_base",rounds)
            result = repair(best, removed, distance, scores, strict, capacity, nodes)
            if result is not None:
                candidate, value = result
                if value > best_u + 1e-7:
                    best,best_u = candidate,value
            rounds += 1
    except QuotaReached:
        pass
    elapsed = perf_counter()-start
    audit = task.evaluate(best, audit=True)
    if not math.isclose(audit["net_benefit_U"],best_u,rel_tol=0,abs_tol=1e-6):
        raise ValueError("Accepted result differs from independent scoring")
    return dict(requests=requests,rounds=rounds,elapsed_s=elapsed,initial_U=before,U=best_u,
                gain_per_1000=(best_u-before)*1000/requests,endpoint=audit,routes=best,
                forward_s=provider.forward_seconds if provider else 0.,
                forwards=provider.forward_calls if provider else 0)


def run(index):
    import os
    import jax

    panel = read(DATA/"p8_fixed_state.json")
    block = read(HERE/"wall_panel.json")[index]
    source,case = block["source"],block["case"]
    deployed = UNIFIED / ("retail01" if source == "RWVRP" else "prospective01")
    sys.path.append(str(deployed))
    import external_common
    jax.config.update("jax_default_matmul_precision","highest")
    if jax.default_backend() != "cpu" or len(os.sched_getaffinity(0)) != 1:
        raise ValueError("Single-core CPU execution required")
    _,_,access,core,_,locked = external_common.install(
        "ORDER_SPLIT",read(deployed/"locked_method.json"),False)
    weights = panel["weights"]
    artifacts = []
    for weight in weights.values():
        path = Path(weight["remote_directory"])
        tasks = [dict(case=c,fold=0,role="train") for c in read(path.parent/"training_plan.json")["cases"]]
        artifacts.append(dict(kind="checkpoint",path=str(path/"checkpoint.json"),
                              sha256=weight["metadata_sha256"],tasks=tasks))
    warm = tasks[0]["case"]
    scope = access.Scope.from_dict(dict(
        schema="static-profit-scope-v1",status="ACTIVE_ACCESS_POLICY",scope_id="p8-quota",
        operations=["initialize","infer","search","warmup"],artifacts=artifacts,
        allowed=[dict(case=case,fold=0,role="external_test"),dict(case=warm,fold=0,role="train")]))
    seed = 67128
    initial = tuple(tuple(route) for route in panel["groups"][source][case][0]["routes"])
    with access.restricted_scope(scope):
        for arm in ARMS[index % len(ARMS):]+ARMS[:index % len(ARMS)]:
            task = core.ProfitTask(case,fold=0,role="external_test")
            provider = None
            if arm in weights:
                models,_ = locked.panel.load_models({arm:Path(weights[arm]["remote_directory"])},warm,int(arm[-1]))
                provider = locked.RepairProvider(arm,models[arm],False)
            row = search(task,initial,arm,provider,seed)
            row.update(arm=arm,source=source,case=case,seed=seed)
            with (HERE/f"quota_{index}_{arm}.json").open("x",encoding="utf8") as stream:
                json.dump(row,stream,allow_nan=False)
            print(f"{source} {case} {arm} U={row['U']:.6f}",flush=True)


if __name__ == "__main__":
    run(int(sys.argv[1]))
