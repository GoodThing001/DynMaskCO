"""Run paired development blocks and keep complete, independently replayed endpoints."""
from concurrent.futures import ThreadPoolExecutor
from pathlib import Path
import gzip
import json
import os
import subprocess
import sys

HERE=Path(__file__).resolve().parent
def main():
    cpus=list(map(int,sys.argv[2:]))
    attempt=sys.argv[1]
    for mode,cores,expected in ((f"smoke{attempt}",cpus[:3],9),("development",cpus,144)):
        out=HERE/mode
        out.mkdir(exist_ok=False)
        def work(slot):
            cpu=cores[slot]
            cmd=["taskset","-c",str(cpu),sys.executable,"-B",str(HERE/"worker.py"),mode,str(cpu),str(slot),str(len(cores))]
            with (out/f"worker{slot}.log").open("x") as log:
                return subprocess.run(cmd,stdout=log,stderr=subprocess.STDOUT).returncode
        with ThreadPoolExecutor(len(cores)) as pool:
            exits=list(pool.map(work,range(len(cores))))
        if any(exits):
            raise RuntimeError(f"{mode}: failed workers {exits}")
        keys=[]
        for p in sorted(out.glob("*.json.gz")):
            with gzip.open(p,"rt") as f:
                r=json.load(f)
            if r["method"]=="NDS-Econ" and not r["info"]["learned_proposals"]:
                raise ValueError(f"No completed neural proposal: {p.name}")
            if r["method"]=="PyVRP-HGS" and not r["info"]["iterations"]:
                raise ValueError(f"No HGS iteration: {p.name}")
            keys.append((r["case"],r["seed"],r["method"]))
        if len(set(keys))!=expected:
            raise RuntimeError(f"{mode}: {len(set(keys))}/{expected}")
        (out/"complete.json").write_text(json.dumps(dict(endpoints=expected,cpus=cores)))
    print("Complete",flush=True)

if __name__=="__main__":
    main()
