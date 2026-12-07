"""Data-free checks for split acceptance, time limits and branch selection."""
from collections import Counter
from contextlib import nullcontext
from functools import lru_cache
import json
from pathlib import Path
from types import SimpleNamespace
from unittest.mock import patch
import sys
import route_split
from stage_report import decide


class Clock:
    def __init__(self):self.t=0.
    def __call__(self):return self.t


class Task:
    def __init__(self,clock,*,step=0.,audit_step=0.,gain=True,infeasible=False):
        self.clock,self.step,self.audit_step=clock,step,audit_step
        self.gain,self.infeasible=gain,infeasible
        self.route=lru_cache(maxsize=30000)(self.raw)
    def raw(self,route):
        self.clock.t+=self.step
        return SimpleNamespace(feasible=not(self.infeasible and len(route)==1),net_benefit=100*len(route)-(sum((i+1)*x for i,x in enumerate(route)) if self.gain else 0))
    def evaluate(self,routes,*,audit=False):
        assert sorted(x for r in routes for x in r)==list(range(1,7))
        assert len(routes)<=100
        values=[self.route(tuple(r)) for r in routes];assert all(v.feasible for v in values)
        self.clock.t+=self.audit_step
        return dict(net_benefit_U=sum(v.net_benefit for v in values),independently_audited=audit)


def main():
    rows=(tuple(range(1,7)),);checks=[]
    for label,kwargs,expected in [('positive',{},True),('no_gain',{'gain':False},False),
            ('bounded_retained',{'step':.01,'audit_step':.001},True),('late_audit',{'audit_step':.2},False)]:
        clock=Clock();task=Task(clock,**kwargs);value=task.route(rows[0]).net_benefit;task.route.cache_clear();clock.t=0.
        result=route_split.scan(task,rows,value,start=0.,deadline=2.,now=clock)
        assert bool(result['history'])==expected,(label,result)
        if expected:
            event=result['history'][0];assert event['score']['net_benefit_U']>value
            assert event['routes'][0]+event['routes'][1]==rows[0]
            assert event['elapsed_s']<=.1
        checks.append(label)
    clock=Clock();task=Task(clock);value=task.route(rows[0]).net_benefit
    info=task.route.cache_info();quota=SimpleNamespace(operations=Counter())
    quota.route=lambda:quota.operations.update(['requests'])
    meter=SimpleNamespace(count=Counter(),timing=lambda name:nullcontext())
    pipeline=SimpleNamespace(run=lambda *a,**k:dict(history=[],records=[],late=False))
    with patch.dict(sys.modules,{'timing_pipeline':pipeline}):
        result=route_split.run(task,rows,value,'FULL',quota,task.route,start=0.,window_start=0.,deadline=1e30,meter=meter)
    assert task.route.cache_info()==info and quota.operations['requests']>0
    checks.append('private_cache_and_request_count')
    def metric(v,n=20):return dict(mean_U=v,improved=n,worst_U=v,by_seed={'1':v,'2':v},by_geometry={f'XTW-n{k}':v for k in [106,181,190]})
    m={'EXHAUSTIVE':metric(10),'BOUNDED':metric(9)}
    assert decide('D',m)[0]=='RUN_B'
    m['BOUNDED']['mean_U']=8.99;assert decide('D',m)[0]=='LOCK_P'
    m={'M-ALNS':metric(30),'M-REFERENCE':metric(6)}
    assert decide('B',m)[0]=='LOCK_S'
    m['M-REFERENCE']['worst_U']=-26;assert decide('B',m)[0]=='LOCK_P'
    m={'M-ALNS':metric(30,10),'M-REFERENCE':metric(6,10)}
    for value in m.values():value['paired_t_95']=[1,40]
    assert decide('C',m)[0]=='INDEPENDENT_PANEL_SUPPORTED'
    m['M-ALNS']['paired_t_95']=[0,40];assert decide('C',m)[0]=='STOP_INDEPENDENT_PANEL'
    checks.append('D_B_C_original_gates')
    print(json.dumps(dict(status='PASS',checks=checks,real_route_evaluations=0)))


if __name__=='__main__':main()
