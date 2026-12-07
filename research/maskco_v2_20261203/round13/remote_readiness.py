"""Read current Linux resources and frozen solver dependencies without modifying the host."""

import argparse
import json
from pathlib import Path
import sys

ROOT = Path(__file__).resolve().parents[3]
sys.path.insert(0, str(ROOT / "research/paper_preparation_20261023/bottleneck_plan/maskco_masked_reconstruction_20261118/run01"))
from host_access import connect, remote_python, transport

transport.LOCAL = Path(__file__).resolve().parent


PROBE = r'''
import os,json,shutil,psutil,importlib.metadata as md
from pathlib import Path
root=Path('/home/hzeng/project/MASKCO-Main')
extension=root/'C-VRP_Cold-chainVehicleRoutingProblem'
study=extension/'research/_maskco_supplementary_20261127/factorial_confirm01'
loads=psutil.cpu_percent(interval=2,percpu=True)
cores={}
for cpu in os.sched_getaffinity(0):
    topology=Path(f'/sys/devices/system/cpu/cpu{cpu}/topology')
    key=tuple((topology/name).read_text().strip() for name in ('physical_package_id','core_id'))
    cores.setdefault(key,[]).append(cpu)
versions={}
for name in ('jax','jaxlib','flax','optax','numpy','numba','psutil','paramiko'):
    try: versions[name]=md.version(name)
    except md.PackageNotFoundError: versions[name]=None
native=list(study.glob('*.so')) if study.is_dir() else []
training=extension/'research/fixed_adapt_repeat_20261022/repeat02/outputs/panel/training/f0_r0/checkpoint'
alternate=root/'_ofs01r/w/C-VRP_Cold-chainVehicleRoutingProblem/scripts/static_profit'
print(json.dumps(dict(
    available_ram_GiB=psutil.virtual_memory().available/2**30,
    free_disk_GiB=shutil.disk_usage(root).free/2**30,
    eligible_physical_cores=[dict(cpu=min(v),siblings=v,load=max(loads[c] for c in v))
                            for v in cores.values() if max(loads[c] for c in v)<25],
    lightest_physical_cores=sorted([dict(cpu=min(v),siblings=v,load=max(loads[c] for c in v))
                                   for v in cores.values()],key=lambda row:row['load'])[:8],
    active_python_processes=[dict(pid=p.info['pid'],name=p.info['name'])
                             for p in psutil.process_iter(['pid','name'])
                             if 'python' in (p.info['name'] or '').lower()],
    versions=versions,gxx=shutil.which('g++'),study=str(study),
    frozen_files={name:(study/name).is_file() for name in
                  ('pool_search.py','masked_repair.cpp','block_split.py','split_order.cpp','calibration.py','calibrated.json')},
    native_libraries=[p.name for p in native],
    checkpoint_files={name:(training/name).is_file() for name in ('weights.npz','opt_state.npz','checkpoint.json')},
    runtime_scripts={name:(alternate/name).is_file() for name in ('profit_core.py','profit_neural.py','experiment_scope.py')},
    prospective=(extension/'research/_maskco_unified_external_20261120/prospective01/external_common.py').is_file(),
    alternate_studies={str(parent):[p.name for p in parent.glob('*') if p.is_dir() and
                       any(token in p.name for token in ('supplementary','unified_external','cross_dataset'))]
                       for parent in (root,extension,extension/'research')},
    root_study_files={name:(root/'_maskco_supplementary_20261127/factorial_confirm01'/name).is_file()
                      for name in ('pool_search.py','masked_repair.so','split_order.so')},
    root_prospective=(root/'_maskco_unified_external_20261120/prospective01/external_common.py').is_file()
)))
'''


def main():
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument("--output", type=Path, required=True)
    args = parser.parse_args()
    if args.output.exists():
        parser.error("choose a new output file")
    with connect() as client:
        result = json.loads(remote_python(client, PROBE))
    args.output.write_text(json.dumps(result, indent=2) + "\n", encoding="utf-8")
    print(json.dumps(result, indent=2))


if __name__ == "__main__":
    main()
