"""Evaluate the registered original-order prefixes against exact route partitions."""
import ctypes
from pathlib import Path
from time import perf_counter
from unittest.mock import patch

import numpy as np
from scipy.optimize import linear_sum_assignment

from campaign import bind
from methods import environment, road_entry, strict_metrics


def task_for(row,n,seconds,env):
    directed=road_entry()
    start=perf_counter()
    small=dict(row,N=n,K=min(n,row["K"]),nodes=row["nodes"][:n+1])
    original=None
    if row["case"].startswith("road_"):
        source=directed.Case(row,seconds)
        km=source.km[:n+1,:n+1]
        minutes=source.minutes[:n+1,:n+1]
        small["volume"]=row["volume"][:n+1]
    else:
        original=env.task_type(small)
        km=np.asarray(original.ins["distance"])
        minutes=km/original.c["routing"]["speed_km_per_min"]
        small["volume"]=[0.]*(n+1)
    lib=directed.kernel(directed.HERE/"athens.so",True,True)
    lib.athens_size.argtypes=[ctypes.c_int]
    lib.athens_size.restype=None
    lib.athens_size(n)
    env.trial.sized_evaluator(n)
    task=directed.AthensTask(small,np.ascontiguousarray(minutes),np.ascontiguousarray(km),lib,start,seconds)
    return task,original


def certificate(task,seconds,trial):
    exact=ctypes.CDLL(str(Path(__file__).with_name("route_partition.so"))).certify
    exact.argtypes=[ctypes.c_int,ctypes.c_int,*([trial.F64]*4),ctypes.c_double,trial.I32,
                    ctypes.POINTER(ctypes.c_double),ctypes.POINTER(ctypes.c_longlong)]
    exact.restype=ctypes.c_int
    n,k=task.row["N"],task.row["K"]
    nodes=np.column_stack((task.nodes[:,3],task.volumes,task.nodes[:,4:7]))
    p=task.params
    parameters=np.array([p[6],p[4],p[5],p[3],p[1],p[2],task.volume_limit])
    output=np.full(2*n+1,-1,np.int32)
    loss,visits=ctypes.c_double(),ctypes.c_longlong()
    start=perf_counter()
    code=exact(n,k,nodes,task.geometry,task.minutes,parameters,seconds,output,ctypes.byref(loss),ctypes.byref(visits))
    receipt=dict(wall_s=perf_counter()-start,prefixes_visited=visits.value)
    if code==-1:
        return dict(receipt,status="PROVED_INFEASIBLE")
    if code==0:
        # A minimum-cost path cover on K depot copies relaxes connectivity,
        # capacity, time windows and quality. Shortest path ages bound spoilage.
        ids=np.r_[np.arange(1,n+1),np.zeros(k,dtype=int)]
        arc=(p[4]*task.geometry+p[5]*task.minutes)[np.ix_(ids,ids)]
        arc[np.arange(n),np.arange(n)]=np.inf
        i,j=linear_sum_assignment(arc)
        shortest=task.minutes.copy()
        for idx in range(n+1):
            shortest=np.minimum(shortest,shortest[:,idx,None]+shortest[None,idx,:])
        service=task.nodes[1:,6]
        bound=arc[i,j].sum()+p[5]*service.sum()+p[3]*p[1]*np.dot(task.nodes[1:,3],shortest[0,1:]+service)
        return dict(receipt,status="TIME_LIMIT_BOUNDED",upper_U=task.nominal-float(bound)+1e-6)
    stop=np.flatnonzero(output==-1)[0]-1
    routes=trial.unpacked(np.r_[output[:stop],np.int32(-1)])
    score=task.evaluate(routes,audit=True)
    value=score["net_benefit_U"]
    if len(routes)>k or abs(value-(task.nominal-loss.value))>1e-6:
        raise ValueError("The exact partition failed independent strict validation")
    return dict(receipt,status="PROVED_OPTIMAL",upper_U=value,lower_U=value,routes=routes,
                terminal=strict_metrics(task.row,score))


