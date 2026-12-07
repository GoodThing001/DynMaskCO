"""One remote eligibility check before the numeric worker loads weights."""
from __future__ import annotations

import argparse
import json
import os
import subprocess
import sys
from pathlib import Path


def main(argv=None):
    parser = argparse.ArgumentParser()
    parser.add_argument("--plan", type=Path, required=True)
    args = parser.parse_args(argv)
    plan = json.loads(args.plan.read_text(encoding="utf-8"))
    root = Path(plan["root"])
    ext = Path(plan["extension"])
    out = Path(plan["output_root"])
    cp = Path(plan["checkpoint_directory"])
    scope = Path(plan["scope_file"])
    if not all(p.is_absolute() for p in (root, ext, out, cp, scope)):
        raise ValueError("qualification paths must be absolute")
    if len(os.sched_getaffinity(0)) != 1:
        raise ValueError("one logical CPU affinity required")
    for key in ("OMP_NUM_THREADS", "OPENBLAS_NUM_THREADS", "MKL_NUM_THREADS"):
        if os.environ.get(key) != "1":
            raise ValueError(f"{key} must be one")
    if os.environ.get("JAX_PLATFORMS") != "cuda" or os.environ.get("CUDA_VISIBLE_DEVICES") != "0":
        raise ValueError("fixed shared GPU backend missing")
    if not (ext / "项目当前状态.md").is_file() or not cp.is_dir() or not scope.is_file():
        raise FileNotFoundError("project, checkpoint, or scope missing")
    if not all((cp / name).is_file() for name in ("checkpoint.json", "weights.npz")):
        raise FileNotFoundError("f0_r0 final checkpoint incomplete")
    sys.path.insert(0, str(ext / "scripts/static_profit"))
    import scipy
    from scipy.optimize import linprog, milp
    import jax
    import flax
    import optax
    from experiment_scope import Scope
    from profit_core import fold_definition, load_config, load_original
    from timed_search import guided_search, classical_search
    from profit_neural import CompiledPredictor
    if not all(callable(x) for x in (linprog, milp, guided_search, classical_search, CompiledPredictor)):
        raise TypeError("required solver or project interface unavailable")
    policy = Scope.from_dict(json.loads(scope.read_text(encoding="utf-8")))
    expected = {(0, "train", r["case"]) for r in plan["matrix_rows"]}
    if policy.allowed != expected or len(expected) != 38:
        raise ValueError("fold0/train scope differs from fixed matrix")
    train = fold_definition(0)["train"]
    if set(train) != {r["case"] for r in plan["matrix_rows"]}:
        raise ValueError("fold0/train source roles differ")
    config = load_config()
    for case in train:
        load_original(case, config)
    devices = jax.devices("gpu")
    if len(devices) != 1:
        raise ValueError("exactly one visible shared GPU required")
    free = subprocess.run(["nvidia-smi", "--query-gpu=memory.free,utilization.gpu",
        "--format=csv,noheader,nounits", "-i", "0"], capture_output=True,
        text=True, timeout=20, check=True).stdout.strip()
    free_mib, utilization = (int(v.strip()) for v in free.split(",")[:2])
    if free_mib < 5120:
        raise ValueError(f"GPU0 free memory {free_mib} MiB below 5120 MiB")
    receipt = {"status": "PASS", "cpu_affinity": sorted(os.sched_getaffinity(0)),
               "gpu": str(devices[0]), "gpu_free_mib": free_mib,
               "gpu_utilization_percent": utilization, "scipy": scipy.__version__,
               "jax": jax.__version__, "flax": flax.__version__, "optax": optax.__version__,
               "original_train_cases": len(train), "checkpoint": str(cp)}
    (out / "qualification.json").write_text(json.dumps(receipt, indent=2)+"\n", encoding="utf-8")
    return 0


if __name__ == "__main__":
    raise SystemExit(main())
