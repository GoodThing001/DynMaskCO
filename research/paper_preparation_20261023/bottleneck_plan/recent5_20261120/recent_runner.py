"""Durable single-core execution of predeclared case/seed blocks on the reference host."""
from concurrent.futures import ThreadPoolExecutor
from datetime import datetime, timezone
from pathlib import Path
import sys
import json
import os
import subprocess
import threading
import time
import traceback
import psutil

HERE=Path(__file__).resolve().parent
CFG=json.loads((HERE/"phase.json").read_text())
OUT=HERE/"out"
ENVBASE="/home/hzeng/envs/"
NO_TORCH={"ORDER_SPLIT","PyVRP"}
now=lambda: datetime.now(timezone.utc).isoformat()


def available():
    loads=psutil.cpu_percent(interval=1,percpu=True)
    packages={}
    for logical in os.sched_getaffinity(0):
        path=Path(f"/sys/devices/system/cpu/cpu{logical}/topology")
        core=tuple((path/tag).read_text().strip() for tag in ("physical_package_id","core_id"))
        packages.setdefault(core,[]).append(logical)
    groups=sorted(packages.values(),key=lambda group:(max(loads[k] for k in group),min(group)))
    return [min(g) for g in groups if max(loads[k] for k in g)<40.][:min(24,int(psutil.virtual_memory().available//(4.5*2**30)))]


def main():
    OUT.mkdir()
    cores=available()
    if not cores:raise RuntimeError("No available physical core with enough memory")
    rows=CFG["blocks"]; lock=threading.Lock(); work=iter(enumerate(rows))
    state=dict(start=now(),end=None,total=len(rows),total_cells=sum(len(b["methods"]) for b in rows),
               cores=cores,active={},complete=0,cells=0,failed=[],python=sys.version)
    def save():
        p=HERE/"status.tmp";p.write_text(json.dumps(state));p.replace(HERE/"status.json")
    save()
    def lane(core):
        env=dict(os.environ,CUDA_VISIBLE_DEVICES="",JAX_PLATFORMS="cpu",OMP_NUM_THREADS="1",
                 OPENBLAS_NUM_THREADS="1",MKL_NUM_THREADS="1",NUMEXPR_NUM_THREADS="1",PYTHONDONTWRITEBYTECODE="1",
                 RECENT5_ASSETS=str(HERE.parent/"assets"))
        env.pop("STATIC_PROFIT_SCOPE_FILE",None)
        while True:
            with lock:
                if state["failed"]:return
                item=next(work,None)
                if item is None:return
                i,b=item
            for arm in b["methods"]:
                with lock:
                    state["active"][core]=dict(block=i,case=b["case"],seed=b["seed"],method=arm)
                    save()
                python=ENVBASE+("MASKCO_env" if arm in NO_TORCH else "cc_compare")+"/bin/python"
                with (OUT/f"{i}_{arm}.log").open("w") as log:
                    try:
                        rc=subprocess.run(["taskset","-c",str(core),python,"-B",str(HERE/"recent_worker.py"),str(i),arm],env=env,stdout=log,stderr=subprocess.STDOUT,timeout=230).returncode
                    except (OSError,subprocess.TimeoutExpired):
                        log.write(traceback.format_exc());rc=1
                err=None
                if rc or not (OUT/f"{i}_{arm}.json").exists():err=f"exit {rc}"
                with lock:
                    if err:state["failed"].append(dict(i=i,method=arm,error=err));state["active"].pop(core,None);save();return
                    state["cells"]+=1;save()
            with lock:
                state["active"].pop(core,None);state["complete"]+=1;save()
    with ThreadPoolExecutor(max_workers=len(cores)) as pool:
        list(pool.map(lane,cores))
    state["end"]=now();save()


if __name__=="__main__":main()
