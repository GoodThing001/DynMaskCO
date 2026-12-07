"""Assemble the native-prefix worker from qualified, already-exported inputs."""

import argparse
import json
from pathlib import Path
import shutil


HERE = Path(__file__).resolve().parent
PROJ = HERE.parent
PREVIOUS = PROJ / "round15/bundle02"
FROZEN = ("pool_search.py", "masked_repair.cpp", "block_split.py", "split_order.cpp", "calibration.py", "calibrated.json")


def read(path):
    return json.loads(path.read_text(encoding="utf8"))


def main():
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument("--output", type=Path, required=True)
    args = parser.parse_args()
    inputs = read(PREVIOUS / "development_inputs.json")
    identity = read(PREVIOUS.parent / "solver_source_identity01.json")
    previous = read(PREVIOUS / "bundle.json")
    archived = PROJ.parents[1] / ("archive/project_baseline_20261203/tree/research/paper_preparation_20261023/"
                                  "bottleneck_plan/supplementary_20261127/factorial_confirm01")
    check = {name: (PREVIOUS / "frozen_solver" / name).read_bytes() == (archived / name).read_bytes() for name in FROZEN}
    if (inputs["confirmation_days_used"] != 0 or len(inputs["cases"]) != 10
        or sorted(inputs["cases"]) != previous["cases"] or identity["status"] != "PASS"
        or identity["byte_equal_to_existing_linux_frozen_solver"] != check or not all(check.values())):
        raise ValueError("Prior admitted cases or frozen native source bytes differ")
    out = args.output.resolve()
    out.mkdir(parents=True, exist_ok=False)
    for name in ("development_inputs.json", "exported_task.py", "v1_v2_matched.py"):
        shutil.copyfile(PREVIOUS / name, out / name)
    shutil.copytree(PREVIOUS / "frozen_solver", out / "frozen_solver")
    shutil.copytree(PREVIOUS / "v2", out / "v2")
    (out / "v2/round16").mkdir()
    shutil.copyfile(PROJ / "round16/local_bound.py", out / "v2/round16/local_bound.py")
    shutil.copyfile(HERE / "v1_then_economics.py", out / "v1_then_economics.py")
    (out / "bundle.json").write_text(json.dumps({
        "cases": sorted(inputs["cases"]), "confirmation_days_used": 0,
        "frozen_sources_equal_archived_and_matched_linux": check,
        "portable_evaluator_and_inputs": "round15/bundle02",
        "native_checkpoint": "ORDER_SPLIT / f0_r0 / seed2000 / 1440 updates",
        "suffix": "round04 exact frontier plus round16 local bound; no additional weights",
        "clock": "original native SearchClock.start and absolute budget across both phases",
    }, indent=2) + "\n", encoding="utf8")


if __name__ == "__main__":
    main()
