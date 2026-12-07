"""Exercise frozen classical ALNS APIs on artificial tasks and guarded clocks."""
from collections import Counter
from contextlib import ExitStack, nullcontext
from functools import lru_cache
from pathlib import Path
from types import SimpleNamespace
import ast
import json
import sys
from unittest.mock import patch

ROOT=Path(__file__).resolve().parents[5]
sys.path.insert(0,str(ROOT/'C-VRP_Cold-chainVehicleRoutingProblem/scripts/static_profit'))
sys.path.insert(0,str(ROOT/'research/paper_preparation_20261023/bottleneck_plan/order_flexible_split_prepared_20261108/runtime'))

import profit_core as core
import profit_search as search
import timed_search as timed
from ofs_accounting import instrument
import warm_candidate
from stage_plan import stage_plan,read


class Model:
    price=100
    def route(self,r):
        return SimpleNamespace(feasible=True,net_benefit=100*len(r)-1)


class Task:
    role='validation'
    def __init__(self):
        self.model=Model()
        self.route=lru_cache(maxsize=30000)(self.model.route)
        self.ins=dict(nodes=[[i,0,0,1,0,100,0] for i in range(101)],
                      distance=[[abs(a-b) for b in range(101)] for a in range(101)])
        self.clock=0.0
        self.delay_audit=False
    def initial(self):raise AssertionError('Warm input was not bound')
    def identity(self):return dict(role=self.role)
    def evaluate(self,routes,*,audit=False):
        assert sorted(c for r in routes for c in r)==list(range(1,101))
        scores=[self.route(tuple(r)) for r in routes]
        value=sum(s.net_benefit for s in scores)
        if audit:
            assert core.independent_audit(self.model,scores,True)==value
            if self.delay_audit:self.clock=3
        return dict(net_benefit_U=value,independently_audited=audit)


class Quota:
    def __init__(self):self.strict=0;self.independent=0;self.operations=Counter()
    def route(self):self.strict+=1
    def independent_route(self):self.independent+=1


def main():
    here=Path(__file__).parent
    for path in here.glob('*.py'):ast.parse(path.read_text(encoding='utf8'))
    cases=[]
    routes=tuple((i,) for i in range(1,101))
    def independent(model,scores,*args,**kwargs):return sum(s.net_benefit for s in scores)
    with patch.object(core,'independent_audit',independent), \
         patch.object(search,'require_operation',lambda op:None), \
         patch.object(timed,'require_operation',lambda op:None), \
         patch.object(timed,'single_cpu_guard',lambda:[0]):
        task=Task();quota=Quota();meter=SimpleNamespace(count=Counter(),timing=lambda name:nullcontext())
        with ExitStack() as stack:
            instrument(task,quota,meter,stack)
            result=warm_candidate.warm_alns(task,routes,9900,start=0,deadline=4,
                                             now=lambda:task.clock,iterations=1)
        assert result['seed']==20261115 and result['counts']['iterations']==1
        assert task.role=='validation' and result['history']
        assert quota.strict==meter.count['route_requests']+meter.count['direct_model_requests']
        assert quota.independent==meter.count['online_independent_routes'] and quota.independent>0
        assert all(e['elapsed_s']<=2 and e['score']['independently_audited'] for e in result['history'])
        cases.append('normal frozen classical API with warm input, validation role, seed and paired accounting')
        task=Task();task.delay_audit=True
        result=warm_candidate.warm_alns(task,routes,9900,start=0,deadline=4,
                                         now=lambda:task.clock,iterations=1)
        assert not result['history'] and result['late']
        cases.append('independent audit crossing warm deadline is rejected')

        original_classical=timed.classical_search
        def failure_then_finish(task,method,**kwargs):
            clock=timed.SearchClock(task,kwargs['seconds'])
            clock.failure='ValueError: artificial evaluator failure'
            raise warm_candidate.WarmStop('TIME')
        with patch.object(timed,'classical_search',failure_then_finish):
            try:
                warm_candidate.warm_alns(Task(),routes,9900,start=0,deadline=4,now=lambda:0)
                raise AssertionError('Recorded failure was masked')
            except RuntimeError as exc:
                assert 'artificial evaluator failure' in str(exc)
        cases.append('actual failure propagates when closing is stopped')
    folder=here/'local_plan'
    if folder.exists():plan=read(folder/'plan.json')
    else:
        folder.mkdir();plan=stage_plan('probe',folder,None,dict(cpu=0,gpu=None,threads=1))
    assert len(plan['cells'])==66 and all(c['seconds']==4 for c in plan['cells'])
    assert {c['arm'] for c in plan['cells']}=={'CONTROL','WARM'}
    assert plan['limits']['total']==53_818_600
    cases.append('66 post-LABELLED bindings and 800k/5000/50-state budgets')
    output=dict(status='PASS',real_route_evaluations=0,checks=cases,
                normal_api_artificial_requests=quota.strict,normal_api_artificial_independent=quota.independent)
    (here/'local_acceptance.json').write_text(json.dumps(output,indent=2),encoding='utf8')
    print(json.dumps(output))


if __name__=='__main__':main()
