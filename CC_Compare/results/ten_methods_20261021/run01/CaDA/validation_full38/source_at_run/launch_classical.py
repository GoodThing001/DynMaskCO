"""Single-core bounded classical comparison using the existing audited entry."""
import argparse
import json
import os
from pathlib import Path
import subprocess
import sys
import time
sys.path.insert(0,str(Path(__file__).resolve().parents[1]))
from project_paths import EXTENSION_ROOT as EXT

def main():
    p=argparse.ArgumentParser();p.add_argument('--cpu',type=int,required=True)
    p.add_argument('--method',choices=['alns','vns'],required=True);p.add_argument('--out',type=Path,required=True)
    a=p.parse_args()
    for k in ['OMP_NUM_THREADS','OPENBLAS_NUM_THREADS','MKL_NUM_THREADS']:os.environ[k]='1'
    os.environ['JAX_PLATFORMS']='cpu';os.environ['PYTHONDONTWRITEBYTECODE']='1'
    import psutil
    psutil.Process().cpu_affinity([a.cpu])
    command=[sys.executable,'-B',str(EXT/'scripts/static_profit/run_validation_benchmarks.py'),
        '--group','main','--methods',a.method,'--seconds','60','--out',str(a.out)]
    a.out.parent.mkdir(parents=True,exist_ok=True)
    record=a.out.parent/(a.out.name+'_launcher.json')
    if a.out.exists() or record.exists():raise ValueError('fresh run required')
    record.write_text(json.dumps(dict(command=command,cpu=a.cpu,timeout_s=400,outer_test_enabled=False),indent=2))
    start=time.perf_counter()
    with (a.out.parent/(a.out.name+'.log')).open('x',encoding='utf-8') as log:
        child=subprocess.Popen(command,stdout=log,stderr=subprocess.STDOUT)
        try:code=child.wait(timeout=400)
        except subprocess.TimeoutExpired:child.kill();code=124
    (a.out.parent/(a.out.name+'_exit.json')).write_text(json.dumps(dict(exit_code=code,elapsed_s=time.perf_counter()-start)))
    return code

if __name__=='__main__':sys.exit(main())
