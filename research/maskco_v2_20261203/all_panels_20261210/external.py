"""Five public solver adapters with one strict cold-chain acceptance evaluator."""
import argparse
from collections import Counter
from datetime import datetime, timedelta, timezone
from functools import lru_cache
import gzip
import json
from multiprocessing import get_context
import os
from pathlib import Path
import subprocess
from tempfile import TemporaryDirectory
from threading import Event, Timer
from time import perf_counter
from types import SimpleNamespace

import numpy as np

from cap_seed import build_capped_routes
from pricing import nearest, route_score


HERE = Path(__file__).resolve().parent
ARMS = ("VROOM", "jsprit", "VRP pragmatic", "PyVRP-ILS", "Timefold")
SEED = 74701
TICKS = 60


class Case:
    def __init__(self, row, budget):
        self.start = perf_counter()
        self.deadline = self.start + budget
        self.row, self.n, self.limit = row, row["N"], row["K"]
        self.nodes = np.array(row["nodes"], dtype=float)
        self.model = SimpleNamespace(**row["economy"])
        self.money = row["config"]["money"]["distance_U_per_km"]
        self.mass_limit = row["config"]["routing"]["capacity_kg"]
        self.volume = np.array(row.get("volume",[0]*(self.n+1)), dtype=float)
        self.volume_limit = row.get("volume_limit_m3")
        self.nominal = float(self.nodes[:,3].sum() * self.model.price)
        if row["case"].startswith("road_"):
            with np.load(HERE/"roads.npz") as z:
                self.minutes = z[row["case"]+"_minutes"]
                self.km = z[row["case"]+"_km"] if row["group"]=="雅典四车" else self.euclidean()
        else:
            self.km = self.euclidean()
            self.minutes = self.km / row["config"]["routing"]["speed_km_per_min"]
        self.expected=list(range(1,self.n+1))
        self._route=lru_cache(maxsize=30000)(self._score)
        self.history=[]
        self.counts=Counter()

    def euclidean(self):
        xy=self.nodes[:,1:3]
        return np.hypot(xy[:,0,None]-xy[:,0],xy[:,1,None]-xy[:,1])

    def remaining(self):
        return self.deadline-perf_counter()

    def _score(self, seq):
        if self.volume_limit is not None and sum(self.volume[i] for i in seq)>self.volume_limit+1e-7:
            return None
        return route_score(self.row,self.model,self.minutes,self.km,seq)

    def route(self, seq):
        priced=self._route(tuple(seq))
        return SimpleNamespace(feasible=priced is not None,net_benefit=0.0 if priced is None else priced[0])

    def score(self, routes, *, audit=False):
        if len(routes)>self.limit or sorted(i for r in routes for i in r)!=self.expected:
            return None
        eval_route=self._score if audit else self._route
        values=[eval_route(tuple(r)) for r in routes]
        if any(x is None for x in values):
            return None
        u,km,drive,cold,loss=(sum(s[i] for s in values) for i in range(5))
        return dict(net_benefit_U=u,equivalent_loss_cost_U=self.nominal-u, quality_loss_value_U=loss,
                    distance_km=km,refrigeration_cost_U=cold,used_vehicles=len(routes),
                    minimum_quality=min(x[5] for x in values), independently_audited=audit, drive_min=drive)

    def offer(self, routes, source, *, split=False):
        routes=tuple(tuple(map(int,r)) for r in routes if len(r))
        self.counts[f"{source}_returned"]+=1
        score=self.score(routes,audit=True)
        if score is None and split and sorted(i for r in routes for i in r)==self.expected:
            repaired=[]
            for route in routes:
                prefix=()
                for stop in route:
                    if prefix and self._route(prefix+(stop,)) is None:
                        repaired.append(prefix)
                        prefix=()
                    prefix+=(stop,)
                repaired.append(prefix)
            routes=tuple(repaired)
            score=self.score(routes,audit=True)
            if score is not None:
                source+="_strict_split"
        elapsed=perf_counter()-self.start
        if score is None or self.remaining()<0:
            return
        self.counts[f"{source}_strict"]+=1
        u=score["net_benefit_U"]
        if not self.history or u>self.history[-1]["U"]+1e-7:
            self.history.append(dict(routes=routes,U=u,elapsed_s=elapsed,origin=source))

    def initial(self):
        try:
            initial=nearest(self)
        except ValueError:
            initial=()
        if initial and len(initial)<=self.limit:
            return initial
        deadline=min(self.deadline-1,self.start+5)
        rng=np.random.default_rng(SEED)
        while perf_counter()<deadline:
            capped=build_capped_routes(self,self.limit,rng,deadline)
            if capped is not None:
                return capped
        return ()

    def native_data(self):
        durations=np.ceil(TICKS*self.minutes-1e-8).astype(np.int64)
        mass=np.ceil(1000*self.nodes[:,3]-1e-7).astype(np.int64)
        capacities=[int(np.floor(self.mass_limit*1000+1e-7))]
        demand=mass[:,None]
        if self.volume_limit is not None:
            capacities.append(int(np.floor(self.volume_limit*1e6+1e-7)))
            demand=np.c_[mass,np.ceil(1e6*self.volume-1e-7).astype(np.int64)]
        service=np.ceil(TICKS*self.nodes[:,6]-1e-8).astype(np.int64)
        windows=np.stack((np.ceil(TICKS*self.nodes[:,4]-1e-8),np.floor(TICKS*self.nodes[:,5]+1e-8)),axis=1).astype(np.int64)
        incoming=self.minutes+self.nodes[None,:,6]
        cost=self.money*self.km+self.model.cold*incoming+self.model.price*self.model.rate*self.nodes[None,:,3]*incoming
        cost=np.rint(100*cost).astype(np.int64)
        np.fill_diagonal(cost,0)
        return durations,demand,capacities,service,windows,cost


