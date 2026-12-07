"""Fixed current-loss allocation and related removal; no counterfactual evaluation."""
import math
import time
from types import SimpleNamespace
import numpy as np
from action_calibration_quota_v2 import Quota as BaseQuota

CASES = ('r101', 'r201', 'rc101', 'rc201')
ARMS = ('U', 'SR', 'ER')

class Quota(BaseQuota):
    CELL=4000000
    CELL_CLOSE=200
    ONLINE=130000000
    CLOSE=9600
    TOTAL=132000000
    POST=1600000
    def forward(self):
        if self.phase == 'setup':
            if self.forwards != 0 or self.first_failure:
                self.reject('only one declared warmup')
        else:
            self.require_core()
        if self.forwards >= 80000:
            self.reject('80000 total forwards reached')
        self.forwards += 1

def allocate(route, result, nodes, distance, price, distance_cost):
    if not result.feasible or tuple(result.route) != tuple(route):
        raise ValueError('current feasible route record required')
    stops={s['customer']:s for s in result.stops}
    load=math.fsum(nodes[i][3] for i in route)
    if load <= 0 or set(stops) != set(route):
        raise ValueError('current route fields missing')
    pieces={i:[price*nodes[i][3]*(1-stops[i]['quality']),0.,
               result.refrigeration_cost*nodes[i][3]/load] for i in route}
    pieces[route[0]][1] += distance_cost*distance[0][route[0]]
    pieces[route[-1]][1] += distance_cost*distance[route[-1]][0]
    for a,b in zip(route,route[1:]):
        cost=.5*distance_cost*distance[a][b]
        pieces[a][1]+=cost;pieces[b][1]+=cost
    actual=[math.fsum(v[k] for v in pieces.values()) for k in range(3)]
    expected=[result.quality_loss_value,distance_cost*result.distance,result.refrigeration_cost]
    if any(not math.isfinite(x) or x<0 for v in pieces.values() for x in v):
        raise ValueError('invalid loss component')
    if any(abs(a-b)>1e-7 for a,b in zip(actual,expected)):
        raise ValueError('current loss allocation not conserved')
    return pieces

def distribution(burden):
    g=np.asarray(burden,np.float64)
    total=math.fsum(g)
    if len(g)!=100 or not np.isfinite(g).all() or (g<0).any() or total<=0:
        raise ValueError('positive finite current loss required')
    p=.005+.5*g/total
    if abs(math.fsum(p)-1)>1e-12:
        raise ValueError('invalid anchor probability')
    return p

def anchor_from_u(p,u):
    if not 0<=u<1:raise ValueError('u outside [0,1)')
    cdf=np.cumsum(p,dtype=np.float64);cdf[-1]=1.
    return int(np.searchsorted(cdf,u,side='right'))+1

def related(anchor,distance):
    return (anchor,)+tuple(sorted((i for i in range(1,101) if i!=anchor),
                                 key=lambda i:(distance[anchor][i],i))[:9])

class RemovalRNG:
    def __init__(self, seed, arm, task, holder, quota, meter, emit, regime):
        self.rng=np.random.default_rng(seed)
        self.arm,self.task,self.holder=arm,task,holder
        self.quota,self.meter,self.emit,self.regime=quota,meter,emit,regime
        self.records=[]
    def choice(self, values, *, size, replace):
        from profit_search import check_time
        self.quota.require_core();clock=self.holder['clock']
        check_time(clock.deadline)
        if size!=10 or replace or not np.array_equal(values,np.arange(1,101)):
            raise ValueError('original remove10 interface required')
        start=time.perf_counter();before=self.quota.cell_requests
        anchor=u=None;totals=None;p=g=None
        with self.meter.timing('removal_selection_s'):
            if self.arm=='U':
                removed=self.rng.choice(values,size=size,replace=replace)
            else:
                u=float(self.rng.random())
                if self.arm=='ER':
                    pieces={}
                    routes=self.holder['current_routes']
                    for route in routes:
                        check_time(clock.deadline)
                        result=self.task.route(route)
                        pieces.update(allocate(route,result,self.task.ins['nodes'],self.task.ins['distance'],
                            self.task.model.price,self.task.c['money']['distance_U_per_km']))
                    if sorted(pieces)!=list(range(1,101)):raise ValueError('current source coverage mismatch')
                    g=np.asarray([math.fsum(pieces[i]) for i in range(1,101)],np.float64)
                    totals=dict(quality_loss_U=math.fsum(v[0] for v in pieces.values()),
                        distance_cost_U=math.fsum(v[1] for v in pieces.values()),
                        refrigeration_cost_U=math.fsum(v[2] for v in pieces.values()),total_U=math.fsum(g))
                    p=distribution(g)
                elif self.arm=='SR':p=np.full(100,.01,np.float64)
                else:raise ValueError('unknown destroy arm')
                anchor=anchor_from_u(p,u)
                removed=np.asarray(related(anchor,self.task.ins['distance']),dtype=int)
        row=dict(iteration=len(self.records)+1,anchor=anchor,u=u,removed=[int(i) for i in removed],
            selection_s=time.perf_counter()-start,selection_requests=self.quota.cell_requests-before,
            current_loss=totals,completed_selection_s=clock.elapsed())
        if self.regime=='fixed32' and p is not None:
            row['probabilities']=p.tolist()
            if g is not None:row['burden_by_customer']=g.tolist()
        self.emit(row);self.records.append(row)
        self.meter.count['removal_selections']+=1
        self.meter.count['removal_route_requests']+=row['selection_requests']
        check_time(clock.deadline)
        return removed

def numpy_removal_interface(adapter):
    # Scope only timed_search's name; the shared NumPy RNG module is untouched.
    return SimpleNamespace(arange=np.arange,random=SimpleNamespace(default_rng=lambda seed:adapter))
