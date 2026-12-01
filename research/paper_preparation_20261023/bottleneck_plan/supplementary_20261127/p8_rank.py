"""Run the registered raw/calibrated ranking and work-budget diagnostic."""
import json
import os
from pathlib import Path
import sys
from time import perf_counter

from p8_wall import DATA, HERE, UNIFIED, read, stage

ARMS = ("distance", "economy", "f0_r0_raw", "f0_r0_calibrated",
        "f0_r1_raw", "f0_r1_calibrated", "f0_r2_raw", "f0_r2_calibrated")


def run(index):
    block = read(HERE/"rank_panel.json")[index]
    case, source, seed = block["case"], block["source"], block["seed"]
    deployed = UNIFIED/("retail01" if source == "RWVRP" else "prospective01")
    sys.path.append(str(deployed))
    import jax
    import external_common
    import pool_search
    from block_split import library as split_library
    from p8_rank_solver import solve

    if len(os.sched_getaffinity(0)) != 1 or jax.default_backend() != "cpu":
        raise ValueError("Single-core CPU execution required")
    jax.config.update("jax_default_matmul_precision", "highest")
    _, _, access, core, _, locked = external_common.install(
        "ORDER_SPLIT", read(deployed/"locked_method.json"), False)
    lib = pool_search.library()
    split_library()
    weights = read(DATA/"p8_fixed_state.json")["weights"]
    artifacts = []
    for weight in weights.values():
        path = Path(weight["remote_directory"])
        tasks = [dict(case=c, fold=0, role="train") for c in read(path.parent/"training_plan.json")["cases"]]
        artifacts.append(dict(kind="checkpoint", path=str(path/"checkpoint.json"),
                              sha256=weight["metadata_sha256"], tasks=tasks))
    warm = tasks[0]["case"]
    scope = access.Scope.from_dict(dict(
        schema="static-profit-scope-v1", status="ACTIVE_ACCESS_POLICY", scope_id="p8-rank-budget",
        operations=["initialize", "infer", "search", "warmup"], artifacts=artifacts,
        allowed=[dict(case=case, fold=0, role="external_test"), dict(case=warm, fold=0, role="train")]))
    with access.restricted_scope(scope):
        models = {}
        initial = None
        arms = ARMS[index % len(ARMS):]+ARMS[:index % len(ARMS)]
        for position, arm in enumerate(arms):
            tick = perf_counter()
            model = None
            ranking = arm
            if arm.startswith("f0_"):
                weight, ranking = arm.rsplit("_", 1)
                if weight not in models:
                    loaded, _ = locked.panel.load_models({weight: Path(weights[weight]["remote_directory"])},
                                                         warm, int(weight[-1]))
                    models[weight] = loaded[weight]
                model = models[weight]
            setup = perf_counter()-tick
            budgets = ("work", "wall") if (index+position) % 2 == 0 else ("wall", "work")
            for budget in budgets:
                row = solve(lib, core, locked, model, case, seed, ranking, budget)
                first = row["initial_routes"], row["initial_U"]
                if initial is not None and first != initial:
                    raise ValueError("Different initial states within paired block")
                initial = first
                row.update(source=source, arm=arm, setup_s=setup, core=list(os.sched_getaffinity(0)))
                with (HERE/f"{index}_{arm}_{budget}.json").open("x", encoding="utf8") as stream:
                    json.dump(row, stream, allow_nan=False)
                print(f"{case} {arm} {budget} U={row['U']:.6f} iterations={row['iterations']} epochs={row['epochs']}", flush=True)


if __name__ == "__main__":
    stage() if sys.argv[1] == "stage" else run(int(sys.argv[1]))
