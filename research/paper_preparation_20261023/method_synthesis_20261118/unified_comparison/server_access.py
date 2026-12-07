"""Read-only preflight of the MASKCO research host for the XTW comparison."""
import json
import shlex
import sys
from pathlib import Path

HERE = Path(__file__).resolve().parent
ROOT = next(p for p in HERE.parents if (p / 'CC_Compare/configs/methods.json').is_file())
sys.path.insert(0, str(ROOT / 'C-VRP_Cold-chainVehicleRoutingProblem/tools'))
import action_calibration_t2_resume as transport

transport.LOCAL = HERE
REMOTE = '/home/hzeng/project/MASKCO-Main'
PYTHON = '/home/hzeng/envs/MASKCO_env/bin/python'


def probe():
    code = """import json, pathlib, shutil, psutil, importlib.metadata as md
from pathlib import Path
root=Path('/home/hzeng/project/MASKCO-Main')
def version(s):
    try: return md.version(s)
    except md.PackageNotFoundError: return None
folders=['_route_split_C_20261118','CC_Compare/models','C-VRP_Cold-chainVehicleRoutingProblem/scripts/comparison_methods_v2','C-VRP_Cold-chainVehicleRoutingProblem/research/comparison_stage3_20261022/run04_cpu_resume/outputs']
print(json.dumps(dict(available={s:(root/s).is_dir() for s in folders},deps={s:version(s) for s in ['torch','torch-geometric','psutil','numpy','ortools','pyvrp','rl4co','tensordict']},envs=sorted(p.name for p in Path('/home/hzeng/envs').iterdir() if p.is_dir()),disk_GiB=shutil.disk_usage(root).free//2**30,ram_GiB=psutil.virtual_memory().available//2**30)))"""
    connection, _ = transport.connect(ROOT / '.vscode/sftp.json')
    try:
        info = json.loads(transport.remote_exec(connection, PYTHON + ' -B -c ' + shlex.quote(code)))
        print(json.dumps(info, indent=2))
    finally:
        connection.close()


if __name__ == '__main__':
    probe()
