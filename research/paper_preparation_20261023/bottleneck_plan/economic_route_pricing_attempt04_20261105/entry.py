"""Single future worker/control entry; disabled plans stop before project imports."""
from __future__ import annotations

import argparse
import csv
import json
import os
import sys
from pathlib import Path

from control import run_protocol, save_progress


HERE = Path(__file__).resolve().parent
ROOT = next((p for p in HERE.parents
             if (p / "C-VRP_Cold-chainVehicleRoutingProblem" / "项目当前状态.md").is_file()), None)
if ROOT is None:
    raise RuntimeError("project root cannot be resolved from entry location")
EXT = ROOT / "C-VRP_Cold-chainVehicleRoutingProblem"
FROZEN = {
    "guided_search": EXT / "scripts/static_profit/timed_search.py",
    "alns_search": EXT / "scripts/static_profit/timed_search.py",
    "route_task": EXT / "scripts/static_profit/profit_core.py",
    "strict_route": EXT / "comparisons/static_coldchain/adapters/publication_model_v1_strict.py",
    "independent_audit": EXT / "tools/preflight_publication_model_v1.py",
    "checkpoint_loader": EXT / "scripts/static_profit/economic_destroy_worker.py",
    "meter": EXT / "scripts/static_profit/action_calibration_search.py",
    "source_matrix": HERE / "matrix_380_DISABLED.csv",
    "source_recipe": HERE / "recipe_DISABLED.json",
}


def output_paths(out: Path) -> dict[str, Path]:
    out = Path(out).resolve()
    return {"root": out, "progress": out / "progress.json",
            "events": out / "events.jsonl", "cells": out / "cells",
            "audits": out / "audits", "cost": out / "cost",
            "recovery": out / "recovery"}


def execute(matrix: list[dict], paths: dict[str, Path], bindings) -> dict:
    """The same control call used by the future real binding and local stand-ins."""
    return run_protocol(matrix=matrix, progress_path=paths["progress"],
                        qualify=lambda: bindings.qualify(paths),
                        integrate=lambda: bindings.integrate(paths),
                        load=lambda: bindings.load(paths),
                        run_cell=lambda cell: bindings.run_cell(cell, paths),
                        audit_all=lambda: bindings.audit_all(paths),
                        close_cost=lambda: bindings.close_cost(paths),
                        decide_once=lambda: bindings.decide_once(paths),
                        usage_snapshot=bindings.usage_snapshot,
                        finalize_cost=lambda: bindings.finalize_cost(paths))


def main(argv=None) -> int:
    parser = argparse.ArgumentParser()
    parser.add_argument("--plan", type=Path, required=True)
    parser.add_argument("--out", type=Path, required=True)
    args = parser.parse_args(argv)
    if not args.plan.is_absolute() or not args.out.is_absolute():
        raise ValueError("entry plan and output paths must be absolute")
    plan = json.loads(args.plan.read_text(encoding="utf-8"))
    if plan.get("enabled") is not True or plan.get("authorization") != "AUTHORIZED_ECONOMIC_ROUTE_PRICING_ATTEMPT04_ONCE":
        print("PREPARED_NOT_AUTHORIZED: no worker or project import started")
        return 2
    if (Path(plan["root"]).resolve() != ROOT.resolve() or
            Path(plan["extension"]).resolve() != EXT.resolve() or
            Path(plan["output_root"]).resolve() != args.out.resolve()):
        raise ValueError("deployed project hierarchy or output root differs")
    backend = plan.get("backend_env")
    if (not isinstance(backend, dict) or backend.get("JAX_PLATFORMS") != "cuda" or
            any(backend.get(k) != "1" for k in ("OMP_NUM_THREADS", "OPENBLAS_NUM_THREADS", "MKL_NUM_THREADS")) or
            backend.get("CUDA_VISIBLE_DEVICES") != "0"):
        raise ValueError("single-thread shared-GPU backend environment missing")
    cpu = plan.get("cpu_affinity_core")
    if type(cpu) is not int or cpu < 0:
        raise ValueError("one explicit logical CPU required")
    os.environ.update(backend)
    if hasattr(os, "sched_setaffinity"):
        os.sched_setaffinity(0, {cpu})
    else:
        import psutil
        psutil.Process().cpu_affinity([cpu])
    with FROZEN["source_matrix"].open(encoding="utf-8", newline="") as stream:
        matrix = list(csv.DictReader(stream))
    if len(matrix) != 380 or any(r["enabled"] != "False" for r in matrix):
        raise ValueError("frozen disabled source matrix differs")
    from real_worker import RealBindings
    bindings = RealBindings(plan, matrix)
    result = execute(matrix, output_paths(args.out), bindings)
    return 0 if result["status"] == "WORKER_COMPLETE" else 1


def safe_main(argv=None) -> int:
    arguments = list(sys.argv[1:] if argv is None else argv)
    try:
        return main(arguments)
    except Exception as exc:
        if "--out" in arguments:
            index = arguments.index("--out")
            if index + 1 < len(arguments):
                out = Path(arguments[index + 1])
                if out.is_absolute():
                    progress = out / "progress.json"
                    if not progress.exists():
                        save_progress(progress, {"status": "NOT_COMPLETE", "phase": "closed",
                            "stop_reason": {"type": type(exc).__name__, "message": str(exc),
                                            "phase": "entry_preflight"},
                            "usage_at_stop": "UNKNOWN"})
        print(f"{type(exc).__name__}: {exc}", file=sys.stderr)
        return 1


if __name__ == "__main__":
    raise SystemExit(safe_main())
