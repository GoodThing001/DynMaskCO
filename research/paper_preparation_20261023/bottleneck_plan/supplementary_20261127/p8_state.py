"""Evaluate candidate ranking on common audited cold-chain states."""
import json
import math
import os
from pathlib import Path
import sys
import time

import numpy as np

HERE = Path(__file__).resolve().parent
ROOT = HERE.parent
UNIFIED = ROOT / "_maskco_unified_external_20261120"


def read(path):
    return json.loads(path.read_text(encoding="utf8"))


def rank_candidates(task, routes, customer, rankings, insert):
    model = task.model
    nodes = task.ins["nodes"]
    distance = np.asarray(task.ins["distance"])
    speed = task.c["routing"]["speed_km_per_min"]
    distance_cost = task.c["money"]["distance_U_per_km"]
    options = insert(task, routes, customer)
    if not options:
        raise ValueError("No feasible option for a removed customer")
    oracle = options[0][0]
    feasible = {(rid, pos): u for u, rid, pos, _ in options}
    slots = []
    for rid, route in enumerate(routes):
        if sum(nodes[i][3] for i in route) + nodes[customer][3] > task.c["routing"]["capacity_kg"]:
            continue
        score = task.route(route)
        if not score.feasible:
            raise ValueError("Partially destroyed route is infeasible")
        downstream = 0.
        downstream_values = [0.] * (len(route) + 1)
        for pos in range(len(route) - 1, -1, -1):
            downstream += nodes[route[pos]][3] * model.price
            downstream_values[pos] = downstream
        for pos, (a, b) in enumerate(zip((0,) + route, route + (0,))):
            d = distance[a, customer] + distance[customer, b] - distance[a, b]
            travel = d / speed
            duration = travel + nodes[customer][6]
            age = (score.stops[pos - 1]["completion"] - score.departure if pos else 0.)
            age += distance[a, customer] / speed + nodes[customer][6]
            proxy = distance_cost*d + model.cold*duration + model.rate*(
                nodes[customer][3]*model.price*age + downstream_values[pos]*duration)
            slots.append((d, rid, pos, a, b, proxy))
    slots.sort(key=lambda item: item[:3])
    protected, remaining = slots[:6], slots[6:]
    found = {}
    for name, scores in rankings.items():
        if name == "distance":
            ranked = remaining[:6]
        elif name == "economy":
            ranked = sorted(remaining, key=lambda item: (item[5], item[1], item[2]))[:6]
        else:
            ranked = sorted(remaining, key=lambda item: (
                -(scores[item[3], customer] + scores[customer, item[4]] - scores[item[3], item[4]]),
                item[1], item[2],
            ))[:6]
        shortlist = [feasible[(rid, pos)] for _, rid, pos, _, _, _ in protected + ranked if (rid, pos) in feasible]
        if (len(routes), 0) in feasible:
            shortlist.append(feasible[(len(routes), 0)])
        if not shortlist:
            raise ValueError("No feasible shortlist action")
        best = max(shortlist)
        found[name] = dict(regret_U=max(0., oracle-best), hit=abs(oracle-best) <= 1e-7,
                           feasible=len(shortlist), slots=len(protected)+len(ranked))
    return dict(moves=len(slots)+1, feasible=len(options), scores=found)


