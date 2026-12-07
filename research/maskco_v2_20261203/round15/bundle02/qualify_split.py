"""Independently exercise the frozen native Split on three original-customer orders."""

import argparse
import os
from pathlib import Path
import shutil
import sys

from v1_v2_matched import read, write, qualify_native_split


def main():
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument("--project", type=Path, default=Path("/home/hzeng/project/MASKCO-Main"))
    parser.add_argument("--cpu", type=int, required=True)
    parser.add_argument("--output", type=Path, required=True)
    args = parser.parse_args()
    os.sched_setaffinity(0, {args.cpu})
    here = Path(__file__).resolve().parent
    sys.path.insert(0, str(args.project / "_maskco_cross_dataset_20261119"))
    import compare as study
    sys.path.insert(0, str(study.REPEAT / study.EXT / "scripts/static_profit"))
    import profit_core as core
    core._v2_export_base = core.ProfitTask
    access, core, _, _ = study.setup("SLOT")
    from exported_task import install
    inputs = read(here / "development_inputs.json")
    factory = install(core, access, inputs)
    args.output.mkdir(parents=True, exist_ok=False)
    native = args.output / "native"
    native.mkdir()
    for name in ("split_order.cpp", "split_order.so"):
        source = here.parent / "runs/smoke01/native" / name
        shutil.copyfile(source, native / name)
    sys.path[:0] = [str(here / "frozen_solver"), str(here / "v2/round02")]
    import pool_search
    import block_split
    block_split.HERE = native
    case = "vrppdl_be_fr_2_f_p100"
    scope = access.Scope("v2-original-native-split-development", frozenset({(0, "development", case)}),
                         frozenset({"initialize", "search"}))
    with access.restricted_scope(scope):
        result = qualify_native_split(factory(case))
    write(args.output / "qualification.json", result)
    print(result)


if __name__ == "__main__":
    main()
