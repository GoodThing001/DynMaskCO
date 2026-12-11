"""Replay every returned endpoint against the original cold-chain constraints."""
import json
import math
from pathlib import Path
import sys

HERE=Path(__file__).resolve().parent
ROOT=HERE.parents[3]
OLD=HERE.parent/"maskco_cross_dataset_20261119"
def read(p):return json.loads(p.read_text(encoding="utf8"))

def model_for(core,data,case,heldout):
    conf=core.load_config()
    if case in data["derived_instances"]:
        entry=data["derived_instances"][case]
        path=(HERE if heldout else OLD)/entry["file"]
        rows=read(path)["nodes"]
        ins=dict(name=case,nodes=rows,path=str(path),geometry_sha256=entry["geometry_sha256"],sha256=entry["sha256"],
                 distance=[[math.dist(a[1:3],b[1:3]) for b in rows] for a in rows])
    else:
        roles=core.fold_definition(0)
        if case not in roles["test" if heldout else "validation"]:raise ValueError("Source role mismatch")
        ins=core.load_original(case,conf)
    return core.PublicationModel(ins,conf,"main_Product1",.8)

def admit_locked():
    lock=read(HERE/"locked_method.json")
    plan=read(HERE/"confirm01.json")
    if lock["development_decision"]!="COMPLETE_PASS" or plan["purpose"]!="locked independent comparison":
        raise ValueError("Method lock missing")
    data=read(HERE/"heldout_sources.json")
    sys.path.insert(0,str(ROOT/"C-VRP_Cold-chainVehicleRoutingProblem/scripts/static_profit"))
    import profit_core as core
    from preflight_publication_model_v1 import independent_audit,nearest_neighbour_witness
    cases=[]
    for case in data["cases"]:
        model=model_for(core,data,case,True)
        proposed=nearest_neighbour_witness(model,True)
        scores=model.solution([r.route for r in proposed])
        independent_audit(model,scores,True)
        cases.append(case)
    with (HERE/"heldout_admission.json").open("x",encoding="utf8") as f:
        json.dump(dict(status="PASS",cases=cases,witness="audited common initializer",candidate=lock["candidate"]),f,indent=2)
    print("Admitted",len(cases),"locked source cases")

def audit(phase):
    plan=read(HERE/(phase+".json"))
    directory=HERE/"results"/phase
    status=read(directory/"status.json")
    if not status["end"] or status["failed"] or status["complete"]!=len(plan["blocks"]):raise ValueError("Incomplete matrix")
    heldout=plan["purpose"]=="locked independent comparison"
    if heldout:
        lock=read(HERE/"locked_method.json")
        if lock["development_decision"]!="COMPLETE_PASS":raise ValueError("Independent test requires a method lock")
    elif plan["purpose"] not in ("full development","development screening","development-only adaptive mask comparison","train-calibrated residual development screen","masked route-bank development screen","masked ranking choice development screen","amortized regret2 development screen","equal-time insertion operator development screen","global per-customer masked cache development screen","paired distance anchor development screen","masked pair contraction development screen"):
        raise ValueError("Unrecognized scientific panel")
    sys.path.insert(0,str(ROOT/"C-VRP_Cold-chainVehicleRoutingProblem/scripts/static_profit"))
    import profit_core as core
    from preflight_publication_model_v1 import independent_audit,nearest_neighbour_witness
    data=read(HERE/"heldout_sources.json" if heldout else OLD/"matrix.json")
    cases={}
    for index,b in enumerate(plan["blocks"]):
        cases.setdefault(b["case"],[]).append((index,b))
    checked=routes_checked=0
    maximum=0.
    for case,blocks in cases.items():
        model=model_for(core,data,case,heldout)
        initializer=[list(r.route) for r in nearest_neighbour_witness(model,True)]
        for index,b in blocks:
            batch=read(directory/"out"/f"{index}.json")
            if set(batch["arms"])!=set(b["arms"]):raise ValueError("Missing method")
            cpus={tuple(r["cpu"]) for r in batch["arms"].values()}
            if len(cpus)!=1 or len(next(iter(cpus)))!=1:raise ValueError("Paired methods must use the same single core")
            for m,r in batch["arms"].items():
                if (case,b["seed"],m)!=(r["case"],r["seed"],r["method"]) or r["initial_routes"]!=initializer or r["selected_s"]>plan["seconds"]:
                    raise ValueError(f"Identity or online initialization mismatch: {case}/{m}")
                scores=model.solution(r["routes"])
                value=independent_audit(model,scores,True)
                error=abs(value-r["U"])
                if error>1e-6:raise ValueError(f"Independent profit mismatch: {case}/{m}")
                maximum=max(maximum,error);checked+=1;routes_checked+=len(scores)
    report=dict(status="PASS",endpoints=checked,routes=routes_checked,maximum_absolute_U_error=maximum)
    (directory/"independent_audit.json").write_text(json.dumps(report,indent=2),encoding="utf8")
    print(report)
if __name__=="__main__":
    if sys.argv[1]=="admit_locked":admit_locked()
    else:audit(sys.argv[1])
