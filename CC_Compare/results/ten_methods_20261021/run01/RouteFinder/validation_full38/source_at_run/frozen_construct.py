"""Shared business environment, not a substitute for a method's neural policy.

Every append re-schedules the WHOLE route with the frozen oracle (including
old customers, dispatch, continuous waits and return). No reference schedule
is used. Inputs are features only; original coordinates/files are unchanged.
"""
import sys
import time
from pathlib import Path
import numpy as np

sys.path.insert(0, str(Path(__file__).resolve().parents[1]))
from project_paths import configure_imports
configure_imports(('comparison_methods','static_profit'))
from profit_core import ProfitTask
from profit_search import BudgetExpired


class ConstructState:
    def __init__(self, task):
        self.task=task
        self.routes=[]
        self.current=()
        self.remaining=set(range(1,101))
        self.previous=0

    @property
    def done(self):return not self.remaining

    def allowed(self,deadline=float('inf')):
        allowed=np.zeros(101,dtype=bool)
        allowed[0]=bool(self.current)
        for i in sorted(self.remaining):
            if time.perf_counter()>=deadline:raise BudgetExpired()
            # Model.route computes capacity, every TW/completion quality,
            # optimized departure and closed return for the entire prefix.
            allowed[i]=self.task.route(self.current+(i,)).feasible
        if not allowed.any():raise ValueError('NO_FEASIBLE_ACTION')
        return allowed

    def step(self,i):
        i=int(i)
        if i==0:
            if not self.current:raise ValueError('empty route action')
            self.routes.append(self.current);self.current=()
        else:
            if i not in self.remaining:raise ValueError('duplicate/non-source customer')
            candidate=self.current+(i,)
            if not self.task.route(candidate).feasible:raise ValueError('hard constraint violation')
            self.current=candidate;self.remaining.remove(i)
        self.previous=i

    def solution(self):
        if not self.done:raise ValueError('incomplete construction')
        return tuple(self.routes)+((self.current,) if self.current else ())

    def dynamics(self):
        if self.current:
            r=self.task.route(self.current)
            load=sum(self.task.ins['nodes'][i][3] for i in self.current)/20000
            return load,(r.stops[-1]['completion']-r.departure)/1440,r.distance/1440,r.min_quality
        return 0.,0.,0.,1.


def features(task,torch,device):
    """Feature normalization only; original model always evaluates physical units."""
    x=np.asarray(task.ins['nodes'],dtype=np.float64)
    t=lambda v:torch.as_tensor(v,dtype=torch.float32,device=device)
    locs=t(x[:,1:3]/1440)[None]
    demand=t(x[:,3]/20000)[None]
    return dict(locs=locs,depot=locs[:,:1],loc=locs[:,1:],demand=demand[:,1:],
        demand_linehaul=demand,demand_backhaul=torch.zeros_like(demand),
        time_windows=t(x[:,4:6]/1440)[None],service_time=t(x[:,6]/1440)[None],
        distance_limit=t([[0]]),open_route=t([[0]]),vehicle_capacity=t([[1]]),
        p_s_tag=t([[1,0,1,0,0]]))
