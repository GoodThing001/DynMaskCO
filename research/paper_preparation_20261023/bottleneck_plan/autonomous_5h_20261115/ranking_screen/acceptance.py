"""Artificial checks for candidate-pool ranking and strict economic acceptance."""
import ast
import json
from pathlib import Path
from types import SimpleNamespace

from ejection import SearchLimit
from swap_economic import MoveSearch,polish
from stage_plan import stage_plan,read


class Task:
    def __init__(self):
        self.ins=dict(distance=[[10.0 if i==0 or j==0 else 1.0 for j in range(5)] for i in range(5)])
        self.ins['distance'][0][0]=0
        self.ins['distance'][1][3]=20
        self.ins['distance'][2][4]=20
        self.ins['distance'][1][4]=6
        self.ins['distance'][2][3]=6
        self.calls=[]
        self.scores={(3,2):40,(1,4):60}
        self.clock=0
        self.audit_late=False

    def route(self,r):
        self.calls.append(tuple(r))
        return SimpleNamespace(feasible=len(r)<=2,net_benefit=self.scores.get(tuple(r),0))

    def evaluate(self,routes,audit=False):
        if self.audit_late:self.clock=3
        return dict(net_benefit_U=sum(self.scores.get(tuple(r),0) for r in routes),independently_audited=True)


def main():
    root=Path(__file__).parent
    for path in root.glob('*.py'):
        ast.parse(path.read_text(encoding='utf8'))
    before=((1,2),(3,4))
    traces=[]
    for priority in ('economic','distance'):
        task=Task()
        search=MoveSearch(task,2,lambda:0,priority)
        search.offer(before,0,(0,0),0,1,(1,3),(2,4),50,50,'SWAP_STAR',(2,3))
        search.offer(before,0,(0,0),0,1,(1,4),(2,3),10,10,'SWAP_STAR',(2,4))
        search.offer(before,0,(0,0),0,1,(),(1,2,3,4),0,-10,'RELOCATE',(1,))
        ranking=search.ranking()
        assert ranking['selection_regret_U']==80 and ranking['ranking_reversal']
        assert ranking['positive_candidates']==2
        assert search.best[5]==(100 if priority=='economic' else 20)
        assert search.best[6]<0
        search.counts['route_requests']=180000
        try:
            search.score((1,))
            raise AssertionError('Missing request cutoff')
        except SearchLimit:
            assert search.ranking()['selection_regret_U']==80
        task=Task()
        search=MoveSearch(task,2,lambda:0,priority)
        search.scan(before,0)
        traces.append((task.calls,search.ranking()))
        task=Task()
        task.audit_late=True
        result=polish(task,before,0,start=0,deadline=2,now=lambda:task.clock,priority=priority)
        assert result['late'] and not result['history']
    assert traces[0]==traces[1]
    folder=root/'local_plan'
    if folder.exists():plan=read(folder/'plan.json')
    else:
        folder.mkdir()
        plan=stage_plan('probe',folder,None,dict(cpu=0,gpu=None,threads=1))
    assert len(plan['cells'])==66
    assert {c['arm'] for c in plan['cells']}=={'ECONOMIC','DISTANCE'}
    assert all(0<=c['seconds']<=2 for c in plan['cells'])
    assert plan['limits']['total']==13_288_000
    output=dict(status='PASS',real_route_evaluations=0,checks=[
        'shared candidate visitation and two champions on the first sweep',
        'strict positive-U filter independent of ranking','negative distance gain remains eligible',
        'known 80 U ranking regret and strict reversal','cutoff retains champions',
        'late audits excluded','66 original-endpoint bindings and request pools'])
    (root/'local_acceptance.json').write_text(json.dumps(output,indent=2),encoding='utf8')
    print(json.dumps(output))


if __name__=='__main__':main()
