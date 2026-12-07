"""Bound each method/geometry/seed process to one physical core on the research host."""
from concurrent.futures import ThreadPoolExecutor
import datetime as dt
import json
import os
from pathlib import Path
import queue
import subprocess
import sys
import threading
import time
import psutil

HERE=Path(__file__).resolve().parent
M=json.loads((HERE/'matrix.json').read_text())
LOCK=threading.Lock()


def utc():return dt.datetime.now(dt.timezone.utc).isoformat()


def cores():
    busy=psutil.cpu_percent(interval=1,percpu=True)
    physical={}
    for i in os.sched_getaffinity(0):
        p=Path(f'/sys/devices/system/cpu/cpu{i}/topology')
        k=((p/'physical_package_id').read_text(),(p/'core_id').read_text())
        physical.setdefault(k,[]).append(i)
    candidates=sorted((max(busy[i] for i in group),min(group)) for group in physical.values())
    return [i for usage,i in candidates if usage<40][:M['max_lanes']]


def run(output,mode,select=None):
    output.mkdir(exist_ok=False)
    (output/'logs').mkdir()
    cpus=cores()
    if not cpus or psutil.virtual_memory().available<8*2**30:
        raise RuntimeError('No free physical core or insufficient memory')
    cpus=cpus[:max(1,min(len(cpus),int(psutil.virtual_memory().available/(5*2**30))))]
    items=queue.Queue()
    if mode=='qualify':
        for m in (select or M['methods']):
            items.put(dict(geometry=204,block_seed=23100,order=[m]))
    else:
        for b in M['blocks']:items.put(b)
    status=dict(start=utc(),mode=mode,cpus=cpus,started=0,complete=0,failed=[],active={},ended=None)
    def write():
        tmp=output/'status.tmp'
        tmp.write_text(json.dumps(status))
        tmp.replace(output/'status.json')
    write()
    def lane(cpu):
        while True:
            try:b=items.get_nowait()
            except queue.Empty:return
            for m in b['order']:
                g,s=b['geometry'],b['block_seed']
                key=f'{g}_{s}_{m}'
                with LOCK:
                    if status['failed'] and mode!='qualify':return
                    status['active'][cpu]=key
                    status['started']+=1
                    write()
                env=dict(os.environ,CUDA_VISIBLE_DEVICES='',OMP_NUM_THREADS='1',MKL_NUM_THREADS='1',OPENBLAS_NUM_THREADS='1',NUMEXPR_NUM_THREADS='1',PYTHONDONTWRITEBYTECODE='1')
                cmd=['taskset','-c',str(cpu),M['methods'][m]['python'],'-B','-X','utf8',str(HERE/'worker.py'),m,str(g),str(s),str(output/key),mode]
                with (output/'logs'/(key+'.log')).open('w') as log:
                    try:
                        proc=subprocess.run(cmd,stdout=log,stderr=subprocess.STDOUT,env=env,timeout=250,check=False)
                        rc=proc.returncode
                    except Exception as exc:
                        log.write(str(exc))
                        rc=1
                with LOCK:
                    if rc or not (output/key/'result.json').exists():
                        status['failed'].append(key)
                    else:status['complete']+=1
                    status['active'].pop(cpu,None)
                    write()
    with ThreadPoolExecutor(max_workers=len(cpus)) as pool:
        list(pool.map(lane,cpus))
    status['ended']=utc()
    write()


if __name__=='__main__':
    run(HERE/sys.argv[2],sys.argv[1],sys.argv[3:])
