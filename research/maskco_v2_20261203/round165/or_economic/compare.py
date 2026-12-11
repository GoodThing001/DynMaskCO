"""A fixed-budget OR-Tools comparator charging delivery age, drive kilometres and refrigeration."""
import argparse
import json
import math
from pathlib import Path
from random import Random
import sys
from time import perf_counter
import numpy as np

HERE=Path(__file__).resolve().parent
sys.path.insert(0,str(HERE.parent))
import solve as v2
from construct import nearest
from native_size import ProjectionTask

TICKS=100
MONEY=10_000_000
SEED=74151


def ortools_run(row,cap,*,make_task=None,open_fleet=nearest,volume_capacity=None,seed=SEED,
                cold_on_warm_rejection=False):
    from ortools.constraint_solver import pywrapcp as cp, routing_enums_pb2 as enums
    n=row["N"]
    start=perf_counter()
    task=ProjectionTask(row) if make_task is None else make_task(start)
    initial=open_fleet(task)
    initial_u=task.evaluate(initial,audit=True)["net_benefit_U"]
    limit=int(row["condition"]["fleet_limit"])
    first_s=perf_counter()-start
    history=[dict(routes=initial,U=initial_u,elapsed_s=first_s)] if len(initial)<=limit and first_s<=cap else []
    z=np.asarray(row["nodes"],dtype=float)
    km=task.geometry if hasattr(task,"geometry") else np.asarray(task.ins["distance"])
    travel=task.minutes if hasattr(task,"minutes") else km/task.c["routing"]["speed_km_per_min"]
    transit_minutes=travel+z[:,6,None]
    dur=np.ceil(transit_minutes*TICKS-1.e-10).astype(np.int64)
    fare=np.rint(km*task.c["money"]["distance_U_per_km"]*MONEY).astype(np.int64)
    quantity=np.ceil(z[:,3]*1_000_000-1.e-8).astype(np.int64)
    ages=np.rint(z[:,3]*task.model.price*task.model.rate*MONEY/TICKS).astype(np.int64)
    fridge=round(task.model.cold*MONEY/TICKS)
    mgr=cp.RoutingIndexManager(n+1,limit,0)
    routing=cp.RoutingModel(mgr)
    cost=routing.RegisterTransitMatrix(fare.tolist())
    transit=routing.RegisterTransitMatrix(dur.tolist())
    mass=routing.RegisterUnaryTransitVector(quantity.tolist())
    routing.SetArcCostEvaluatorOfAllVehicles(cost)
    routing.AddDimension(mass,0,math.floor(task.c["routing"]["capacity_kg"]*1_000_000),True,"Load")
    if volume_capacity is not None:
        volume=np.ceil(task.volumes*1_000_000-1.e-8).astype(np.int64)
        callback=routing.RegisterUnaryTransitVector(volume.tolist())
        routing.AddDimension(callback,0,round(volume_capacity*1_000_000),True,"Volume")
        routing.solver().ReSeed(seed)
    horizon=math.floor(z[0,5]*TICKS+1.e-8)
    routing.AddDimension(transit,horizon,horizon,False,"Clock")
    routing.AddDimension(transit,horizon,horizon,True,"Age")
    clock=routing.GetDimensionOrDie("Clock")
    age=routing.GetDimensionOrDie("Age")
    age.SetSpanCostCoefficientForAllVehicles(fridge)
    for idx in range(routing.Size()):
        routing.solver().Add(clock.SlackVar(idx)==age.SlackVar(idx))
    for node in range(1,n+1):
        idx=mgr.NodeToIndex(node)
        clock.CumulVar(idx).SetRange(math.ceil(z[node,4]*TICKS-1.e-8),math.floor(z[node,5]*TICKS+1.e-8))
        age.CumulVar(idx).SetMax(math.floor(((1-task.model.minimum)/task.model.rate-z[node,6])*TICKS+1.e-8))
        age.SetCumulVarSoftUpperBound(idx,0,int(ages[node]))
        routing.AddVariableMinimizedByFinalizer(age.CumulVar(idx))
    for vehicle in range(limit):
        clock.CumulVar(routing.Start(vehicle)).SetMin(math.ceil(z[0,4]*TICKS-1.e-8))
        routing.AddVariableMinimizedByFinalizer(age.CumulVar(routing.End(vehicle)))
    params=cp.DefaultRoutingSearchParameters()
    params.first_solution_strategy=enums.FirstSolutionStrategy.PARALLEL_CHEAPEST_INSERTION
    params.local_search_metaheuristic=enums.LocalSearchMetaheuristic.GUIDED_LOCAL_SEARCH
    params.time_limit.FromMilliseconds(max(1,int((cap-perf_counter()+start-.15)*1000)))
    best_integer=float("inf")
    verified=0
    accepted=0
    def receive():
        nonlocal best_integer,verified,accepted
        if perf_counter()-start>cap:
            routing.solver().FinishCurrentSearch()
            return
        objective=routing.CostVar().Value()
        accepted+=1
        if objective>=best_integer:
            return
        best_integer=objective
        routes=[]
        calculated=0
        complete_values=True
        for v in range(limit):
            idx=routing.Start(v)
            path=[]
            while not routing.IsEnd(idx):
                nxt=routing.NextVar(idx).Value()
                node,other=mgr.IndexToNode(idx),mgr.IndexToNode(nxt)
                calculated+=int(fare[node,other])
                if node:
                    path.append(node)
                    value=age.CumulVar(idx)
                    if value.Bound():
                        calculated+=int(ages[node])*value.Value()
                    else:
                        complete_values=False
                idx=nxt
            if path:
                routes.append(tuple(path))
                value=age.CumulVar(idx)
                if value.Bound():
                    calculated+=fridge*value.Value()
                else:
                    complete_values=False
        if complete_values:
            if calculated!=objective:
                raise ValueError(f"Inner cost {objective} differs from fare plus cold and weighted age {calculated}")
            verified+=1
        u=task.evaluate(tuple(routes),audit=True)["net_benefit_U"]
        elapsed=perf_counter()-start
        if elapsed<=cap and (not history or u>history[-1]["U"]+1.e-7):
            history.append(dict(routes=routes,U=u,elapsed_s=elapsed,integer_loss=objective))
    routing.AddAtSolutionCallback(receive)
    routing.CloseModelWithParameters(params)
    # Give the local-search engine a fully timed vehicle schedule as its starting assignment.
    # Customers use the latest feasible departure and earliest subsequent service in integer time.
    assignment=routing.solver().Assignment()
    valid=len(initial)<=limit and routing.RoutesToAssignment([list(route) for route in initial],True,True,assignment)
    for v in range(limit):
        route=list(initial[v]) if v<len(initial) else []
        latest=horizon
        after=0
        for node in reversed(route):
            latest=min(math.floor(z[node,5]*TICKS+1.e-8),latest-int(dur[node,after]))
            after=node
        depart=latest-int(dur[0,after])
        at=depart
        indexes=[routing.Start(v),*[mgr.NodeToIndex(x) for x in route],routing.End(v)]
        stops=[0,*route,0]
        for k,(idx,node) in enumerate(zip(indexes,stops)):
            for var,value in ((clock.CumulVar(idx),at),(age.CumulVar(idx),at-depart)):
                if value<var.Min() or value>var.Max():
                    valid=False
                assignment.Add(var)
                assignment.SetValue(var,value)
            if k==len(stops)-1:
                break
            nxt=stops[k+1]
            arrival=at+int(dur[node,nxt])
            at=max(arrival,math.ceil(z[nxt,4]*TICKS-1.e-8))
            for dimension in (clock,age):
                var=dimension.SlackVar(idx)
                assignment.Add(var)
                assignment.SetValue(var,at-arrival)
    setup=perf_counter()-start
    params.time_limit.FromMilliseconds(max(1,int((cap-setup-.12)*1000)))
    if setup<cap and valid:
        warm_result=routing.SolveFromAssignmentWithParameters(assignment,params)
        remaining=cap-(perf_counter()-start)-.12
        cold_restart=cold_on_warm_rejection and warm_result is None and remaining>.01
        if cold_restart:
            params.time_limit.FromMilliseconds(max(1,int(remaining*1000)))
            routing.SolveWithParameters(params)
    elif setup<cap:
        routing.SolveWithParameters(params)
        cold_restart=False
    else:
        cold_restart=False
    return dict(case=row["case"],N=n,arm="OR-Tools",seed=seed,history=history,terminal_U=history[-1]["U"] if history else None,
                wall_s=perf_counter()-start,setup_s=setup,accepted=accepted,objectives_reconstructed=verified,
                initial_assignment=bool(valid),cold_restart=cold_restart,best_integer=best_integer if accepted else None)


