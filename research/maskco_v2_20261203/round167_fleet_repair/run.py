"""Test over-limit recovery from source orders and run the matched four-vehicle comparison."""
import argparse
from concurrent.futures import ThreadPoolExecutor
from functools import partial
from pathlib import Path
from random import Random
import subprocess
import sys

HERE = Path(__file__).resolve().parent
ATHENS = HERE.parent / "round166_athens"
sys.path.insert(0,str(ATHENS))
from benchmark import load, read_day, row_for, run_arm, solve, trial, road

SEEDS = (74201,74321)
FIRST_SEEDS = (74201,74311)


def run_one(day,seed,version,cpu,order,folder,recipe):
    folder.mkdir(exist_ok=True,parents=True)
    path = folder / f"d{day}_{seed}_{version}.json.gz"
    if path.exists():
        return path
    orders, matrices = read_day(day)
    row = row_for(day,4,orders)
    lib = load(row["N"])
    trial.sized_evaluator(row["N"])
    options = {"recover_overflow":None} if version=="before" else {}
    if version=="after" and recipe=="eliminate":
        options={"recover_overflow":partial(road.recover_vehicle_limit,rebuild=False)}
    raw = run_arm(row,matrices["mostlikely"],matrices["distance_matrix"],lib,"V2",seed,60.,**options)
    raw.update(day=day,traffic="mostlikely",version=version,cpu=cpu,order=order,recipe=recipe)
    trial.write_result(path,raw)
    print(path.name,raw["history"][-1]["U"] if raw["history"] else "NO_FEASIBLE",flush=True)
    return path


def verify_single(path):
    import gzip
    import json
    audit_module=solve.load_module("athens_order_audit",ATHENS/"report.py")
    audit=audit_module.AuditDay(9)
    with gzip.open(path,"rt",encoding="utf-8") as handle:
        raw=json.load(handle)
    events=raw["history"]
    if not events:
        raise RuntimeError("No four-vehicle fleet attained during the day 9 verification")
    for event in events:
        check=audit.fleet("mostlikely",4,event["routes"])
        if not check["complete"] or abs(check["U"]-event["U"])>1.e-6 or not 0<=event["elapsed_s"]<=60:
            raise ValueError("Day 9 candidate failed independent source replay")
    print("Day 9 first and final",[(e["elapsed_s"],e["U"],len(e["routes"])) for e in (events[0],events[-1])],
          "repair attempts",raw["recovery_attempts"],flush=True)


def main():
    p=argparse.ArgumentParser(description=__doc__)
    p.add_argument("stage",choices=("day9","paired"))
    p.add_argument("--cpus",type=int,nargs="+",default=[0,2,4,6])
    p.add_argument("--lane",type=int)
    p.add_argument("--output",type=Path)
    p.add_argument("--recipe",choices=("rebuild","eliminate"),default="rebuild")
    p.add_argument("--seed",type=int,help="Seed for an independent day 9 check")
    a=p.parse_args()
    old=a.recipe=="eliminate"
    seeds=FIRST_SEEDS if old else SEEDS
    out=a.output or HERE/(("day9_check" if old else "day9_final") if a.stage=="day9" else ("paired01" if old else "paired_final"))
    if a.stage=="day9":
        with solve.on_cpu(a.cpus[0]):
            seed=a.seed if a.seed is not None else (74309 if old else 74319)
            path=run_one(9,seed,"after",a.cpus[0],0,out,a.recipe)
            verify_single(path)
    elif a.lane is not None:
        blocks=[(day,seed) for seed in seeds for day in range(1,10)]
        Random(74310).shuffle(blocks)
        cpu=a.cpus[a.lane]
        with solve.on_cpu(cpu):
            for day,seed in blocks[a.lane::len(a.cpus)]:
                versions=["before","after"]
                Random(seed+97*day).shuffle(versions)
                for order,version in enumerate(versions):
                    run_one(day,seed,version,cpu,order,out,a.recipe)
    else:
        def lane(index):
            subprocess.run([sys.executable,"-B","-X","utf8",__file__,"paired","--output",str(out),"--recipe",a.recipe,
                            "--cpus",*map(str,a.cpus),"--lane",str(index)],check=True)
        with ThreadPoolExecutor(len(a.cpus)) as pool:
            list(pool.map(lane,range(len(a.cpus))))


if __name__=="__main__":
    main()
