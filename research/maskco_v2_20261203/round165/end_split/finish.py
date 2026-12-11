"""Use the frozen exact order Split to repartition the best fleet within a one-second reserve."""
import ctypes
import gzip
import json
import os
from pathlib import Path
import subprocess
import sys
from time import perf_counter
import numpy as np
import pandas as pd

HERE=Path(__file__).resolve().parent
sys.path.insert(0,str(HERE.parent))
import solve
from native_size import specialize
sys.path.insert(0,str(solve.V2/"round47"))
from sized_split import evaluate


def load():
    original=solve.V2/"round47/size01"
    if os.name=="nt":
        path=original/"sized_split.dll"
    else:
        path=solve.NATIVE/"order_split.so"
        if not path.exists():
            code=(original/"sized_split.cpp").read_text().replace("__declspec(dllexport)","")
            subprocess.run(["g++","-x","c++","-O3","-std=c++17","-fPIC","-shared","-","-o",str(path)],
                           input=code,text=True,check=True)
    fn=ctypes.CDLL(str(path)).split_order_sized
    st=solve.trial
    fn.argtypes=[st.F64,st.F64,st.F64,st.I32,ctypes.c_int,ctypes.c_int,ctypes.c_int,st.I32,st.I64]
    fn.restype=ctypes.c_double
    return fn


def finish(task,event,fn,started,cap=60.):
    m=task.model
    args=(np.ascontiguousarray(task.row["nodes"],dtype=float),np.ascontiguousarray(task.ins["distance"],dtype=float),
          np.asarray([task.c["routing"]["speed_km_per_min"],m.rate,m.minimum,m.price,
                      task.c["money"]["distance_U_per_km"],m.cold,task.c["routing"]["capacity_kg"]]))
    order=tuple(i for route in event["routes"] for i in route)
    result=evaluate(fn,args,order,1)
    score=task.evaluate(result["routes"],audit=True)["net_benefit_U"]
    elapsed=perf_counter()-started
    if abs(score-result["U"])>1.e-6 or score<event["U"]-1.e-6:
        raise ValueError("The exact fixed-order partition failed strict recomputation or lost the original cuts")
    return dict(routes=result["routes"],U=score,elapsed_s=elapsed,origin="order_split",priced=result["calls"],
                eligible=elapsed<=cap)


def solver(fn):
    def append_split(task,history,start,cap):
        cand=finish(task,history[-1],fn,start,cap)
        if cand["eligible"] and cand["U"]>history[-1]["U"]+1.e-7:
            history.append(cand)
    return specialize(solve.trial.solve,[
        ("more = improve(task, distance, kernel, restart_history, seed + 1000000, started, cap)",
         "more = improve(task, distance, kernel, restart_history, seed + 1000000, started, cap-1.)"),
        ("    wall = perf_counter() - started","    append_split(task,history,started,cap)\n    wall = perf_counter() - started")],
        dict(solve.trial.solve.__globals__,append_split=append_split))


def main(mode):
    r=HERE.parent
    panels=[("field",r/"field/panel.json"),("fresh",r/"fresh/panel.json")]
    if mode=="gate":
        panels=panels[:1]
    if mode=="held_replay":
        panels=[("extended",r/"heat100/panel.json")]
    if mode!="gate" and not json.loads((HERE/"gate.json").read_text())["eligible"]:
        raise ValueError("The original four operating instances did not pass the development gate")
    fn=load()
    method=solver(fn)
    kernel=solve.kernel(solve.prepare(100,None),True)
    solve.trial.sized_evaluator(100)
    solve.trial.nearest_constructor(100)
    outcomes=[]
    field_limits={x["case"]:x["K"] for x in json.loads((r/"road/panel.json").read_text())}
    with solve.on_cpu(6):
        for panel,file in panels:
            for row in json.loads(file.read_text()):
                if row["N"]!=100:
                    continue
                seeds=(74141,74142) if mode=="held_replay" else (74151,)
                for seed in seeds:
                    case=row["case"]
                    if mode=="held_replay":
                        path=r/f"heat100/heat100_01/{case}_{seed}_reuse_fixed.json.gz"
                    else:
                        path=r/f"or_economic/main01/{case}_V2.json.gz"
                    with gzip.open(path,"rt") as f:
                        base=json.load(f)
                    task=solve.trial.ProjectionTask(row)
                    if mode=="live":
                        raw=method({k:row[k] for k in solve.trial.RAW_FIELDS},"dual_economic",seed,60,kernel,None)
                        folder=HERE/"live"
                        folder.mkdir(exist_ok=True)
                        target=folder/f"{case}_{seed}.json.gz"
                        if target.exists():
                            raise ValueError(f"Existing whole-run result {target}")
                        solve.trial.write_result(target,raw)
                        choice=raw["history"][-1]
                        paid=raw["wall_s"]
                    else:
                        parent=next(e for e in reversed(base["history"]) if e["elapsed_s"]<=59.)
                        started=perf_counter()
                        child=finish(task,parent,fn,started-59.)
                        paid=perf_counter()-started
                        choice=child if child["eligible"] else parent
                    rec=dict(panel=panel,mother=row["mother"],case=case,seed=seed,U=choice["U"],original_U=base["terminal_U"],
                             delta=choice["U"]-base["terminal_U"],vehicles=len(choice["routes"]),paid_s=paid,routes=choice["routes"])
                    if mode!="held_replay":
                        with gzip.open(r/f"or_economic/main01/{case}_OR-Tools.json.gz","rt") as f:
                            rec["vs_or_U"]=choice["U"]-json.load(f)["terminal_U"]
                    if panel=="field":
                        rec["source_K"]=field_limits[case]
                        rec["within_source_K"]=rec["vehicles"]<=field_limits[case]
                    outcomes.append(rec)
    with gzip.open(HERE/f"{mode}_fleets.json.gz","wt") as stream:
        json.dump(outcomes,stream)
    frame=pd.DataFrame(outcomes).drop(columns="routes")
    frame.to_csv(HERE/f"{mode}.csv",index=False)
    if mode=="gate":
        if len(frame)!=4:
            raise ValueError("Incomplete operating development panel")
        gate=dict(eligible=bool((frame.delta>.01).sum()>=2 and frame.delta.mean()>2.65),
                  mean_U=frame.delta.mean(),wins=int((frame.delta>.01).sum()),cases=len(frame))
        (HERE/"gate.json").write_text(json.dumps(gate,indent=2))
    print(frame.groupby("panel")[["U","delta","paid_s"]].mean().to_string(),flush=True)


if __name__=="__main__":
    main(sys.argv[1])