def vroom_solve(case, initial, sender):
    import vroom
    durations,demands,capacity,service,windows,arcs=case.native_data()
    vrp=vroom.Input()
    vrp.set_durations_matrix("car",durations)
    vrp.set_costs_matrix("car",arcs)
    def seed_fits(route):
        if np.any(demands[list(route)].sum(axis=0)>capacity):
            return False
        previous=0
        clock=windows[0,0]
        for stop in route:
            at=max(clock+durations[previous,stop],windows[stop,0])
            if at>windows[stop,1]:
                return False
            previous=stop
            clock=at+service[stop]
        return clock+durations[previous,0]<=windows[0,1]
    warm=initial if all(seed_fits(r) for r in initial) else ()
    vrp.add_vehicle([vroom.Vehicle(i,start=0,end=0,capacity=capacity,
                                  steps=[vroom.VehicleStep("single",int(x)) for x in warm[i]] if i<len(warm) else (),
                                  time_window=vroom.TimeWindow(*map(int,windows[0]))) for i in range(case.limit)])
    vrp.add_job([vroom.Job(i, location=i,delivery=demands[i].tolist(),default_service=int(service[i]),
                            time_windows=[vroom.TimeWindow(*map(int,windows[i]))]) for i in case.expected])
    if case.remaining()>0.1:
        result=vrp.solve(exploration_level=5,nb_threads=1,timeout=timedelta(seconds=max(0.05,case.remaining()-.20)))
        grouped=result.routes.loc[result.routes.type=="job"].groupby("vehicle_id",sort=False)["id"]
        sender.send([r.dropna().to_list() for _,r in grouped])
    sender.close()


def vroom_run(case, initial):
    context=get_context("fork")
    receiver,sender=context.Pipe(duplex=False)
    process=context.Process(target=vroom_solve,args=(case,initial,sender))
    process.start()
    sender.close()
    try:
        if receiver.poll(max(0,case.remaining()-.10)):
            try:
                routes=receiver.recv()
            except EOFError:
                process.join()
                if process.exitcode:
                    raise RuntimeError(f"VROOM worker exited {process.exitcode}")
            else:
                case.offer(routes,"VROOM",split=True)
        else:
            case.counts["VROOM_deadline_without_candidate"]+=1
    finally:
        receiver.close()
        process.join(timeout=.005)
        if process.is_alive():
            process.kill()
            process.join()


