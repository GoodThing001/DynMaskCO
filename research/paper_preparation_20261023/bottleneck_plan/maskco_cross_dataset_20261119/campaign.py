"""Randomized paired blocks; one process per arm on one otherwise idle physical core."""
from concurrent.futures import ThreadPoolExecutor
import datetime as dt
import json
import os
from pathlib import Path
import queue
import subprocess
import sys
import threading
import psutil

HERE=Path(__file__).resolve().parent
M=json.loads((HERE/"matrix.json").read_text())
LOCK=threading.Lock()

def now():return dt.datetime.now(dt.timezone.utc).isoformat()

def run(mode,name):
    qualification=mode=="qualify"
    if not qualification:
        q=json.loads((HERE/"accepted.json").read_text())
        if set(q)!=set(M["ranked"]+M["ablations"]):raise ValueError("Incomplete train-only acceptance")
    out=HERE/name;out.mkdir();(out/"cells").mkdir();(out/"logs").mkdir()
    usage=psutil.cpu_percent(interval=1,percpu=True)
    groups={}
    for i in os.sched_getaffinity(0):
        p=Path(f"/sys/devices/system/cpu/cpu{i}/topology")
        key=tuple((p/k).read_text() for k in ("physical_package_id","core_id"))
        groups.setdefault(key,[]).append(i)
    cpus=[min(v) for v in sorted(groups.values(),key=lambda v:max(usage[i] for i in v)) if max(usage[i] for i in v)<40]
    cpus=cpus[:min(M["max_lanes"],psutil.virtual_memory().available//(6*2**30))]
    if not cpus:raise RuntimeError("No eligible physical cores")
    todo=queue.Queue()
    if qualification:
        for a in M["ranked"]+M["ablations"]:todo.put(dict(case="c205",seed=1000,arms=[a]))
    else:
        for b in M["blocks"]:todo.put(b)
    state=dict(start=now(),cpus=cpus,mode=mode,completed=0,failed=[],active={},end=None)
    def save():
        tmp=out/"status.tmp";tmp.write_text(json.dumps(state));tmp.replace(out/"status.json")
    save()
    def lane(cpu):
        while True:
            try:b=todo.get_nowait()
            except queue.Empty:return
            for arm in b["arms"]:
                key=f"{b['case']}_{b['seed']}_{arm}"
                with LOCK:
                    if state["failed"] and not qualification:return
                    state["active"][cpu]=key;save()
                path=out/"cells"/(key+".json")
                env=dict(os.environ,CUDA_VISIBLE_DEVICES="",JAX_PLATFORMS="cpu",OMP_NUM_THREADS="1",MKL_NUM_THREADS="1",OPENBLAS_NUM_THREADS="1",NUMEXPR_NUM_THREADS="1",PYTHONDONTWRITEBYTECODE="1")
                env.pop("STATIC_PROFIT_SCOPE_FILE",None)
                cmd=["taskset","-c",str(cpu),M["bindings"][arm]["python"],"-B",str(HERE/"compare.py"),arm,b["case"],str(b["seed"]),str(path),mode]
                with (out/"logs"/(key+".log")).open("w") as log:
                    try:rc=subprocess.run(cmd,env=env,stdout=log,stderr=subprocess.STDOUT,timeout=300).returncode
                    except (OSError,subprocess.TimeoutExpired) as exc:log.write(str(exc));rc=1
                with LOCK:
                    if rc or not path.exists():state["failed"].append(key)
                    else:state["completed"]+=1
                    state["active"].pop(cpu,None);save()
    with ThreadPoolExecutor(max_workers=len(cpus)) as pool:list(pool.map(lane,cpus))
    state["end"]=now();save()

if __name__=="__main__":run(*sys.argv[1:])
