"""Reoptimize three registered scenario cases with both frozen methods."""
from functools import lru_cache
import json
import os
from pathlib import Path
import sys
from unittest.mock import patch

HERE = Path(__file__).resolve().parent
ROOT = HERE.parent.parent
WALL = HERE.parent/"wall01"
UNIFIED = ROOT/"_maskco_unified_external_20261120"
SCENARIOS = ("base","quality_085","value_double")


def read(path):
    return json.loads(path.read_text(encoding="utf8"))


def run(index):
    from p6_admission import SCENARIOS as CONDITIONS, make_model
    cases = read(HERE/"p6_pilot.json")
    block = cases[index]
    source,case = block["source"],block["case"]
    panel = read(HERE.parent/"p8_fixed_state.json")
    weight = panel["weights"]["f0_r0"]
    deployed = UNIFIED/("retail01" if source=="RWVRP" else "prospective01")
    sys.path.extend((str(WALL),str(deployed)))
    import jax
    import external_common
    import pool_search

    jax.config.update("jax_default_matmul_precision","highest")
    if jax.default_backend()!="cpu" or len(os.sched_getaffinity(0))!=1:
        raise ValueError("Single-core CPU execution required")
    _,_,access,core,_,locked = external_common.install(
        "ORDER_SPLIT",read(deployed/"locked_method.json"),False)
    from block_split import library as split_library

    kernel = pool_search.library()
    split_library()
    path = Path(weight["remote_directory"])
    train = [dict(case=c,fold=0,role="train") for c in read(path.parent/"training_plan.json")["cases"]]
    warm = train[0]["case"]
    scope = access.Scope.from_dict(dict(
        schema="static-profit-scope-v1",status="ACTIVE_ACCESS_POLICY",scope_id="p6-pilot",
        operations=["initialize","infer","search","warmup"],
        allowed=[dict(case=case,fold=0,role="external_test"),train[0]],
        artifacts=[dict(kind="checkpoint",path=str(path/"checkpoint.json"),
                        sha256=weight["metadata_sha256"],tasks=train)]))
    original = core.ProfitTask
    conditions = {condition[0]:condition for condition in CONDITIONS}
    with access.restricted_scope(scope):
        model = locked.panel.load_models({"BASE":path},warm,0)[0]["BASE"]
        for scenario in SCENARIOS[index:]+SCENARIOS[:index]:
            config = conditions[scenario]
            def scenario_task(*args, **kwargs):
                task = original(*args, **kwargs)
                task.model = make_model(task.ins,task.c,config,type(task.model))
                task.c = task.model.c
                task.condition = dict(scenario=scenario, profile=config[1],
                                      minimum_quality=config[2],value_multiplier=config[3])
                task.route = lru_cache(maxsize=30000)(task.model.route)
                return task

            with patch.object(core,"ProfitTask",scenario_task):
                initial = None
                arms = ("ORDER_SPLIT","ORDER_SPLIT_D")
                for arm in arms[index%2:]+arms[:index%2]:
                    row = pool_search.solve(kernel,core,locked,model if arm==arms[0] else None,
                                            case,"external_test",67361,arm,60)
                    first = row["initial_routes"],row["initial_U"]
                    if initial is not None and initial!=first:
                        raise ValueError("Scenario initializer differs between methods")
                    initial = first
                    row.update(source=source,scenario=scenario,core=list(os.sched_getaffinity(0)),budget_s=60)
                    with (HERE/f"{index}_{scenario}_{arm}.json").open("x",encoding="utf8") as stream:
                        json.dump(row,stream,allow_nan=False)
                    print(f"{case} {scenario} {arm} U={row['U']:.6f}",flush=True)
        repriced = []
        for scenario in SCENARIOS[1:]:
            config = conditions[scenario]
            task = scenario_task(case,fold=0,role="external_test")
            for arm in ("ORDER_SPLIT","ORDER_SPLIT_D"):
                old = tuple(tuple(r) for r in read(HERE/f"{index}_base_{arm}.json")["routes"])
                feasible = all(task.route(r).feasible for r in old)
                old_U = task.evaluate(old,audit=True)["net_benefit_U"] if feasible else None
                new_U = read(HERE/f"{index}_{scenario}_{arm}.json")["U"]
                repriced.append(dict(case=case,source=source,scenario=scenario,arm=arm,
                                     old_feasible=feasible,old_U=old_U,new_U=new_U,
                                     replanning_U=new_U-old_U if feasible else None))
        with (HERE/f"{index}_repriced.json").open("x",encoding="utf8") as stream:
            json.dump(repriced,stream,allow_nan=False)


if __name__ == "__main__":
    run(int(sys.argv[1]))
