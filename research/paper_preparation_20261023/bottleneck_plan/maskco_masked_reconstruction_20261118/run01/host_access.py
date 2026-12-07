"""Connection and read-only resource inspection for the paired reconstruction run."""
import json
from pathlib import Path
import shlex
import sys

HERE = Path(__file__).resolve().parent
ROOT = next(p for p in HERE.parents if (p / "CC_Compare/configs/methods.json").exists())
sys.path.insert(0, str(ROOT / "C-VRP_Cold-chainVehicleRoutingProblem/tools"))
import action_calibration_t2_resume as transport

transport.LOCAL = HERE
PROJECT = "/home/hzeng/project/MASKCO-Main"
RUN = PROJECT + "/_maskco_reconstruction_balance_20261118"
PYTHON = "/home/hzeng/envs/MASKCO_env/bin/python"
SESSION = "maskco_reconstruction_balance_20261118"


def connect():
    return transport.connect(ROOT / ".vscode/sftp.json")[0]


def remote_python(client, code):
    return transport.remote_exec(client, PYTHON + " -B -c " + shlex.quote(code))


def probe():
    code = """import os, json, shutil, psutil, subprocess
from pathlib import Path
r=Path('/home/hzeng/project/MASKCO-Main')
p=r/'C-VRP_Cold-chainVehicleRoutingProblem/research/fixed_adapt_repeat_20261022/repeat02/outputs/panel/training'
s=r/'_ofs01r/w/C-VRP_Cold-chainVehicleRoutingProblem/scripts/static_profit'
gpu=subprocess.check_output(['nvidia-smi','--query-gpu=index,name,memory.free,utilization.gpu','--format=csv,noheader,nounits'],text=True)
affinity=sorted(os.sched_getaffinity(0))
load=psutil.cpu_percent(interval=1,percpu=True)
print(json.dumps(dict(gpu=gpu.splitlines(),cpu_lightest=sorted(affinity,key=lambda i:load[i])[:6],ram_GiB=round(psutil.virtual_memory().available/2**30,1),disk_GiB=round(shutil.disk_usage(r).free/2**30,1),base={k:sorted(x.name for x in (p/k/'checkpoint').glob('*')) for k in ['f0_r0','f0_r1']},scripts={k:(s/k).is_file() for k in ['profit_core.py','profit_neural.py','fixed_repeat.py','experiment_scope.py']},development_dirs=sorted(x.name for x in r.glob('_*') if ('timewindow_B' in x.name or 'current_state_B' in x.name or 'route_split_D' in x.name)),run_exists=(r/'_maskco_reconstruction_balance_20261118').exists())))"""
    with connect() as client:
        info = json.loads(remote_python(client, code))
    (HERE / "resource_preflight.json").write_text(json.dumps(info, indent=2), encoding="utf8")
    print(json.dumps(info))


if __name__ == "__main__":
    probe()

