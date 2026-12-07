"""Read the original Linux solver modules and available isolated Python environments."""

import argparse
import json
from pathlib import Path
import sys

HERE = Path(__file__).resolve().parent
sys.path.insert(0, str(HERE.parent / "round13"))
from remote_readiness import connect, remote_python
from host_access import transport

transport.LOCAL = HERE


FILES = {
    "compare.py": "_maskco_cross_dataset_20261119/compare.py",
    "slot_worker.py": "_maskco_distance_slot_20261119/worker.py",
    "external_common.py": "_maskco_unified_external_20261120/prospective01/external_common.py",
    "pool_search.py": "_maskco_supplementary_20261127/factorial_confirm01/pool_search.py",
    "p7_native.py": "_maskco_supplementary_20261127/p7_native.py",
    "masked_repair.cpp": "_maskco_supplementary_20261127/factorial_confirm01/masked_repair.cpp",
    "block_split.py": "_maskco_supplementary_20261127/factorial_confirm01/block_split.py",
    "split_order.cpp": "_maskco_supplementary_20261127/factorial_confirm01/split_order.cpp",
    "calibration.py": "_maskco_supplementary_20261127/factorial_confirm01/calibration.py",
    "calibrated.json": "_maskco_supplementary_20261127/factorial_confirm01/calibrated.json",
}


def main():
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument("--output", type=Path, required=True)
    args = parser.parse_args()
    args.output.mkdir(parents=True, exist_ok=False)
    code = '''import json,sys
from pathlib import Path
envs=Path('/home/hzeng/envs')
root=Path('/home/hzeng/project/MASKCO-Main')
print(json.dumps(dict(python=sys.version, numba_environments=[str(p) for p in envs.glob('*/lib/python*/site-packages/numba-*.dist-info')],p7_insertion_library=(root/'_maskco_supplementary_20261127/p7_native01/classical_insertion.so').is_file(),checkpoint_files=[p.name for p in (root/'C-VRP_Cold-chainVehicleRoutingProblem/research/fixed_adapt_repeat_20261022/repeat02/outputs/panel/training/f0_r0/checkpoint').iterdir()])))'''
    with connect() as client:
        inventory = json.loads(remote_python(client, code))
        with client.open_sftp() as sftp:
            for name, source in FILES.items():
                source = "/home/hzeng/project/MASKCO-Main/" + source
                try:
                    sftp.get(source, str(args.output / name))
                except FileNotFoundError:
                    inventory.setdefault("missing_source_files", []).append(source)
    (args.output / "inventory.json").write_text(json.dumps(inventory, indent=2) + "\n", encoding="utf-8")
    print(json.dumps(inventory, indent=2))


if __name__ == "__main__":
    main()
