"""Export admitted development inputs and unchanged solver modules for Linux comparison."""

import argparse
import json
from pathlib import Path
import shutil
import sys

HERE = Path(__file__).resolve().parent
PROJ = HERE.parent
ROOT = PROJ.parents[1]
sys.path.insert(0, str(PROJ / "data"))
from admission_dev import FreightDevTask, development_entries, read_json


V2_FILES = {
    "round01": ("replay.py", "directed_features.py"),
    "round02": ("neural_preference.py", "incremental_split.py", "vector_features.py", "route_pool.py"),
    "round03": ("neighborhood_opportunity.py", "state_search.py", "incremental_action_features.py", "jit_alns.py"),
    "round04": ("staged.py",),
}
FROZEN_FILES = ("pool_search.py", "masked_repair.cpp", "block_split.py", "split_order.cpp", "calibration.py", "calibrated.json")


def write(path, data):
    path.write_text(json.dumps(data, indent=2, allow_nan=False) + "\n", encoding="utf-8")


def main():
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument("--output", type=Path, required=True)
    args = parser.parse_args()
    output = args.output.resolve()
    output.mkdir(parents=True, exist_ok=False)
    admitted = read_json(PROJ / "data/admission_dev01.json")["cases"]
    cases = {}
    for case, entry in sorted(development_entries().items()):
        task = FreightDevTask(case)
        initial = task.initial()
        audit = task.evaluate(initial, audit=True)
        registration = admitted[case]
        if task.identity() != registration["case_identity"] or initial != tuple(map(tuple, registration["initial_routes"])):
            raise ValueError("Export source or ordered common initializer differs")
        if abs(audit["net_benefit_U"] - registration["initial_audit"]["net_benefit_U"]) > 1e-7:
            raise ValueError("Export initial value differs")
        cases[case] = dict(identity=task.identity(), nodes=task.ins["nodes"], distance=task.ins["distance"],
                           geometry=task.ins["geometry_sha256"], source_node_ids=task.source_node_ids,
                           raw_sha256=task.ins["sha256"], condition=task.condition, config=task.c,
                           day=entry["source_delivery_day"], country=entry["country"],
                           initial_routes=initial, initial_audit=audit)
    write(output / "development_inputs.json", dict(scope="ten admitted index2 development days", cases=cases,
                                                   confirmation_days_used=0))
    for folder, names in V2_FILES.items():
        destination = output / "v2" / folder
        destination.mkdir(parents=True)
        for name in names:
            shutil.copyfile(PROJ / folder / name, destination / name)
    folds = read_json(PROJ / "round03/customer_rankers01/metrics.json")
    model_root = output / "models"
    model_root.mkdir()
    for fold in folds["folds"]:
        day = fold["held_out_day"]
        destination = model_root / day
        destination.mkdir()
        source = PROJ / "round03/customer_rankers01" / day / fold["fits"]["raw_gap"]["artifact"]
        shutil.copyfile(source, destination / "raw_gap.npz")
    write(model_root / "folds.json", folds)
    frozen = output / "frozen_solver"
    frozen.mkdir()
    original = ROOT / "research/paper_preparation_20261023/bottleneck_plan/supplementary_20261127/factorial_confirm01"
    for name in FROZEN_FILES:
        shutil.copyfile(original / name, frozen / name)
    helper = original.parent / "p7_native.py"
    shutil.copyfile(helper, output / "v2/p7_native.py")
    shutil.copyfile(HERE / "v1_v2_matched.py", output / "v1_v2_matched.py")
    shutil.copyfile(HERE / "exported_task.py", output / "exported_task.py")
    shutil.copyfile(HERE / "qualify_split.py", output / "qualify_split.py")
    for name in ("linux_batch.py", "audit_linux.py", "chain_linux.py"):
        shutil.copyfile(HERE / name, output / name)
    write(output / "bundle.json", dict(scope="known development only", cases=sorted(cases),
                                       candidate="fixed45 ALNS_JIT_V2 then remaining hybrid224 frontier",
                                       v1="frozen ORDER_SPLIT / f0_r0 / seed2000 / steps1440",
                                       solver_sources=list(FROZEN_FILES), numba_required=True))
    print(json.dumps(dict(cases=len(cases), initial_audits=len(cases), output=str(output))))


if __name__ == "__main__":
    main()
