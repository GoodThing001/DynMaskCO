"""Restricted set partitioning of routes from recent feasible reconstructions."""
from collections import deque
import time
import warnings

import numpy as np
from scipy.optimize import Bounds,LinearConstraint,milp
from scipy.sparse import csc_matrix

class RouteBank:
    def __init__(self,task):
        self.task=task
        self.entries=deque(maxlen=24)
        self.calls=0
        self.new_covers=0
        self.solver_s=0.

    def add(self,routes):
        routes=tuple(sorted(tuple(r) for r in routes))
        if not self.entries or self.entries[-1]!=routes:
            self.entries.append(routes)

    def combine(self,incumbent,deadline):
        before=time.perf_counter()
        if len(self.entries)<3 or before+.08>=deadline:
            return None
        choices={}
        for solution in (*self.entries,incumbent):
            for r in solution:
                key=frozenset(r)
                if key in choices and choices[key][1]==r:continue
                value=self.task.route(r).net_benefit
                if key not in choices or value>choices[key][0]:
                    choices[key]=(value,r)
        cols=list(choices.values())
        rows=[];indices=[];cost=[]
        for j,(v,route) in enumerate(cols):
            rows.extend(i-1 for i in route)
            indices.extend([j]*len(route))
            cost.append(sum(self.task.route((i,)).net_benefit for i in route)-v)
        matrix=csc_matrix((np.ones(len(rows)),(rows,indices)),shape=(100,len(cols)))
        seconds=min(.18,deadline-time.perf_counter()-.02)
        if seconds<=0:return None
        self.calls+=1
        with warnings.catch_warnings():
            warnings.filterwarnings("ignore",message="Unrecognized options detected.*threads")
            result=milp(np.asarray(cost),integrality=np.ones(len(cols)),bounds=Bounds(0,1),
                        constraints=LinearConstraint(matrix,1,1),options={"time_limit":seconds,"mip_rel_gap":0.,"threads":1})
        self.solver_s+=time.perf_counter()-before
        if result.x is None or time.perf_counter()>=deadline:return None
        routes=tuple(cols[j][1] for j,x in enumerate(result.x) if x>.5)
        if sorted(i for r in routes for i in r)!=list(range(1,101)):return None
        value=self.task.evaluate(routes)["net_benefit_U"]
        if value<=self.task.evaluate(incumbent)["net_benefit_U"]+1e-7:return None
        self.new_covers+=1
        return routes
