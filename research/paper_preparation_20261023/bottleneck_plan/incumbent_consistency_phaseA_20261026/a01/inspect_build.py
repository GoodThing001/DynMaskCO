"""Inspect existing isolated native build prerequisites without model calls."""
import datetime
import json
from pathlib import Path
import shlex
import sys
import time
import traceback

HERE = Path(__file__).resolve().parent
ROOT = HERE.parents[4]
sys.path.insert(0, str(ROOT / 'C-VRP_Cold-chainVehicleRoutingProblem/tools'))
import action_calibration_t2_resume as transport

transport.LOCAL = HERE
REMOTE = '/home/hzeng/project/MASKCO-Main/C-VRP_Cold-chainVehicleRoutingProblem/research/incumbent_consistency_phaseA_20261026/a01'
PYTHON = '/home/hzeng/envs/MASKCO_env/bin/python'


def save(name, value):
    with (HERE / name).open('x', encoding='utf-8') as stream:
        json.dump(value, stream, indent=2, ensure_ascii=False, allow_nan=False)


def main():
    save('attempt.json', dict(started_utc=datetime.datetime.now(datetime.timezone.utc).isoformat(),
         phase='A_ONLY', remote=REMOTE, retries=0, build_seconds=1800,
         readback_seconds=60, CPU=1, threads=1, GPU=False, RSS_GiB=4,
         budget=[16, 5, 4, 4], phase_B_authorized=False, p07_started=False))
    code = r'''
import importlib.util,json,os,shutil,subprocess,sys,sysconfig,time
from pathlib import Path
start=time.perf_counter()
out=Path(REMOTE)
out.mkdir(parents=True,exist_ok=False)
os.sched_setaffinity(0,{1})
for k in ('OMP_NUM_THREADS','OPENBLAS_NUM_THREADS','MKL_NUM_THREADS','NUMEXPR_NUM_THREADS'):os.environ[k]='1'
os.environ['CUDA_VISIBLE_DEVICES']='';os.environ['JAX_PLATFORMS']='cpu'
import psutil
record=dict(status='INSPECTING',started_utc=__import__('datetime').datetime.now(__import__('datetime').timezone.utc).isoformat(),cpu_affinity=sorted(os.sched_getaffinity(0)),environment={k:os.environ.get(k) for k in ('OMP_NUM_THREADS','OPENBLAS_NUM_THREADS','MKL_NUM_THREADS','NUMEXPR_NUM_THREADS','CUDA_VISIBLE_DEVICES','JAX_PLATFORMS')},available_RAM_bytes=psutil.virtual_memory().available,free_disk_bytes=shutil.disk_usage(str(out)).free,admission_attempts=1,passModel=0,setSolution=0,getSolution=0,run=0,solve=0,presolve=0,route_evaluations=0)
record['resource_admitted']=record['available_RAM_bytes']>=4*1024**3 and record['free_disk_bytes']>=4*1024**3
if record['resource_admitted']:
 record['executables']={k:shutil.which(k) for k in ('g++','gcc','cmake','ninja','make','meson','git')}
 record['packages']={}
 for name in ('pybind11','mesonpy','mesonbuild','numpy','scipy','psutil'):
  spec=importlib.util.find_spec(name)
  record['packages'][name]=None if spec is None else spec.origin
 record['python_include']=sysconfig.get_path('include')
 record['Python_h_exists']=(Path(record['python_include'])/'Python.h').is_file()
 record['pybind11_headers']={str(p):p.is_file() for p in (Path('/usr/include/pybind11/pybind11.h'),Path('/usr/local/include/pybind11/pybind11.h'),Path(sys.prefix)/'include/pybind11/pybind11.h')}
 if record['packages']['pybind11']:
  import pybind11
  record['pybind11_include']=pybind11.get_include()
 record['compiler_version']=subprocess.run(['g++','--version'],capture_output=True,text=True,timeout=5,check=True).stdout.splitlines()[0] if record['executables']['g++'] else None
 import scipy
 record['scipy_version']=scipy.__version__
 record['scipy_highspy_files']=sorted(p.name for p in (Path(scipy.__file__).parent/'optimize/_highspy').iterdir())
 record['status']='PREREQUISITES_RECORDED'
else:record['status']='RESOURCE_ADMISSION_FAILED'
record['elapsed_s']=time.perf_counter()-start
(out/'prerequisites.json').write_text(json.dumps(record,indent=2))
print(json.dumps(record))
'''.replace('REMOTE', repr(REMOTE))
    command = 'exec /usr/bin/taskset -c 1 /usr/bin/timeout --kill-after=2s 30s ' + PYTHON + ' -B -c ' + shlex.quote(code)
    (HERE / 'inspect_command.txt').write_text(command + '\n', encoding='utf-8')
    client = None
    started = time.perf_counter()
    try:
        client, _ = transport.connect(ROOT / '.vscode/sftp.json')
        value = json.loads(transport.remote_exec(client, command))
        value['transport_wall_s'] = time.perf_counter() - started
        save('prerequisites.json', value)
        print(json.dumps(value))
    except BaseException as exc:
        save('inspection_failure.json', dict(error=type(exc).__name__, message=str(exc), traceback=traceback.format_exc(), retries=0))
        raise
    finally:
        if client:
            client.close()


if __name__ == '__main__':
    main()
