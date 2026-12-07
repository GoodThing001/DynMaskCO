"""Run a same-core four-arm block with the frozen cold-chain controller."""
import datetime as dt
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


def read(path):
    return json.loads(path.read_text(encoding="utf8"))


def stage():
    for name in SOLVER_FILES:
        shutil.copyfile(UNIFIED / "prospective01" / name, HERE / name)


def run(index):
    block = read(HERE / "panel.json")[index]
    source, case, seed = block["source"], block["case"], block["seed"]
    deployed = UNIFIED / ("retail01" if source == "RWVRP" else "prospective01")
    sys.path.append(str(deployed))
    import jax
    import external_common
    import pool_search
    import psutil

    if list(os.sched_getaffinity(0)) != [block["core"]] or jax.default_backend() != "cpu":
        raise ValueError("Registered single-core CPU execution required")
    jax.config.update("jax_default_matmul_precision", "highest")
    _, _, access, core, _, locked = external_common.install(
        "ORDER_SPLIT", read(deployed / "locked_method.json"), False)
    from block_split import library as split_library
    library = pool_search.library()
    split_library()
    weight = read(DATA / "p8_fixed_state.json")["weights"]["f0_r0"]
    path = Path(weight["remote_directory"])
    tasks = [dict(case=c, fold=0, role="train") for c in read(path.parent / "training_plan.json")["cases"]]
    warm = tasks[0]["case"]
    scope = access.Scope.from_dict(dict(
        schema="static-profit-scope-v1", status="ACTIVE_ACCESS_POLICY", scope_id="factorial-confirm01",
        operations=["initialize", "infer", "search", "warmup"],
        artifacts=[dict(kind="checkpoint", path=str(path / "checkpoint.json"),
                        sha256=weight["metadata_sha256"], tasks=tasks)],
        allowed=[dict(case=case, fold=0, role="external_test"), dict(case=warm, fold=0, role="train")]))
    with access.restricted_scope(scope):
        started = perf_counter()
        models, _ = locked.panel.load_models({"BASE": path}, warm, 0)
        setup_s = perf_counter() - started
        initial = None
        for order, arm in enumerate(block["arms"]):
            utc = dt.datetime.now(dt.timezone.utc).isoformat()
            load = psutil.getloadavg()
            row = pool_search.solve(library, core, locked, None if arm.endswith("_D") else models["BASE"],
                                    case, "external_test", seed, arm, 60)
            first = row["initial_routes"], row["initial_U"]
            if initial is not None and initial != first:
                raise ValueError("Four-arm common initializer differs")
            initial = first
            if row["status"] != "AUDITED" or not row["endpoint"]["independently_audited"]:
                raise ValueError("Independent endpoint audit failed")
            if not 0 <= row["selected_s"] <= 60:
                raise ValueError("Selected incumbent exceeds budget")
            if arm.endswith("_D") and row["forwards"] != 0:
                raise ValueError("Distance arm used neural inference")
            if arm.startswith("HYBRID") and any(row[k] for k in (
                    "split_blocks", "split_orders", "split_offers", "split_route_requests")):
                raise ValueError("No-Split arm invoked Split")
            row.update(arm=arm, source=source, budget_s=60, core=list(os.sched_getaffinity(0)),
                       block=index, order=order, setup_s=setup_s, checkpoint="f0_r0",
                       started_utc=utc, host_load_start=load, host_load_end=psutil.getloadavg())
            with (HERE / f"{index}_{arm}.json").open("x", encoding="utf8") as stream:
                json.dump(row, stream, allow_nan=False)
            print(f"{source} {case} seed={seed} {arm} U={row['U']:.6f}", flush=True)
        with (HERE / f"block_{index}.json").open("x", encoding="utf8") as stream:
            json.dump(dict(paired=True, source=source, case=case, seed=seed, core=block["core"],
                           arms=block["arms"], setup_s=setup_s), stream)


if __name__ == "__main__":
    stage() if sys.argv[1] == "stage" else run(int(sys.argv[1]))
