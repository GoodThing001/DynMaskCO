"""Directed travel time and geometric transport cost for the cold-chain route model."""
from functools import lru_cache
import math
from time import perf_counter
from types import SimpleNamespace
import numpy as np


def route_score(row, model, minutes, geometry, sequence):
    """Find canonical departure backwards, replay stops forwards and charge geometric km."""
    nodes = row["nodes"]
    if not sequence or sum(nodes[i][3] for i in sequence) > row["config"]["routing"]["capacity_kg"]+1e-7:
        return None
    latest, after = nodes[0][5], 0
    for i in reversed(sequence):
        latest = min(nodes[i][5], latest-minutes[i,after]-nodes[i][6])
        if latest < nodes[i][4]-1e-7:
            return None
        after = i
    departure = latest-minutes[0,after]
    if departure < nodes[0][4]-1e-7:
        return None
    at, previous, km, drive, revenue, loss, minimum = departure, 0, 0., 0., 0., 0., 1.
    for i in sequence:
        km += geometry[previous,i]
        drive += minutes[previous,i]
        at = max(at+minutes[previous,i], nodes[i][4])
        if at > nodes[i][5]+1e-7:
            return None
        at += nodes[i][6]
        quality = 1.-model.rate*(at-departure)
        if quality < model.minimum-1e-7:
            return None
        minimum = min(minimum,quality)
        value = model.price*nodes[i][3]
        revenue += value*quality
        loss += value*(1.-quality)
        previous = i
    km += geometry[previous,0]
    drive += minutes[previous,0]
    end = at+minutes[previous,0]
    if end > nodes[0][5]+1e-7:
        return None
    cold = model.cold*(end-departure)
    net = revenue - cold - km*row["config"]["money"]["distance_U_per_km"]
    return tuple(map(float,(net,km,drive,cold,loss,minimum)))


class RoadTask:
    def __init__(self,row,minutes,library,start,cap,*,road_km=None):
        from native_size import ProjectionTask, sized_evaluator
        self.row,self.c,self.condition = row,row["config"],row["condition"]
        self.fold,self.role = 0,"development"
        if road_km is None:
            base = ProjectionTask(row)
            self.model,self.ins = base.model,base.ins
        else:
            self.ins = dict(name=row["case"],nodes=row["nodes"],distance=road_km)
            model, _ = sized_evaluator(row["N"])
            self.model = model(self.ins,self.c,self.condition["profile"],self.condition["minimum_quality"])
        self.geometry = np.asarray(self.ins["distance"], dtype=np.float64)
        self.minutes = minutes
        speed = self.c["routing"]["speed_km_per_min"]
        self.distance = np.ascontiguousarray(minutes*speed)
        self.ins["distance"] = self.distance
        self.native_inputs = np.ascontiguousarray(np.stack((self.distance,self.geometry)))
        self.nodes = np.ascontiguousarray(row["nodes"], dtype=np.float64)
        model = self.model
        self.params = np.array([speed,model.rate,model.minimum,model.price,self.c["money"]["distance_U_per_km"],
                                model.cold,self.c["routing"]["capacity_kg"]])
        self.library,self.started,self.cap = library,start,cap
        self.nominal = model.price*sum(v[3] for v in row["nodes"])
        self.coverage = list(range(1,row["N"]+1))
        self.accepted,self.least = [],None
        self.route = lru_cache(maxsize=16000)(self.native_route)
        self.full = lru_cache(maxsize=8000)(self.full_route)

    def identity(self):
        return {k:self.row[k] for k in ("case","source","mother","N")}

    def initial(self):
        return self.initial_fleet

    def native_route(self, sequence):
        ids = np.asarray(sequence,dtype=np.int32)
        val = self.library.road_route(self.nodes,self.native_inputs,self.params,ids,len(ids))
        feasible = math.isfinite(val)
        return SimpleNamespace(route=sequence,feasible=feasible,net_benefit=val if feasible else 0.)

    def full_route(self, sequence):
        result = route_score(self.row,self.model,self.minutes,self.geometry,sequence)
        native = self.route(sequence)
        if native.feasible != (result is not None) or (result is not None and abs(result[0]-native.net_benefit)>1e-6):
            raise ValueError(f"Road native and backward schedule disagree in {self.row['case']}")
        if result is None:
            raise ValueError(f"Infeasible road route in completed candidate {self.row['case']}")
        return result

    def evaluate(self,routes,*,audit=False):
        fleet = tuple(tuple(r) for r in routes)
        if sorted(i for r in fleet for i in r)!=self.coverage or any(not r for r in fleet):
            raise ValueError("Road fleet does not cover all customers exactly once")
        scores = list(map(self.full,fleet))
        u,km,drive,cold,loss = (math.fsum(s[k] for s in scores) for k in range(5))
        elapsed = perf_counter()-self.started
        event = dict(U=u,elapsed_s=elapsed,routes=fleet,used_vehicles=len(fleet),distance_km=km,
                     road_minutes=drive,refrigeration_cost_U=cold,quality_loss_value_U=loss)
        if elapsed<=self.cap:
            if self.least is None or (len(fleet),-u)<(self.least["used_vehicles"],-self.least["U"]):
                self.least=event
            if len(fleet)<=self.row["K"] and (not self.accepted or self.accepted[-1]["U"]+1e-7<u):
                self.accepted.append(event)
        return dict(net_benefit_U=u,equivalent_loss_cost_U=self.nominal-u,quality_loss_value_U=loss,
                    distance_km=km,refrigeration_cost_U=cold,used_vehicles=len(fleet),
                    minimum_quality=min(s[5] for s in scores),independently_audited=True)


def nearest(task):
    """Use the original nearest feasible extension with directed road-time ordering."""
    n = task.row["N"]
    ranked = np.argsort(task.minutes,axis=1,kind="stable").tolist()
    remaining = set(range(1,n+1))
    fleet = []
    while remaining:
        line = ()
        while True:
            i = next((i for i in ranked[line[-1] if line else 0]
                      if i in remaining and task.route(line+(i,)).feasible),None)
            if i is None:
                break
            line += (i,)
            remaining.remove(i)
        if not line:
            raise ValueError("No road-feasible singleton can extend the current initial fleet")
        fleet.append(line)
    return tuple(fleet)