def pragmatic_run(case, initial):
    import vrp_cli
    durations,demands,capacity,service,windows,arcs=case.native_data()
    epoch=datetime(2020,1,1,tzinfo=timezone.utc)
    def when(t):
        return (epoch+timedelta(seconds=int(t))).strftime("%Y-%m-%dT%H:%M:%SZ")
    jobs=[dict(id=str(i),deliveries=[dict(places=[dict(location=dict(index=i),duration=int(service[i]),
                times=[[when(windows[i,0]),when(windows[i,1])]])], demand=demands[i].tolist())]) for i in case.expected]
    truck=dict(typeId="truck", vehicleIds=[f"truck{i}" for i in range(case.limit)],profile=dict(matrix="car"),
               costs=dict(fixed=0,distance=.01,time=case.model.cold/TICKS),capacity=capacity,
               shifts=[dict(start=dict(earliest=when(windows[0,0]),latest=when(windows[0,1]),location=dict(index=0)),
                            end=dict(latest=when(windows[0,1]),location=dict(index=0)))])
    problem=json.dumps(dict(plan=dict(jobs=jobs),fleet=dict(vehicles=[truck],profiles=[dict(name="car")]),
                            objectives=[[dict(type="minimize-unassigned")],[dict(type="minimize-cost")]]))
    # Time already has its own coefficient in the pragmatic engine.
    proxy=arcs-np.rint(100*case.model.cold*(case.minutes+case.nodes[None,:,6])).astype(np.int64)
    matrix=json.dumps(dict(profile="car",travelTimes=durations.ravel().tolist(),
                           distances=np.maximum(proxy,0).ravel().tolist()))
    seconds=int(case.remaining()-1)
    if seconds>0:
        params=json.dumps(dict(termination=dict(maxTime=seconds,maxGenerations=1000000),
                               environment=dict(parallelism=dict(numThreadPools=1,threadsPerPool=1))))
        out=json.loads(vrp_cli.solve_pragmatic(problem,[matrix],params))
        routes=[[int(a["jobId"]) for stop in tour["stops"] for a in stop["activities"] if a["type"]=="delivery"]
                for tour in out["tours"]]
        case.offer(routes,"VRP pragmatic",split=True)


def ils_run(case, initial):
    import pyvrp
    durations,demands,capacity,service,windows,arcs=case.native_data()
    depot=pyvrp.Depot(x=0,y=0,tw_early=int(windows[0,0]),tw_late=int(windows[0,1]))
    clients=[pyvrp.Client(x=0,y=0,delivery=demands[i].tolist(),service_duration=int(service[i]),
                         tw_early=int(windows[i,0]),tw_late=int(windows[i,1])) for i in case.expected]
    vehicle=pyvrp.VehicleType(num_available=case.limit,capacity=capacity,tw_early=int(windows[0,0]),
                              tw_late=int(windows[0,1]),unit_distance_cost=1,
                              unit_duration_cost=max(1,round(1000*case.model.cold/TICKS)))
    incoming=case.minutes+case.nodes[None,:,6]
    proxy=np.rint(1000*(case.money*case.km+case.model.price*case.model.rate*case.nodes[None,:,3]*incoming)).astype(np.int64)
    np.fill_diagonal(proxy,0)
    instance=pyvrp.ProblemData(clients,[depot],[vehicle],[proxy],[durations])
    initial_plan=pyvrp.Solution(instance,[list(r) for r in initial]) if initial else None
    for phase,span in enumerate((5,15,100)):
        if case.remaining()<.15:
            break
        stop=min(case.deadline-.12,perf_counter()+span)
        out=pyvrp.solve(instance,lambda _:perf_counter()>=stop,seed=SEED+phase,collect_stats=False,display=False,
                        initial_solution=initial_plan)
        case.offer([r.visits() for r in out.best.routes()],"PyVRP-ILS",split=True)
        initial_plan=out.best if out.best.is_feasible() else initial_plan


