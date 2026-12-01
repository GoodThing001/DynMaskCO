"""Run the paired 60-second checkpoint and economic-ranking panel."""
import json
import os
from pathlib import Path
import shutil
import sys
from time import perf_counter

HERE = Path(__file__).resolve().parent
DATA = HERE.parent
PROJECT = DATA.parent
UNIFIED = PROJECT / "_maskco_unified_external_20261120"
SOLVER_FILES = ("pool_search.py", "masked_repair.cpp", "split_order.cpp", "block_split.py",
                "calibration.py", "calibrated.json")
ARMS = ("distance", "economy", "f0_r0", "f0_r1", "f0_r2")


def read(path):
    return json.loads(path.read_text(encoding="utf8"))


def stage():
    deployed = UNIFIED / "prospective01"
    for name in SOLVER_FILES:
        shutil.copyfile(deployed / name, HERE / name)
    solver = HERE / "pool_search.py"
    code = solver.read_text()
    original = '    base = arm.removesuffix("_D")\n'
    if code.count(original) != 1:
        raise ValueError("Unexpected source solver")
    code = code.replace(original, '    economy_only = arm == "ORDER_SPLIT_E"\n'
                        '    if economy_only:\n        arm = "ORDER_SPLIT_D"\n' + original)
    original = "    negative_dist = np.ascontiguousarray(-dist)\n"
    if code.count(original) != 1:
        raise ValueError("Unexpected distance ordering")
    code = code.replace(original, original +
        "    if economy_only:\n"
        "        kms = task.c['money']['distance_U_per_km']\n"
        "        speed = task.c['routing']['speed_km_per_min']\n"
        "        age_cost = task.model.rate * task.model.price * nodes[:,3]\n"
        "        negative_dist = np.ascontiguousarray(-dist * (kms + (task.model.cold + age_cost) / speed))\n")
    solver.write_text(code, encoding="utf8")
    compile(code, str(solver), "exec")


def run(index):
    panel = read(DATA / "p8_fixed_state.json")
    blocks = read(HERE / "wall_panel.json")
    block = blocks[index]
    source, case, seed = block["source"], block["case"], block["seed"]
    deployed = UNIFIED / ("retail01" if source == "RWVRP" else "prospective01")
    sys.path.append(str(deployed))
    import jax
    import external_common
    import pool_search

    if len(os.sched_getaffinity(0)) != 1 or jax.default_backend() != "cpu":
        raise ValueError("Single-core CPU execution required")
    jax.config.update("jax_default_matmul_precision", "highest")
    _, _, access, core, _, locked = external_common.install(
        "ORDER_SPLIT", read(deployed / "locked_method.json"), False)
    from block_split import library as split_library
    library = pool_search.library()
    split_library()
    weight_info = panel["weights"]
    artifacts = []
    for weight in weight_info.values():
        path = Path(weight["remote_directory"])
        tasks = [dict(case=c,fold=0,role="train") for c in read(path.parent/"training_plan.json")["cases"]]
        artifacts.append(dict(kind="checkpoint",path=str(path/"checkpoint.json"),
                              sha256=weight["metadata_sha256"],tasks=tasks))
    warm = tasks[0]["case"]
    scope = access.Scope.from_dict(dict(
        schema="static-profit-scope-v1",status="ACTIVE_ACCESS_POLICY",scope_id="p8-wall",
        operations=["initialize","infer","search","warmup"],artifacts=artifacts,
        allowed=[dict(case=case,fold=0,role="external_test"),dict(case=warm,fold=0,role="train")]))
    with access.restricted_scope(scope):
        initial = None
        arms = ARMS[index % len(ARMS):] + ARMS[:index % len(ARMS)]
        for arm in arms:
            started = perf_counter()
            model = None
            if arm in weight_info:
                models, _ = locked.panel.load_models({arm: Path(weight_info[arm]["remote_directory"])},
                                                      warm, int(arm[-1]))
                model = models[arm]
            setup_s = perf_counter() - started
            recipe = {"distance":"ORDER_SPLIT_D","economy":"ORDER_SPLIT_E"}.get(arm, "ORDER_SPLIT")
            row = pool_search.solve(library, core, locked, model, case, "external_test", seed, recipe, 60)
            first = row["initial_routes"], row["initial_U"]
            if initial is not None and initial != first:
                raise ValueError("The five arms use different initial states")
            initial = first
            row.update(arm=arm, method=recipe, source=source, seed=seed, setup_s=setup_s,
                       budget_s=60, core=list(os.sched_getaffinity(0)))
            with (HERE / f"{index}_{arm}.json").open("x", encoding="utf8") as stream:
                json.dump(row, stream, allow_nan=False)
            print(f"{source} {case} {arm} U={row['U']:.6f}", flush=True)


if __name__ == "__main__":
    if sys.argv[1] == "stage":
        stage()
    else:
        run(int(sys.argv[1]))
