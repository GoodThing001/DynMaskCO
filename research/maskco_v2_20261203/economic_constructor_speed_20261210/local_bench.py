"""Run the paired benchmark with the project's Windows-native frozen solver."""
from concurrent.futures import ThreadPoolExecutor
import gzip
import json
import os
from pathlib import Path
import subprocess
import sys
from unittest.mock import patch

import bench

HERE = Path(__file__).resolve().parent
HOLDOUT = HERE.parent / "quick_first_holdout_20261210"


def worker(cells, cpu):
    frozen = bench.run.load("windows_frozen", HERE.parent / "round165/solve.py")
    from v2_arms import run as alns_entry
    import v2_arms

    trial = frozen.trial
    with frozen.on_cpu(cpu), patch.object(v2_arms, "run", alns_entry):
        bench.run.install(trial, v2_arms)
        trial.sized_evaluator(1000)
        trial.nearest_constructor(1000)
        op = frozen.kernel(frozen.binary(1000), True)
        combined = frozen.load_module("economic_combinations", frozen.HERE / "combined/recipe.py")
        groups = frozen.load_module("spatial_restarts", frozen.HERE / "route_online/run.py")
        with patch.object(combined, "group_choices", return_value=groups.Choice):
            bench.run_cells(cells, cpu, op, op.granular_step, combined, trial)


def main():
    tag = sys.argv[1]
    folder = HERE / tag
    inputs = json.loads((HOLDOUT / "analysis_membership.json").read_text(encoding="utf-8"))
    items = bench.assigned_cells(inputs, HOLDOUT / "holdout_panel.json")
    if len(sys.argv) > 2 and sys.argv[2] == "lane":
        i = int(sys.argv[3])
        cores = list(map(int, sys.argv[4:]))
        bench.HERE = folder
        worker(items[i::len(cores)], cores[i])
        return
    cores = list(map(int, sys.argv[2:]))
    if not cores:
        raise ValueError("Specify one available logical CPU per physical core")
    folder.mkdir()
    env = dict(os.environ, OMP_NUM_THREADS="1", OPENBLAS_NUM_THREADS="1", MKL_NUM_THREADS="1",
               NUMBA_NUM_THREADS="1", JAX_PLATFORMS="cpu", CUDA_VISIBLE_DEVICES="")
    (folder / "resources.json").write_text(json.dumps(dict(cores=cores, host="Windows workstation")),
                                           encoding="utf-8")

    def launch(index):
        with (folder / f"lane{index}.log").open("x", encoding="utf-8") as out:
            return subprocess.run([sys.executable, "-X", "utf8", "-B", __file__, tag, "lane", str(index),
                                   *map(str, cores)], stdout=out, stderr=subprocess.STDOUT, env=env).returncode

    with ThreadPoolExecutor(max_workers=len(cores)) as pool:
        codes = list(pool.map(launch, range(len(cores))))
    rows = []
    for file in sorted(folder.glob("*.json.gz")):
        with gzip.open(file, "rt", encoding="utf-8") as src:
            rows.append(json.load(src))
    expected = len(inputs["eligible"]) + len(items) * len(bench.BUDGETS) * len(bench.ARMS)
    status = int(any(codes) or len(rows) != expected)
    with gzip.open(HERE / f"{tag}_receipts.json.gz", "xt", encoding="utf-8") as out:
        json.dump(dict(exit=str(status), rows=rows, returncodes=codes), out, allow_nan=False)
    raise SystemExit(status)


if __name__ == "__main__":
    main()
