"""Evaluate the frozen original heatmap on forty fixed non-learning contexts."""

import argparse
import json
import os
from pathlib import Path
import sys
from time import perf_counter

for name in ("OMP_NUM_THREADS", "OPENBLAS_NUM_THREADS", "MKL_NUM_THREADS"):
    os.environ[name] = "1"
os.environ["JAX_PLATFORMS"] = "cpu"
os.environ["CUDA_VISIBLE_DEVICES"] = ""

METADATA_SHA = "ee7b83ba1deeb89bbb77b075d187a984c21b10d8a1e6e9c3bfde6effab0f726c"


def read(path):
    return json.loads(path.read_text(encoding="utf-8"))


def write(path, value):
    path.write_text(json.dumps(value, indent=2, allow_nan=False) + "\n", encoding="utf-8")


def main():
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument("--project", type=Path, default=Path("/home/hzeng/project/MASKCO-Main"))
    parser.add_argument("--cpu", type=int, required=True)
    parser.add_argument("--input", type=Path, required=True)
    parser.add_argument("--output", type=Path, required=True)
    args = parser.parse_args()
    os.sched_setaffinity(0, {args.cpu})
    manifest = read(args.input / "manifest.json")
    inputs = read(args.input / "development_inputs.json")
    if len(manifest["pools"]) != 40 or len(inputs["cases"]) != 10 or inputs["confirmation_days_used"] != 0:
        raise ValueError("Forty locked contexts from ten admitted development days are required")
    args.output.mkdir(parents=True, exist_ok=False)
    sys.path.insert(0, str(args.project / "_maskco_cross_dataset_20261119"))
    import compare as study
    sys.path.insert(0, str(study.REPEAT / study.EXT / "scripts/static_profit"))
    import profit_core as core
    core._v2_export_base = core.ProfitTask
    access, core, _, locked = study.setup("SLOT")
    sys.path.insert(0, str(args.input))
    from exported_task import install
    factory = install(core, access, inputs)
    checkpoint = args.project / ("C-VRP_Cold-chainVehicleRoutingProblem/research/fixed_adapt_repeat_20261022/"
                                 "repeat02/outputs/panel/training/f0_r0/checkpoint")
    original = read(checkpoint / "checkpoint.json")
    expected_model = dict(variant="maskco_base", profile="maskco_256", seed=2000)
    if original["model"] != expected_model or original["steps"] != 1440:
        raise ValueError("Frozen checkpoint identity differs")
    tasks = original["metadata"]["training_tasks"]
    geometries = sorted({row["geometry_sha256"] for row in tasks})
    test_geometries = sorted({row["identity"]["geometry_sha256"] for row in manifest["pools"].values()})
    overlap = set(geometries) & set(test_geometries)
    if overlap or len(test_geometries) != 10 or any(row["role"] != "train" for row in tasks):
        raise ValueError("Context geometries overlap model training or development geometry identity differs")
    if any(row["identity"]["feature_schema"] != original["feature_schema"]
           or row["identity"]["model_sha256"] != original["model_sha256"] for row in manifest["pools"].values()):
        raise ValueError("Context feature or scientific model identity differs from the checkpoint")
    warm = tasks[0]["case"]
    provenance = [dict(case=row["case"], fold=row["fold"], role="train") for row in tasks]
    scope = access.Scope.from_dict(dict(schema="static-profit-scope-v1", status="ACTIVE_ACCESS_POLICY",
        scope_id="fixed-nonlearning-context-frozen-heatmaps", operations=["initialize", "infer", "warmup"],
        allowed=[dict(case=case, fold=0, role="development") for case in inputs["cases"]] + [dict(case=warm, fold=0, role="train")],
        artifacts=[dict(kind="checkpoint", path=str(checkpoint / "checkpoint.json"), sha256=METADATA_SHA, tasks=provenance)]))
    import jax
    import numpy as np
    if jax.default_backend() != "cpu":
        raise ValueError("Frozen heat generation uses the original CPU model")
    jax.config.update("jax_default_matmul_precision", "highest")
    started = perf_counter()
    rows, bank = {}, {}
    with access.restricted_scope(scope):
        before = perf_counter()
        models, loads = locked.panel.load_models({"BASE": checkpoint}, warm, 0)
        model_load_s = perf_counter() - before
        for pool_id, context in sorted(manifest["pools"].items()):
            task = factory(context["case"])
            routes = tuple(map(tuple, context["parent_routes"]))
            audit = task.evaluate(routes, audit=True)
            mask = np.asarray(context["customers"], dtype=np.int32)
            if (context["pool_id"] != pool_id or context["seed"] != 72319 or context["cutoff_s"] not in (10, 45)
                or context["identity"] != task.identity() or context["source_event_elapsed_s"] > context["cutoff_s"]
                or abs(audit["net_benefit_U"] - context["parent_U"]) > 1e-6
                or mask.shape != (40,) or len(set(map(int, mask))) != 40 or mask.min() < 1 or mask.max() > 100
                or [task.source_node_ids[i] for i in mask] != context["original_customer_ids"]):
                raise ValueError("Locked parent, customer eligibility or original source identity differs")
            provider = locked.RepairProvider("FROZEN_CONTEXT_HEAT", models["BASE"], False)
            before = perf_counter()
            heat = provider.heatmap(task, routes, mask, "maskco_base", 0)
            elapsed = perf_counter() - before
            heat = np.asarray(heat, dtype=np.float64)
            normalizer = np.logaddexp.reduce(heat, axis=1)
            if heat.shape != (101, 101) or not np.isfinite(heat).all() or np.max(np.abs(normalizer)) > 2e-5:
                raise ValueError("Frozen heatmap shape, finiteness or normalization differs")
            bank[pool_id] = heat
            rows[pool_id] = dict(context, forward_calls=provider.forward_calls,
                                original_forward_s=provider.forward_seconds, measured_heatmap_s=elapsed,
                                logsumexp_max_abs=float(np.max(np.abs(normalizer))))
            print(pool_id, "U", audit["net_benefit_U"], "heat_s", elapsed, flush=True)
    np.savez_compressed(args.output / "heatmaps.npz", **bank)
    with np.load(args.output / "heatmaps.npz", allow_pickle=False) as saved:
        if set(saved.files) != set(manifest["pools"]) or any(not np.array_equal(saved[key], bank[key]) for key in saved.files):
            raise ValueError("Saved heat bank did not preserve the actual frozen predictions")
    write(args.output / "metadata.json", dict(status="COMPLETE", heatmaps=40, pools=rows,
        checkpoint=dict(directory=str(checkpoint), id="f0_r0", model=original["model"], steps=1440,
                        feature_schema=original["feature_schema"], model_sha256=original["model_sha256"],
                        original_metadata_sha256=METADATA_SHA), model_load_and_warm_s=model_load_s,
        model_load_record=loads, total_forward_s=sum(row["measured_heatmap_s"] for row in rows.values()),
        elapsed_s=perf_counter() - started, cpu=[args.cpu], jax_backend=jax.default_backend(), jax_version=jax.__version__,
        train_geometries=geometries, context_geometries=test_geometries, geometry_overlap=sorted(overlap),
        scope="locked nonlearning contexts; no confirmation days"))
    write(args.output / "complete.json", dict(status="COMPLETE", heatmaps=40))


if __name__ == "__main__":
    main()