def evaluate(mode,cpu,folder,n=100):
    cases=[]
    if mode=="pilot":
        rows=json.loads((HERE.parents[1]/"external_scale01/panel.json").read_text())
        cases=[next(x for x in rows if x["N"]==n)]
    else:
        for panel in (("fresh","field") if n==100 else ("fresh",)):
            cases.extend(x for x in json.loads((HERE.parent/panel/"panel.json").read_text()) if x["N"]==n)
    folder.mkdir(exist_ok=False)
    from ortools import __version__ as version
    v2.trial.sized_evaluator(n)
    v2.trial.nearest_constructor(n)
    library=v2.kernel(v2.prepare(n,None),True)
    primary=json.loads((HERE.parent/"fresh/methods.json").read_text())[str(n)]["primary"]
    with v2.on_cpu(cpu):
        for i,row in enumerate(cases):
            for arm in (["OR-Tools"] if mode=="pilot" else Random(SEED+i).sample(["V2","OR-Tools"],2)):
                if arm=="OR-Tools":
                    raw=ortools_run(row,(12 if n==100 else 30) if mode=="pilot" else 60)
                else:
                    raw=v2.run(row,primary,SEED,False,library)
                raw.update(arm=arm,core=[cpu],ortools_version=version,mother=row["mother"],source=row["source"])
                v2.trial.write_result(folder/f"{row['case']}_{arm}.json.gz",raw)
                print(row["case"],arm,round(raw["terminal_U"],2),len(raw["history"]),raw.get("objectives_reconstructed"),flush=True)


if __name__=="__main__":
    parser=argparse.ArgumentParser()
    parser.add_argument("mode",choices=("pilot","main"))
    parser.add_argument("folder",type=Path)
    parser.add_argument("--cpu",type=int,required=True)
    parser.add_argument("--size",type=int,choices=(100,500,1000),default=100)
    parser.add_argument("--ortools-site",type=Path)
    opts=parser.parse_args()
    if opts.ortools_site:
        sys.path.append(str(opts.ortools_site))
    evaluate(opts.mode,opts.cpu,opts.folder,opts.size)