def java_run(case, initial, method):
    with TemporaryDirectory(dir=HERE) as tmp:
        folder=Path(tmp)
        inp=dict(fleet=case.limit,n=case.n,rate=case.model.rate,minimum=case.model.minimum,
                 price=case.model.price,cold=case.model.cold,rateKm=case.money,massLimit=case.mass_limit,
                 volumeLimit=case.volume_limit or 0,nodes=np.nan_to_num(case.nodes).tolist(),
                 volume=case.volume.tolist(),seed=initial)
        meta=folder/"case.json"
        matrix=folder/"matrices.bin"
        meta.write_text(json.dumps(inp,allow_nan=False),encoding="utf-8")
        with matrix.open("wb") as f:
            case.minutes.astype(">f8").tofile(f)
            case.km.astype(">f8").tofile(f)
        remain=case.remaining()
        if remain<1:
            return
        cmd=["java","-Xmx1g","-XX:ActiveProcessorCount=1",
             "-XX:+UseSerialGC","-cp",f"{HERE}:{HERE}/java_deps/*","RichRouting",method,str(meta),str(matrix),
             str(max(1,int((remain-.65)*1000))),str(SEED)]
        with (folder/"errors.txt").open("w+") as stderr:
            with subprocess.Popen(cmd,text=True,stdout=subprocess.PIPE,stderr=stderr) as process:
                expired=Event()
                def stop_at_deadline():
                    if process.poll() is None:
                        expired.set()
                        process.kill()
                timer=Timer(max(.01,case.remaining()-.035),stop_at_deadline)
                timer.start()
                try:
                    for line in process.stdout:
                        if line.startswith("ROUTES "):
                            case.offer(json.loads(line[7:]),method)
                    code=process.wait()
                finally:
                    timer.cancel()
            if code!=0 and not expired.is_set():
                stderr.seek(0)
                raise RuntimeError(f"Java exit {code}: "+stderr.read()[-2500:])


def run(row, method, budget):
    case=Case(row,budget)
    certificate=[]
    if row["group"]=="Solomon":
        certificate=[i for i in case.expected if case._route((i,)) is None]
    if not certificate:
        initial=case.initial()
        if initial:
            case.offer(initial,"common_feasible_opening")
        if method=="VROOM":
            vroom_run(case,initial)
        elif method=="VRP pragmatic":
            pragmatic_run(case,initial)
        elif method=="PyVRP-ILS":
            ils_run(case,initial)
        else:
            java_run(case,initial,method)
    wall=perf_counter()-case.start
    final=case.history[-1] if case.history else None
    audited=case.score(final["routes"],audit=True) if final else None
    route={}
    if audited:
        vehicle=audited["used_vehicles"]
        duty=audited["refrigeration_cost_U"]/case.model.cold
        route=dict(vehicles=vehicle,km=audited["distance_km"],drive_min=audited["drive_min"],
                   waiting_min=max(0,duty-audited["drive_min"]-float(case.nodes[:,6].sum())),route_min=duty,
                   mean_load=float(case.nodes[:,3].sum())/(vehicle*case.mass_limit),
                   weighted_quality=1-audited["quality_loss_value_U"]/case.nominal,min_quality=audited["minimum_quality"])
    return dict(case=row["case"],group=row["group"],N=row["N"],family=row.get("family"),arm=method,seed=SEED,
                cpu=sorted(os.sched_getaffinity(0)),budget_s=budget,wall_s=wall,certificate_customers=certificate,
                status="FEASIBLE" if final else "CERTIFIED_INFEASIBLE" if certificate else "NO_FEASIBLE_INCUMBENT",
                terminal_U=final["U"] if final else None,terminal_score=audited,route_metrics=route,
                final_origin=final["origin"] if final else None,history=case.history,solver_candidates=dict(case.counts))


def main():
    p=argparse.ArgumentParser(description=__doc__)
    p.add_argument("method",choices=ARMS)
    p.add_argument("case")
    p.add_argument("budget",type=float)
    p.add_argument("dest",type=Path)
    args=p.parse_args()
    rows=json.loads((HERE/"panel.json").read_text(encoding="utf-8"))
    r=next(r for r in rows if r["case"]==args.case)
    result=run(r,args.method,args.budget)
    with gzip.open(args.dest,"wt",encoding="utf-8") as f:
        json.dump(result,f,allow_nan=False)
    print(args.case,args.method,result["status"],result["terminal_U"],result["final_origin"],flush=True)


if __name__=="__main__":
    main()