def main(source):
    inputs = read(HERE / "p8_fixed_state.json")
    cases = inputs["groups"][source]
    deployed = UNIFIED / ("retail01" if source == "RWVRP" else "prospective01")
    sys.path.insert(0, str(deployed))
    import external_common
    import jax

    jax.config.update("jax_default_matmul_precision", "highest")
    if jax.default_backend() != "cpu" or len(os.sched_getaffinity(0)) != 1:
        raise ValueError("Single-core CPU execution required")
    manifest = read(deployed / "locked_method.json")
    _, _, access, core, _, locked = external_common.install("ORDER_SPLIT", manifest, False)
    from calibration import residual_edges
    from profit_neural import ProfitMaskCO, CompiledPredictor, predict
    from profit_search import insertion_options, remove_customers

    allowed = [dict(case=case, fold=0, role="external_test") for case in cases]
    artifacts = []
    for item in inputs["weights"].values():
        path = Path(item["remote_directory"])
        archive = read(path.parent / "training_plan.json")
        tasks = [dict(case=case, fold=0, role="train") for case in archive["cases"]]
        artifacts.append(dict(kind="checkpoint", path=str(path/"checkpoint.json"),
                              sha256=item["metadata_sha256"], tasks=tasks))
    warm = tasks[0]["case"]
    allowed.append(dict(case=warm, fold=0, role="train"))
    scope = access.Scope.from_dict(dict(schema="static-profit-scope-v1", status="ACTIVE_ACCESS_POLICY",
        scope_id="p8-fixed-state", operations=["initialize", "infer", "warmup", "search"],
        allowed=allowed, artifacts=artifacts))
    alpha = read(deployed / "calibrated.json")["alpha"]
    if alpha != .25:
        raise ValueError("Unexpected frozen calibration strength")
    started = time.perf_counter()
    output = HERE / f"p8_{source}.jsonl"
    with access.restricted_scope(scope), output.open("x", encoding="utf8") as stream:
        models = {}
        warm_task = core.ProfitTask(warm, fold=0, role="train")
        warm_batch, _ = core.partial_batch(warm_task, warm_task.initial(), tuple(range(1,11)), "maskco_base")
        for name, item in inputs["weights"].items():
            trained, _ = locked.panel.load_models(
                {name: Path(item["remote_directory"])}, warm, int(name[-1]))
            models[name] = trained[name]
            random_model = CompiledPredictor(ProfitMaskCO(
                variant="maskco_base", profile="maskco_256", seed=item["train_seed"]))
            predict(random_model, warm_batch)
            models[f"random_{name}"] = random_model
        print(f"{source}: loaded and warmed {len(models)} models in {time.perf_counter()-started:.1f}s", flush=True)
        for ci, (case, anchors) in enumerate(sorted(cases.items())):
            task = core.ProfitTask(case, fold=0, role="external_test")
            distance = np.asarray(task.ins["distance"])
            providers = {name: locked.RepairProvider(name, model, False) for name, model in models.items()}
            for ai, anchor in enumerate(anchors):
                routes = tuple(tuple(route) for route in anchor["routes"])
                audited = task.evaluate(routes, audit=True)["net_benefit_U"]
                if not math.isclose(audited, anchor["U"], rel_tol=0, abs_tol=1e-6):
                    raise ValueError(f"Archived state differs {case}/{anchor['anchor']}")
                rng = np.random.default_rng([20261127, ci, ai])
                for mask in range(2):
                    hidden = rng.choice(np.arange(1, 101), size=40, replace=False)
                    customers = rng.choice(hidden, size=10, replace=False).tolist()
                    partial = remove_customers(routes, customers)
                    rankings = dict(distance=None, economy=None)
                    seconds = {}
                    for name, provider in providers.items():
                        tick = time.perf_counter()
                        heat = provider.heatmap(task, routes, hidden, "maskco_base", mask)
                        seconds[name] = time.perf_counter()-tick
                        base, residual = residual_edges(distance, heat)
                        rankings[name] = heat
                        rankings[f"{name}_calibrated"] = base + alpha*residual
                    moves = [rank_candidates(task, partial, customer, rankings, insertion_options)
                             for customer in customers]
                    row = dict(source=source, case=case, anchor=anchor["anchor"], mask=mask,
                               hidden=hidden.tolist(), customers=customers, moves=moves,
                               forward_s=seconds, U=audited)
                    print(json.dumps(row, allow_nan=False), file=stream, flush=True)
            print(f"{source}: completed {case}", flush=True)


if __name__ == "__main__":
    main(sys.argv[1])
