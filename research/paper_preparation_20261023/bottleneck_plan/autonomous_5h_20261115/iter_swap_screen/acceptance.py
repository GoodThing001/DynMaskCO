import ast
import itertools
import json
from pathlib import Path
from unittest.mock import patch

from ejection import SearchLimit
import iter_candidate
import swap_economic
from stage_plan import stage_plan,read


class Task:
    def __init__(self):
        self.orders=list(itertools.permutations((1,2,3,4)))[:9]
        self.audits=0
        self.ins=dict(distance=[[1]*5 for _ in range(5)])
    def evaluate(self,routes,audit=False):
        self.audits+=1
        return dict(net_benefit_U=10*self.orders.index(tuple(routes[0])),independently_audited=True)


def main():
    root=Path(__file__).parent
    for path in root.glob('*.py'):ast.parse(path.read_text(encoding='utf8'))
    for limit in (2,8):
        task=Task();scans=[]
        def scan(self,routes,value):
            scans.append(value)
            self.counts['route_requests']+=1
            candidate=(task.orders[int(value/10)+1],)
            self.best=(value+10,candidate,'SWAP_STAR',(1,2),(routes[0],routes[0]))
        with patch.object(swap_economic.MoveSearch,'scan',scan):
            result=swap_economic.polish(task,(task.orders[0],),0,start=0,deadline=4,now=lambda:0,max_sweeps=limit)
        assert len(result['history'])==limit and task.audits==limit
        assert result['termination_reason']=='ACCEPTANCE_LIMIT'
        assert [h['gain_U'] for h in result['history']]==[10]*limit
        assert all(h['elapsed_s']<=4 for h in result['history'])
    task=Task();scans=[]
    def cut(self,routes,value):
        scans.append(1)
        self.best=(10,(task.orders[1],),'SWAP_STAR',(1,2),(routes[0],routes[0]))
        raise SearchLimit('TIME')
    with patch.object(swap_economic.MoveSearch,'scan',cut):
        result=swap_economic.polish(task,(task.orders[0],),0,start=0,deadline=4,now=lambda:0,max_sweeps=8)
    assert len(scans)==1 and len(result['history'])==1 and result['termination_reason']=='TIME'
    scans=[]
    def no_gain(self,routes,value):scans.append(1);self.best=None
    with patch.object(swap_economic.MoveSearch,'scan',no_gain):
        result=swap_economic.polish(task,(task.orders[0],),0,start=0,deadline=4,now=lambda:0,max_sweeps=8)
    assert len(scans)==1 and not result['history']
    quotas=swap_economic.MoveSearch(task,4,lambda:0)
    quotas.counts['route_requests']=180000
    try:quotas.check();raise AssertionError('Missing shared request limit')
    except SearchLimit as exc:assert str(exc)=='SOFT_REQUEST_LIMIT'
    calls=[]
    empty=dict(history=[],counts={},cuts=[],exit='NO_ECONOMIC_IMPROVEMENT',late=False)
    def swap(*args,**kwargs):calls.append(kwargs);return dict(empty)
    with patch.object(iter_candidate.reinsertion,'polish',lambda *a,**k:dict(empty)), \
         patch.object(iter_candidate.swap_economic,'polish',swap),patch.object(iter_candidate,'perf_counter',lambda:101):
        iter_candidate.polish(task,(task.orders[0],),0,start=100,deadline=104,iterative=False)
        iter_candidate.polish(task,(task.orders[0],),0,start=100,deadline=104,iterative=True)
    assert calls[0]['deadline']==103 and calls[0]['max_sweeps']==2
    assert calls[1]['deadline']==104 and calls[1]['max_sweeps']==8
    folder=root/'local_plan'
    if folder.exists():plan=read(folder/'plan.json')
    else:folder.mkdir();plan=stage_plan('probe',folder,None,dict(cpu=0,gpu=None,threads=1))
    assert len(plan['cells'])==66 and all(c['seconds']==4 for c in plan['cells'])
    assert {c['arm'] for c in plan['cells']}=={'CONTROL','ITER'}
    assert plan['limits']['total']==26_996_200
    output=dict(status='PASS',real_route_evaluations=0,checks=[
        'two versus eight strict accepted moves','stop after TIME with complete candidate retained',
        'stop after full scan without improvement','180k shared SWAP request cap',
        'two-second control and remaining-deadline ITER','66 paired post-LABELLED sources and budgets'])
    (root/'local_acceptance.json').write_text(json.dumps(output,indent=2),encoding='utf8')
    print(json.dumps(output))


if __name__=='__main__':main()