def solve(task,arm,seed,seconds,env):
    trial=env.trial
    road=road_entry().road
    start=task.started
    candidates=[road.nearest(task)]
    if arm=="MASKCO_V2":
        economic,_=trial.economic(task,task.distance)
        candidates.append(economic)
    scores=[task.evaluate(f,audit=True)["net_benefit_U"] for f in candidates]
    k=task.row["K"]
    # Favor the best legal opening, or the best-ranked fleet at the least overflow.
    first=max(zip(candidates,scores),key=lambda x:(len(x[0])<=k,-max(0,len(x[0])-k),x[1]))[0]
    ops=road.FleetOperators(task)
    if len(first)>k:
        first,_=road.consolidate(task,ops,first,start+min(15,seconds))
    if arm=="MASKCO_V2" and len(first)>k:
        first,_=road.recover_vehicle_limit(task,ops,first,start+seconds,seed)
    if perf_counter()<start+seconds and arm=="MASKCO_V2" and len(first)<=k:
        value=task.evaluate(first,audit=True)["net_benefit_U"]
        task.search_active=True
        history=[dict(routes=first,U=value,elapsed_s=perf_counter()-start)]
        improve=env.specialize(trial.improve,[("width = 16","width = min(16, n-1)")],trial.improve.__globals__.copy())
        improve(task,task.distance,ops,history,seed,start,seconds)
    elif perf_counter()<start+seconds and arm=="ALNS_cached":
        repair=env.strong.ExactRepair(ops if len(first)<=k else road.baseline.Operators(task))
        task.initial_fleet=first
        api=env.arms.core.staged.jit_alns.profit_search
        with patch.object(api,"repair",repair):
            try:
                env.arms.run(task,first,seed,seconds,"alns60",None,started=start)
            except env.budget.DeadlineReached:
                pass
    end=task.accepted[-1] if task.accepted else None
    if end is None:
        return dict(status="NO_FEASIBLE_INCUMBENT",wall_s=perf_counter()-start)
    score=task.evaluate(end["routes"],audit=True)
    if len(end["routes"])>k or abs(score["net_benefit_U"]-end["U"])>1e-6:
        raise ValueError("The heuristic fleet failed independent strict validation")
    return dict(status="FEASIBLE",routes=end["routes"],terminal=strict_metrics(task.row,score),
                first_s=task.accepted[0]["elapsed_s"],last_s=end["elapsed_s"],wall_s=perf_counter()-start)


def run(row,cells,cpu,env):
    proof=None
    for cell in cells:
        n=int(cell["case_id"].split("_first")[-1])
        seconds=int(cell["budget_s"])
        arm=cell["arm"]
        task,geometric=task_for(row,n,seconds,env)
        if arm=="PROOF":
            proof=out=certificate(task,seconds,env.trial)
        elif proof and proof["status"]=="PROVED_INFEASIBLE":
            out=dict(status="PROVED_INFEASIBLE",wall_s=0.)
        else:
            out=solve(task,arm,int(cell["seed"]),seconds,env)
        if geometric is not None and out.get("routes"):
            checked=geometric.evaluate(out["routes"],audit=True)["net_benefit_U"]
            if abs(checked-out["terminal"]["net_benefit_U"])>1e-6:
                raise ValueError("The geometric prefix evaluator disagrees with directed-format replay")
        yield dict(out,cell_id=cell["cell_id"],case=cell["case_id"],case_id=cell["case_id"],N=n,
                   mother=row["mother"],group=row["group"],seed=int(cell["seed"]) if cell["seed"] else None,
                   arm=arm,scenario="BASE",experiment="P1-1",cpu=cpu,budget_s=seconds,K=task.row["K"],
                   nominal_U=task.nominal)


def qualify(rows,cpu):
    bind(cpu)
    env=environment()
    output=[]
    for row in rows:
        if row["case"] not in ("c105","road_athens_day_4"):
            continue
        cells=[dict(case_id=row["case"]+"_first10",budget_s=5,arm=arm,seed=75141,cell_id=arm)
               for arm in ("PROOF","MASKCO_V2","ALNS_cached")]
        output.extend(dict(case=x["case"],arm=x["arm"],status=x["status"]) for x in run(row,cells,cpu,env))
    return output
