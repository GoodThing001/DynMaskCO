"""Run one functional block, then the locked four-block clinical logistics development matrix."""

import argparse
from concurrent.futures import ThreadPoolExecutor
import json
import os
from pathlib import Path
import subprocess
import sys
from time import perf_counter

from pilot import ARMS, CASES


def write(path, value):
    path.write_text(json.dumps(value,indent=2,allow_nan=False)+'\n',encoding='utf-8')


def run(command, logfile):
    with logfile.open('x',encoding='utf-8') as stream:
        return subprocess.run(command,stdout=stream,stderr=subprocess.STDOUT).returncode


def worker(out, plan, bundle, native, cpu, cases, smoke=False):
    for case in cases:
        entry = out/case
        command = [sys.executable,'-B',str(bundle/'pilot.py'),'--case',case,'--cpu',str(cpu),
                   '--native-split',str(native),'--output',str(entry)]
        if smoke:
            command.append('--smoke')
        code = run(command,out/f'{case}.log')
        (out/f'{case}.exit').write_text(str(code)+'\n',encoding='utf-8')
        if code:
            raise RuntimeError(f'Pilot block exited {code} at {case}')
        observed = json.loads((entry/'complete.json').read_text())
        if observed != dict(status='COMPLETE',endpoints=len(ARMS)):
            raise ValueError('Pilot block did not return its four endpoints')


def resources(cpus):
    import psutil
    usage = psutil.cpu_percent(1.5,percpu=True)
    stats = []
    for cpu in cpus:
        path = Path(f'/sys/devices/system/cpu/cpu{cpu}/topology/thread_siblings_list')
        siblings = [int(n) for n in path.read_text().strip().split(',')]
        stats.append(dict(cpu=cpu, siblings=siblings, load=max(usage[c] for c in siblings)))
    return dict(cpus=stats,available_ram_GiB=psutil.virtual_memory().available/2**30)


def main(root):
    plan = json.loads((root/'plan.json').read_text())
    cpus = plan['cpus']
    bundle = root/'bundle'
    native = root/'sized_split.so'
    start = perf_counter()
    try:
        write(root/'state.json',dict(status='BUILD',pid=os.getpid()))
        result = run(['g++','-O3','-std=c++17','-fPIC','-shared',str(bundle/'sized_split.cpp'),
                      '-o',str(native)],root/'build.log')
        if result:
            raise RuntimeError(f'Linux exact kernel build failed {result}')
        write(root/'state.json',dict(status='SMOKE',pid=os.getpid()))
        smoke = root/'smoke'
        smoke.mkdir()
        worker(smoke,plan,bundle,native,cpus[0],CASES[:1],True)
        available = resources(cpus)
        write(root/'resource_before_matrix.json',available)
        if available['available_ram_GiB'] < 4 or any(r['load'] > 40 for r in available['cpus']):
            write(root/'state.json',dict(status='WAITING_RESOURCE',resources=available))
            return 2
        write(root/'state.json',dict(status='RUNNING',pid=os.getpid()))
        main_output = root/'matrix'
        main_output.mkdir()
        with ThreadPoolExecutor(max_workers=2) as executor:
            jobs = [executor.submit(worker,main_output,plan,bundle,native,cpu,CASES[i::2])
                    for i,cpu in enumerate(cpus)]
            for job in jobs:
                job.result()
        write(root/'state.json',dict(status='COMPLETE',endpoints=len(CASES)*len(ARMS),wall_s=perf_counter()-start))
    except Exception as failure:
        write(root/'state.json',dict(status='FAILED',error=str(failure),wall_s=perf_counter()-start))
        raise
    return 0


if __name__ == '__main__':
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument('--root',type=Path,required=True)
    raise SystemExit(main(parser.parse_args().root))
