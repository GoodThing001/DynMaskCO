"""Import-only acceptance under the numerical worker environment."""

from __future__ import annotations

import importlib
import json
import os
import sys
from pathlib import Path


HERE = Path(__file__).resolve().parent
ROOT = Path("/home/hzeng/project/MASKCO-Main")
SOURCE = ROOT / "C-VRP_Cold-chainVehicleRoutingProblem/scripts/static_profit"
sys.path.insert(0, str(SOURCE))
MODULES = (
    "scipy", "jax", "flax", "optax", "experiment_scope", "profit_core",
    "timed_search", "profit_neural", "economic_destroy_worker",
    "action_calibration_search", "action_calibration_mechanism_v2",
    "entry", "real_worker", "qualify_remote",
)


def main() -> int:
    loaded = {}
    for name in MODULES:
        module = importlib.import_module(name)
        loaded[name] = getattr(module, "__file__", "BUILTIN")
    from experiment_scope import Scope, require_operation
    from profit_core import fold_definition, load_config, load_original, ProfitTask
    from timed_search import guided_search, classical_search
    from profit_neural import CompiledPredictor
    from economic_destroy_worker import load_frozen
    from action_calibration_search import Meter
    from action_calibration_mechanism_v2 import Provider
    if not all(callable(x) for x in (
        Scope.from_dict, require_operation, fold_definition, load_config,
        load_original, ProfitTask, guided_search, classical_search,
        CompiledPredictor, load_frozen, Meter, Provider,
    )):
        raise TypeError("one worker dependency interface is unavailable")
    if Path(loaded["experiment_scope"]).resolve() != (HERE / "experiment_scope.py").resolve():
        raise RuntimeError("deployed experiment_scope is not the imported source")
    print(json.dumps({"status": "PASS", "interpreter": sys.executable,
                      "cwd": os.getcwd(), "cpu_affinity": sorted(os.sched_getaffinity(0)),
                      "backend_env": {k: os.environ.get(k) for k in
                                      ("JAX_PLATFORMS", "CUDA_VISIBLE_DEVICES", "OMP_NUM_THREADS",
                                       "OPENBLAS_NUM_THREADS", "MKL_NUM_THREADS")},
                      "modules": loaded}, ensure_ascii=False))
    return 0


if __name__ == "__main__":
    raise SystemExit(main())
