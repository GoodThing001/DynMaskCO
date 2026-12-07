"""Produce original checkpoint heatmaps on locked contexts with the local CPU backend."""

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

HERE = Path(__file__).resolve().parent
ROOT = HERE.parents[2]
METADATA_SHA = "ee7b83ba1deeb89bbb77b075d187a984c21b10d8a1e6e9c3bfde6effab0f726c"


def read(path):
    return json.loads(path.read_text(encoding="utf-8"))


def write(path, value):
    path.write_text(json.dumps(value, indent=2, allow_nan=False) + "\n", encoding="utf-8")


def main():
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument("--cpu", type=int, default=5)
    parser.add_argument("--output", type=Path, default=HERE / "heat_bank01")
    args = parser.parse_args()
    import psutil
    process = psutil.Process()
    process.cpu_affinity([args.cpu])
    if args.output.exists():
        parser.error("Heat output already exists; inspect the current bank without duplicate inference")
    context_gate = read(HERE / "collect_data01/summary.json")
    manifest = read(HERE / "collect_data01/manifest.json")
    pools = manifest["pools"]
    if (context_gate.get("status") != "COMPLETE" or context_gate.get("pools") != 80
        or context_gate.get("parent_audits") != 40 or len(pools) != 80):
        raise ValueError("The independent non-learning context acquisition must be complete")
    expected = {(row["case"], seed, cutoff, index) for row in pools.values()
                for seed in (72318, 72320) for cutoff in (10, 45) for index in (0, 1)}
    observed = {(row["case"], row["seed"], row["cutoff_s"], row["pool_index"]) for row in pools.values()}
    if observed != expected:
        raise ValueError("Independent two-seed context allocation differs")
    resource = dict(available_ram_GiB=psutil.virtual_memory().available / 2**30, cpu=[args.cpu],
                    cpu_load=psutil.cpu_percent(1, percpu=True), pid=process.pid)
    if resource["available_ram_GiB"] < 1.6:
        raise ValueError("Frozen CPU checkpoint loading needs at least1.6GiB currently available")
    checkpoint = ROOT / "archive/project_baseline_20261203/checkpoints/f0_r0"
    original = read(checkpoint / "checkpoint.json")
    if original["model"] != dict(variant="maskco_base", profile="maskco_256", seed=2000) or original["steps"] != 1440:
        raise ValueError("Frozen checkpoint identity differs")
    sys.path[:0] = [str(HERE.parent / "data"), str(ROOT / "C-VRP_Cold-chainVehicleRoutingProblem/scripts/static_profit"),
                    str(ROOT / "research/paper_preparation_20261023/bottleneck_plan/maskco_masked_reconstruction_20261118/inference_inputs")]
    from admission_dev import FreightDevTask, development_entries
    import experiment_scope as access
    import profit_core as core
    import profit_neural as neural
    from base_inputs import BaseInferenceInputs
    import jax
    import numpy as np
    if jax.default_backend() != "cpu":
        raise ValueError("Local frozen inference must use CPU")
    jax.config.update("jax_default_matmul_precision", "highest")
    cases = {row["case"] for row in pools.values()}
    entries = development_entries()
    if len(cases) != 10 or cases != set(entries):
        raise ValueError("Expected exactly the ten registered index2 development days")
    train = original["metadata"]["training_tasks"]
    train_geometries = sorted({row["geometry_sha256"] for row in train})
    context_geometries = sorted({row["identity"]["geometry_sha256"] for row in pools.values()})
    if len(context_geometries) != 10 or set(train_geometries) & set(context_geometries):
        raise ValueError("Held context geometries overlap checkpoint training")
    active_source = Path(neural.__file__).resolve()
    archive_source = ROOT / "archive/project_baseline_20261203/tree" / active_source.relative_to(ROOT)
    remote_input_snapshot = ROOT / ("research/paper_preparation_20261023/bottleneck_plan/final_paper_experiments/"
                                    "audit/remote_sources/_maskco_distance_slot_20261119__base_inputs.py")
    import base_inputs
    if active_source.read_bytes() != archive_source.read_bytes() or Path(base_inputs.__file__).read_bytes() != remote_input_snapshot.read_bytes():
        raise ValueError("Original neural or inference-input source differs from its frozen version")
    original_identity = access.identity

    def identity(case, fold, role):
        if case in cases and (fold, role) == (0, "development"):
            return fold, role, case
        return original_identity(case, fold, role)

    access.identity = identity
    warm = train[0]["case"]
    scope = access.Scope.from_dict(dict(schema="static-profit-scope-v1", status="ACTIVE_ACCESS_POLICY",
        scope_id="round41-frozen-heat-independent-two-seed-contexts", operations=["initialize", "infer", "warmup"],
        allowed=[dict(case=case, fold=0, role="development") for case in sorted(cases)] + [dict(case=warm, fold=0, role="train")],
        artifacts=[dict(kind="checkpoint", path=str(checkpoint / "checkpoint.json"), sha256=METADATA_SHA,
                        tasks=[dict(case=row["case"], fold=row["fold"], role="train") for row in train])]))
    args.output.mkdir(parents=True, exist_ok=False)
    write(args.output / "launch.json", dict(resources=resource, contexts_gate=context_gate,
        acquisition_policy="non-learning native trajectories locked before frozen predictions",
                                            checkpoint=str(checkpoint), model_backend="local original JAX CPU"))
    started = perf_counter()
    bank, records = {}, {}
    with access.restricted_scope(scope):
        before = perf_counter()
        trainer, checked_metadata = neural.load_checkpoint(checkpoint)
        predictor = neural.CompiledPredictor(trainer.model)
        jax.block_until_ready(predictor.state)
        del trainer
        loaded_s = perf_counter() - before
        warm_task = core.ProfitTask(warm, fold=0, role="train")
        batch, _ = core.partial_batch(warm_task, warm_task.initial(), tuple(range(1, 11)), "maskco_base")
        before = perf_counter()
        neural.predict(predictor, batch)
        warm_s = perf_counter() - before
        for pool_id, row in sorted(pools.items()):
            task = FreightDevTask(row["case"])
            routes = tuple(map(tuple, row["parent_routes"]))
            audit = task.evaluate(routes, audit=True)
            mask = np.asarray(row["customers"], dtype=np.int32)
            if (row["pool_id"] != pool_id or row["seed"] not in (72318, 72320) or row["cutoff_s"] not in (10, 45)
                or row["identity"] != task.identity() or row["source_event_elapsed_s"] > row["cutoff_s"]
                or row["identity"]["feature_schema"] != checked_metadata["feature_schema"]
                or row["identity"]["model_sha256"] != checked_metadata["model_sha256"]
                or abs(audit["net_benefit_U"] - row["parent_U"]) > 1e-6
                or len(mask) != 40 or len(set(map(int, mask))) != 40 or mask.min() < 1 or mask.max() > 100
                or [task.source_node_ids[i] for i in mask] != row["original_customer_ids"]):
                raise ValueError("Locked original context, eligibility group or geometry identity differs")
            before = perf_counter()
            batch = BaseInferenceInputs(task).build(routes, mask)
            logits = neural.predict(predictor, batch)
            shifted = logits - logits.max(axis=1, keepdims=True)
            heat = shifted - np.log(np.exp(shifted).sum(axis=1, keepdims=True))
            elapsed = perf_counter() - before
            heat = np.asarray(heat, dtype=np.float64)
            normalizer = np.logaddexp.reduce(heat, axis=1)
            if heat.shape != (101, 101) or not np.isfinite(heat).all() or np.max(np.abs(normalizer)) > 2e-5:
                raise ValueError("Frozen heatmap shape, finite scores or row normalization differs")
            bank[pool_id] = heat
            records[pool_id] = dict(row, forward_calls=1, measured_heatmap_s=elapsed,
                                   logsumexp_max_abs=float(np.max(np.abs(normalizer))))
            print(pool_id, "heat_s", elapsed, flush=True)
    np.savez_compressed(args.output / "heatmaps.npz", **bank)
    with np.load(args.output / "heatmaps.npz", allow_pickle=False) as saved:
        if set(saved.files) != set(pools) or any(not np.array_equal(saved[key], bank[key]) for key in bank):
            raise ValueError("Saved heatmap bank changed predictions")
    geometry = dict(status="PASS", model_training_geometries=train_geometries,
                    nonlearning_context_geometries=context_geometries, overlap=[],
                    model_training_tasks=len(train), context_pools=80, development_days=10,
                    source_feature_schema=checked_metadata["feature_schema"],
                    model_sha256=checked_metadata["model_sha256"], model=checked_metadata["model"], steps=1440,
                    source_code_equal_frozen_archive=True, base_input_equal_original_linux_snapshot=True)
    write(args.output / "geometry_audit.json", geometry)
    write(args.output / "metadata.json", dict(status="COMPLETE", heatmaps=80, pools=records,
        checkpoint=dict(directory=str(checkpoint), id="f0_r0", model=checked_metadata["model"], steps=1440,
                        feature_schema=checked_metadata["feature_schema"], model_sha256=checked_metadata["model_sha256"],
                        original_metadata_sha256=METADATA_SHA), model_load_s=loaded_s, model_warm_s=warm_s,
        total_forward_s=sum(row["measured_heatmap_s"] for row in records.values()), elapsed_s=perf_counter() - started,
        cpu=[args.cpu], jax_backend=jax.default_backend(), jax_version=jax.__version__,
        numpy_version=np.__version__, runtime="local Windows CPU original model and inference builder",
        train_geometries=train_geometries, context_geometries=context_geometries, geometry_overlap=[],
        peak_working_set_bytes=getattr(process.memory_info(), "peak_wset", None),
        geometry_audit_file="geometry_audit.json", search_seeds=[72318, 72320]))
    write(args.output / "complete.json", dict(status="COMPLETE", heatmaps=80))


if __name__ == "__main__":
    main()
