"""Artificial route coverage, domain, and deadline checks."""
import json
from pathlib import Path
from types import SimpleNamespace

from long_tail_exchange import Search, SearchCut, exchange, polish


class Task:
    def __init__(self,scores):
        self.scores=scores
        self.ins=dict(distance=[[abs(i-j) for j in range(16)] for i in range(16)])
        self.clock=0.0
        self.time_after=None
        self.late=False
        self.audit_calls=0

    def route(self,route):
        if tuple(route)==self.time_after:
            self.clock=0.91
        return SimpleNamespace(feasible=True,net_benefit=self.scores.get(tuple(route),0.0))

    def evaluate(self,routes,audit=False):
        assert audit
        self.audit_calls+=1
        if self.late:
            self.clock=1.01
        return dict(net_benefit_U=sum(self.scores.get(tuple(r),0.0) for r in routes),independently_audited=True)


def main():
    checks=[]
    left,right=tuple(range(1,8)),tuple(range(8,15))
    for a in range(8):
        for b in range(8):
            first,second=exchange(left,right,a,b)
            assert first==left[:a]+right[b:] and second==right[:b]+left[a:]
            assert sorted(first+second)==list(range(1,15))
    checks.append('suffix exchange preserves coverage and each retained segment direction')

    first,second=exchange(left,right,2,5)
    task=Task({first:40,second:60})
    result=polish(task,(left,right),0,start=0,deadline=5,now=lambda:task.clock)
    assert result['history'][0]['gain_U']==100 and result['history'][0]['routes']==(first,second)
    assert task.audit_calls==1 and len(result['history'])==1
    assert result['local_deadline_s']==1 and result['exit']=='NO_ECONOMIC_IMPROVEMENT'
    checks.append('strict complete-action gain and stop after full zero-improvement scan')

    task=Task({right+left:25})
    result=polish(task,(left,right),0,start=0,deadline=5,now=lambda:task.clock)
    assert result['history'][0]['routes']==(right+left,)
    checks.append('empty exchanged route is removed without losing customers')

    small=left[:-1]
    task=Task({right+small:25})
    result=polish(task,(small,right),0,start=0,deadline=5,now=lambda:task.clock)
    assert not result['history'] and result['counts']['pairs_excluded_small']==1
    checks.append('total at most thirteen customers excluded')

    task=Task({first:40,second:60})
    task.time_after=second
    result=polish(task,(left,right),0,start=0,deadline=5,now=lambda:task.clock)
    assert len(result['history'])==1 and result['history'][0]['retained_after_cut']
    assert result['history'][0]['gain_U']==100 and result['exit']=='TIME'
    checks.append('complete positive candidate retained at time cut and audited before local deadline')

    task=Task({first:40,second:60})
    task.late=True
    result=polish(task,(left,right),0,start=0,deadline=5,now=lambda:task.clock)
    assert not result['history'] and result['late'] and result['exit']=='LATE_AUDIT'
    checks.append('late independent audit rejected')

    task=Task({})
    search=Search(task,1,lambda:0)
    search.counts['route_requests']=180000
    try:
        search.score(left)
        raise AssertionError('Missing shared soft request cap')
    except SearchCut as exc:
        assert str(exc)=='SOFT_REQUEST_LIMIT'
    result=polish(task,(left,right),0,start=0,deadline=0,now=lambda:0)
    assert not result['history'] and task.audit_calls==0
    checks.append('shared request cap and exhausted outer deadline')
    output=dict(status='PASS',checks=checks,real_route_evaluations=0,
                maximum_acceptances=2,local_seconds=1,soft_route_requests=180000)
    Path(__file__).with_name('local_acceptance.json').write_text(json.dumps(output,indent=2),encoding='utf8')
    print(json.dumps(output))


if __name__=='__main__':
    main()
