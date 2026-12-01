"""Read the existing cold-chain server and checkpoint inventory."""
import json
from pathlib import Path
import sys

HERE = Path(__file__).resolve().parent
sys.path.insert(0, str(HERE.parent / "maskco_masked_reconstruction_20261118/run01"))
from host_access import connect, remote_python
from action_calibration_t2_resume import remote_exec

PROBE = """
import json, os, shutil
from pathlib import Path
import psutil
root = Path('/home/hzeng/project/MASKCO-Main')
retail = root / '_maskco_unified_external_20261120/retail01'
train = root / 'C-VRP_Cold-chainVehicleRoutingProblem/research/fixed_adapt_repeat_20261022/repeat02/outputs/panel/training'
load = psutil.cpu_percent(interval=2, percpu=True)
physical = {}
for cpu in os.sched_getaffinity(0):
    topology = Path(f'/sys/devices/system/cpu/cpu{cpu}/topology')
    key = tuple((topology / name).read_text().strip() for name in ('physical_package_id', 'core_id'))
    physical.setdefault(key, []).append(cpu)
print(json.dumps(dict(
    ram_gib=psutil.virtual_memory().available/2**30,
    disk_gib=shutil.disk_usage(root).free/2**30,
    eligible_cores=[min(cpus) for cpus in physical.values() if max(load[c] for c in cpus) < 40],
    retail_files=sorted(p.name for p in retail.iterdir()) if retail.is_dir() else [],
    checkpoints={name: (train/name/'checkpoint/weights.npz').is_file() for name in ('f0_r0','f0_r1','f0_r2')},
    prospective=(root/'_maskco_unified_external_20261120/prospective01/external_common.py').is_file(),
)))
"""

if __name__ == "__main__":
    with connect() as client:
        info = json.loads(remote_python(client, PROBE))
    (HERE / "remote_resources.json").write_text(json.dumps(info, indent=2), encoding="utf8")
    print(json.dumps(info))
