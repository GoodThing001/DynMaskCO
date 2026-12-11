"""Stage the original V1 source and checkpoint in a round142 Linux bundle."""

import argparse
from pathlib import Path
from shutil import copyfile


HERE = Path(__file__).resolve().parent
ROOT = HERE.parents[2]
EXT = Path("C-VRP_Cold-chainVehicleRoutingProblem")
PAPER = ROOT / "research/paper_preparation_20261023/bottleneck_plan"
FROZEN = PAPER / "supplementary_20261127/factorial_confirm01"
SOURCES = ("pool_search.py", "masked_repair.cpp", "block_split.py", "split_order.cpp",
           "calibration.py", "calibrated.json")


def copy_to(source, target):
    target.parent.mkdir(parents=True, exist_ok=True)
    copyfile(source, target)


def stage(bundle):
    destination = bundle / HERE.relative_to(ROOT)
    if not bundle.is_dir() or bundle == ROOT:
        raise ValueError("Use the existing, private round142 deployment directory")
    assets = destination / "v1"
    for file in SOURCES:
        copy_to(FROZEN / file, assets / file)
    copy_to(PAPER / "maskco_masked_reconstruction_20261118/inference_inputs/base_inputs.py",
            assets / "base_inputs.py")
    for file in ("checkpoint.json", "weights.npz", "optimizer.npz"):
        copy_to(ROOT / "archive/project_baseline_20261203/checkpoints/f0_r0" / file, assets / "f0_r0" / file)
    copy_to(HERE / "v1_native.py", destination / "v1_native.py")

    needed = (
        "scripts/static_profit/profit_neural.py",
        "tools/run_dev72_clock.py",
        "results/static_delivery/publication_protocol_v1_scientific_freeze_20261021/FREEZE_LOCK.json",
        "results/static_delivery/publication_protocol_v1_preflight_20261021/geometry_folds.json",
        "data/classic_static_sources_20261020/VRPTWQ_Solomon/instances/vrptwq_instances/r101.txt",
    )
    for file in needed:
        copy_to(ROOT / EXT / file, bundle / EXT / file)
    for package in ("models", "helpers", "modules"):
        source = ROOT / "MASKCO_code" / package
        for module in sorted(source.glob("*.py")):
            copy_to(module, bundle / module.relative_to(ROOT))
    for package in ("training", "decoding"):
        package_marker = Path("MASKCO_code") / package / "__init__.py"
        copy_to(ROOT / package_marker, bundle / package_marker)


def main():
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument("--bundle", type=Path, required=True)
    args = parser.parse_args()
    stage(args.bundle.resolve())


if __name__ == "__main__":
    main()
