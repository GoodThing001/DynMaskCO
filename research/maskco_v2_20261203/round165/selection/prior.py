"""Build reusable, opening-fleet MASKCO and matched distance edge ranks."""
import gzip
import json
import os
from pathlib import Path
import sys
from time import perf_counter

HERE = Path(__file__).resolve().parent
V2 = HERE.parents[1]
ROOT = V2.parents[1]
STATIC = ROOT / "C-VRP_Cold-chainVehicleRoutingProblem/scripts/static_profit"
sys.path[:0] = list(map(str, (V2 / "round153", V2 / "round142", STATIC, ROOT / "MASKCO_code")))

import numpy as np
from native_size import ProjectionTask, specialize
from profit_core import partial_batch, route_edges


def load_model():
    import jax
    from experiment_scope import Scope, restricted_scope
    from profit_neural import load_checkpoint, CompiledPredictor, predict
    from v1_native import CHECKPOINT_SHA

    if jax.default_backend() != "cpu":
        raise RuntimeError("The registered inference budget uses CPU")
    jax.config.update("jax_default_matmul_precision", "highest")
    directory = ROOT / "archive/project_baseline_20261203/checkpoints/f0_r0"
    meta = directory / "checkpoint.json"
    artifact = dict(kind="checkpoint", path=str(meta), sha256=CHECKPOINT_SHA,
                    tasks=json.loads(meta.read_text())["metadata"]["training_tasks"])
    scope = Scope.from_dict(dict(schema="static-profit-scope-v1", status="ACTIVE_ACCESS_POLICY",
                                 scope_id="round165-selection-model", operations=["initialize", "infer", "warmup"],
                                 allowed=[dict(case="r101", fold=0, role="train")], artifacts=[artifact]))
    with restricted_scope(scope):
        trainer, record = load_checkpoint(directory)
        if record["steps"] != 1440 or record["model"] != dict(variant="maskco_base", profile="maskco_256", seed=2000):
            raise ValueError("The frozen model identity differs")
        model = CompiledPredictor(trainer.model)
        predict(model, dict(features=np.zeros((1, 51, 16), np.float32),
                            adjacency=np.zeros((1, 51, 51), np.float32), timestep=np.zeros(1, np.float32)))
    return model


def tiles(distance):
    pending = np.ones(len(distance), bool)
    pending[0] = False
    while pending.any():
        pivot = np.flatnonzero(pending)[0]
        remaining = np.flatnonzero(pending)
        focal = remaining[np.argsort(distance[pivot, remaining], kind="stable")[:12]]
        proximity = distance[focal].min(axis=0)
        proximity[np.r_[0, focal]] = np.inf
        context = np.argsort(proximity, kind="stable")[:50 - len(focal)]
        ids = np.r_[0, focal, context]
        yield focal, ids
        pending[focal] = False


def ranks(scores):
    return np.argsort(np.argsort(scores, kind="stable")) / (len(scores) - 1)


def rank_cache(task, opening, model):
    from profit_neural import predict
    started = perf_counter()
    n = task.row["N"]
    distance = np.asarray(task.ins["distance"])
    builder = specialize(partial_batch, [("range(1,101)", f"range(1,{n + 1})"),
                         ("/(100*", f"/({n}*")], vars(sys.modules[partial_batch.__module__]).copy())
    base = builder(task, opening, range(1, n + 1), "maskco_base")[0]["features"][0]
    links = np.asarray(route_edges(opening))
    full = np.zeros((n + 1, n + 1), np.float32)
    np.add.at(full, tuple(links.T), 1)
    np.add.at(full, tuple(links[:, ::-1].T), 1)
    discrepancy = np.zeros_like(full)
    known = np.zeros(full.shape, dtype=bool)
    calls = 0
    for focal, ids in tiles(distance):
        features = base[ids].copy()
        features[:, 10] = 1
        masked = slice(1, len(focal) + 1)
        features[masked, 10] = 0
        adjacency = full[np.ix_(ids, ids)].copy()
        adjacency[masked, :] = adjacency[:, masked] = 0
        values = predict(model, dict(features=features[None], adjacency=adjacency[None],
                                    timestep=np.array([adjacency[1:].sum() / 100], np.float32)))
        logits = values + values.T
        for i, vertex in enumerate(focal, 1):
            local = np.flatnonzero((ids != vertex) & (ids != 0))
            targets = ids[local]
            discrepancy[vertex, targets] = ranks(-logits[i, local]) - ranks(distance[vertex, targets])
            known[vertex, targets] = True
        calls += 1
    return discrepancy, known, dict(calls=calls, wall_s=perf_counter() - started)


def main():
    import psutil
    process = psutil.Process()
    process.cpu_affinity([process.cpu_affinity()[-1]])
    os.environ.update(JAX_PLATFORMS="cpu", OPENBLAS_NUM_THREADS="1", OMP_NUM_THREADS="1")
    from experiment_scope import Scope, restricted_scope
    start = perf_counter()
    model = load_model()
    setup = perf_counter() - start
    panel = json.loads((V2 / "external_scale01/panel.json").read_text())
    destination = HERE / "cache01"
    destination.mkdir(exist_ok=True)
    rows = []
    for row in panel:
        if row["N"] != 500:
            continue
        case = row["case"]
        path = V2 / "round163/candidate01" / f"{case}_73811_economic_candidate.json.gz"
        with gzip.open(path, "rt") as stream:
            opening = tuple(map(tuple, json.load(stream)["history"][0]["routes"]))
        task = ProjectionTask(row)
        scope = Scope("round165-selection", frozenset({(0, "development", case)}), frozenset({"initialize", "infer"}))
        with restricted_scope(scope):
            values, known, stats = rank_cache(task, opening, model)
        np.savez_compressed(destination / f"{case}.npz", discrepancy=values, known=known)
        rows.append(dict(case=case, **stats))
        print(case, stats, flush=True)
    (destination / "timing.json").write_text(json.dumps(dict(setup_wall_s=setup, cpu=process.cpu_affinity(), cases=rows), indent=2))


if __name__ == "__main__":
    main()
