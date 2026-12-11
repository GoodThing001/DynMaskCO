"""Same-core operating-day comparison with the full economic OR-Tools model."""
import argparse
from pathlib import Path
from random import Random
import sys
from benchmark import AthensTask, HERE, PREVIOUS, VOLUME_M3, load, read_day, road, row_for, run_arm, solve, trial

reference=solve.load_module("athens_or_reference",PREVIOUS/"or_economic/compare.py")


def main(cpu,check,output):
    import ortools
    if ortools.__version__!="9.11.4210":
        raise ValueError(f"Use the registered OR-Tools 9.11.4210, found {ortools.__version__}")
    seconds=2.5 if check else 60.
    seed=74209 if check else 74203
    folder=output or HERE/("or_qualification" if check else "or01")
    folder.mkdir(parents=True,exist_ok=True)
    with solve.on_cpu(cpu):
        for day in ([1] if check else range(1,10)):
            orders,arrays=read_day(day)
            row=row_for(day,6,orders)
            minutes,km=arrays["mostlikely"],arrays["distance_matrix"]
            lib=load(row["N"])
            trial.sized_evaluator(row["N"])
            arms=Random(seed+day).sample(["V2","OR-Tools"],2)
            for i,arm in enumerate(arms):
                dest=folder/f"d{day}_mostlikely_k6_{seed}_{arm}.json.gz"
                if dest.exists():
                    continue
                if arm=="V2":
                    raw=run_arm(row,minutes,km,lib,arm,seed,seconds,recover_overflow=None)
                else:
                    def build(start):
                        return AthensTask(row,minutes,km,lib,start,seconds)
                    def opening(task):
                        fleet=road.nearest(task)
                        if len(fleet)>6:
                            fleet,_=road.consolidate(task,road.FleetOperators(task),fleet,task.started+min(15.,seconds))
                        return fleet
                    raw=reference.ortools_run(row,seconds,make_task=build,open_fleet=opening,
                                              volume_capacity=VOLUME_M3,seed=seed)
                raw.update(day=day,K=6,traffic="mostlikely",budget_s=seconds,order=i,cpu=cpu,ortools=ortools.__version__)
                trial.write_result(dest,raw)
                print(dest.stem,len(raw["history"]),flush=True)


if __name__=="__main__":
    p=argparse.ArgumentParser(description=__doc__)
    p.add_argument("--cpu",type=int,default=6)
    p.add_argument("--ortools-site",type=Path)
    p.add_argument("--check",action="store_true")
    p.add_argument("--output",type=Path)
    a=p.parse_args()
    if a.ortools_site:
        sys.path.append(str(a.ortools_site))
    main(a.cpu,a.check,a.output)
