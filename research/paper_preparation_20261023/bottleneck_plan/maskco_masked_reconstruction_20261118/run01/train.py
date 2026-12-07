"""Train one masked-edge balance checkpoint on the archived fold-zero stream."""
import datetime as dt
import json
import os
from pathlib import Path
import sys
import time

HERE = Path(__file__).resolve().parent
PROJECT = Path("/home/hzeng/project/MASKCO-Main")
EXT = "C-VRP_Cold-chainVehicleRoutingProblem"
REPEAT = PROJECT / EXT / "research/fixed_adapt_repeat_20261022/repeat02"
FROZEN = REPEAT / "workspace" / EXT / "scripts/static_profit"
sys.path.insert(0, str(FROZEN))


def read(path):
    return json.loads(Path(path).read_text(encoding="utf8"))


def event(out, phase, **values):
    row = dict(phase=phase, utc=dt.datetime.now(dt.timezone.utc).isoformat(),
               cpu_s=time.process_time(), monotonic=time.monotonic(), **values)
    with (out / "progress.jsonl").open("a", encoding="utf8") as stream:
        stream.write(json.dumps(row, allow_nan=False) + "\n")
    print(json.dumps(row), flush=True)


def train(repeat):
    import numpy as np
    import jax
    from fixed_repeat import save, training_streams, train_scope
    from experiment_scope import restricted_scope
    from training_data import load_teachers
    from profit_core import digest, partial_batch
    from profit_neural import ProfitMaskCO, Trainer, save_checkpoint
    from masked_loss_batch import balance_reconstruction_targets

    out = HERE / f"train_{repeat}"
    out.mkdir(exist_ok=False)
    t0 = time.perf_counter()
    event(out, "qualification", backend=jax.default_backend())
    if jax.default_backend() != "gpu":
        raise RuntimeError("GPU training backend required")
    jax.config.update("jax_default_matmul_precision", "default")
    original = REPEAT / f"outputs/panel/training/f0_r{repeat}"
    archived = read(original / "training_plan.json")
    base = read(HERE / "checkpoints.json")[f"f0_r{repeat}"]
    checkpoint = original / "checkpoint"
    if digest(checkpoint / "checkpoint.json") != base["metadata_sha256"]:
        raise ValueError("Archived reference checkpoint differs")
    ref = read(checkpoint / "checkpoint.json")
    spec = {k:archived[k] for k in ("id","fold","repeat","cases","train_seed","shuffle_seed","mask_seed")}
    teacher = HERE / "teachers.json"
    identity = digest(teacher)
    if (ref["steps"], ref["model"], ref["metadata"]["teacher_file_sha256"]) != (1440,dict(profile="maskco_256",variant="maskco_base",seed=spec["train_seed"]),identity):
        raise ValueError("Baseline model or teacher identity differs")
    if identity != archived["teacher_file_sha256"] or ref["metadata"]["seed_identity"] != spec:
        raise ValueError("Baseline schedule metadata differs")
    tasks = [dict(case=c,fold=0,role="train") for c in spec["cases"]]
    policy = train_scope({"teachers":{"0":dict(remote_path=str(teacher),sha256=identity,tasks=tasks)}},spec)
    with restricted_scope(policy):
        teachers = load_teachers(teacher, 0, spec["cases"])
        indices,masks = training_streams(len(teachers),1440,spec["train_seed"],spec["shuffle_seed"])
        if len(teachers) != 228 or list(indices) != archived["teacher_indices"] or [list(m) for m in masks] != archived["masks"]:
            raise ValueError("Training stream differs from original checkpoint")
        model = ProfitMaskCO(**ref["model"])
        trainer = Trainer(model, ref["learning_rate"], ref["weight_decay"])
        event(out, "matched", cases=len(tasks),teachers=len(teachers),root=spec["train_seed"],steps=1440)
        task,routes = teachers[indices[0]]
        first,_ = partial_batch(task,routes,masks[0],"maskco_base")
        first = balance_reconstruction_targets(first)
        weighted = first["row_weights"][...,None] * first["targets"]
        np.testing.assert_allclose((weighted*(first["adjacency"]==0)).sum()/weighted.sum(),0.5,rtol=1e-6)
        import jax.numpy as jnp
        args = trainer.state,trainer.opt_state,{k:jnp.asarray(v) for k,v in first.items()}
        trainer._step = trainer._step.lower(*args).compile()
        event(out, "compiled")
        with (out / "metrics.jsonl").open("x",encoding="utf8") as metrics:
            for i,idx in enumerate(indices):
                t,r = teachers[idx]
                batch,_ = partial_batch(t,r,masks[i],"maskco_base")
                row = trainer.step(balance_reconstruction_targets(batch))
                jax.block_until_ready((trainer.state,trainer.opt_state))
                if row["step"] != i+1 or row["updated_parameter_leaves"] <= 0:
                    raise ValueError("Optimizer did not update")
                metrics.write(json.dumps(dict(**row,teacher_index=int(idx)))+"\n")
                if i==0 or (i+1)%120==0:
                    metrics.flush()
                    event(out,"update",**row)
        metadata = dict(ref["metadata"], supervision="equal visible and hidden positive edge mass")
        save_checkpoint(out/"checkpoint",trainer,metadata)
        save(out/"completion.json",dict(status="COMPLETE",steps=trainer.steps,root=spec["train_seed"],
             teacher_sha256=identity,reference_checkpoint=base["metadata_sha256"],
             checkpoint_metadata_sha256=digest(out/"checkpoint/checkpoint.json"),
             wall_s=time.perf_counter()-t0,cpu_s=time.process_time()))
        event(out,"exported",steps=trainer.steps)


if __name__ == "__main__":
    train(int(sys.argv[1]))
