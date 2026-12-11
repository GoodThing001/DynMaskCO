"""Repeat already defined configurations using two new paired development seeds."""
from concurrent.futures import ThreadPoolExecutor
import ctypes
from importlib.util import module_from_spec,spec_from_file_location
from pathlib import Path
import os
from random import Random
import subprocess
import sys

HERE=Path(__file__).resolve().parent
ROOT=HERE.parent
spec=spec_from_file_location("late_trial",ROOT/"round161_1000/trial.py")
late=module_from_spec(spec)
spec.loader.exec_module(late)

ARMS=("alns","cached","learned","distance","augment")
SEEDS=(73601,73602)

def lane(index,cpu):
    os.sched_setaffinity(0,{cpu})
    row=late.panel()[index%8]
    task=late.Task(row)
    fixed=late.runtime(late.NATIVE)
    fixed.scope=fixed.access.Scope("round162-development",frozenset({(task.fold,task.role,task.ins["name"])}),
                                  frozenset({"initialize","infer","search"}))
    late.v2_arms.load_pinned_alns()
    cache=ctypes.CDLL(str(ROOT/"round160_1000/cached.so"))
    lib=ctypes.CDLL(str(ROOT/"round159_1000/granular.so"))
    p=fixed.pool
    lib.granular_step.argtypes=[p.F64,p.F64,p.F64,p.I32,ctypes.c_int,p.I32,p.I32,ctypes.c_double,p.I32,p.I64]
    lib.granular_step.restype=None
    seed=SEEDS[index//8]
    arms=list(ARMS)
    Random(73604+index).shuffle(arms)
    late.HERE=HERE
    for arm in arms:
        file=late.cached.result_file(HERE/"paired",row["case"],seed,arm)
        if file.exists():
            continue
        if arm=="learned":
            late.cached.solve(row,task,fixed,cache,seed,cpu,arm,output=HERE/"paired")
        else:
            late.solve(row,task,fixed,cache,lib,arm,seed,cpu)

def main():
    if sys.argv[1]=="lane":
        lane(int(sys.argv[2]),int(sys.argv[3]))
        return
    cpus=list(map(int,sys.argv[2:]))
    folder=HERE/"paired"
    folder.mkdir(exist_ok=True)
    def worker(slot):
        for i in range(slot,16,len(cpus)):
            cpu=cpus[slot]
            with (folder/f"lane{i}_{os.environ['ROUND162_ATTEMPT']}.log").open("x") as log:
                result=subprocess.run(["taskset","-c",str(cpu),sys.executable,"-B",str(Path(__file__).resolve()),
                                       "lane",str(i),str(cpu)],stdout=log,stderr=subprocess.STDOUT)
            if result.returncode:
                return result.returncode
        return 0
    with ThreadPoolExecutor(len(cpus)) as pool:
        exits=list(pool.map(worker,range(len(cpus))))
    if any(exits) or len(list(folder.glob("*.json.gz")))!=80:
        raise RuntimeError(f"Incomplete comparison: {exits}")

if __name__=="__main__":
    main()
