"""Artificial acceptance for route-order relaxation and deadline accounting."""
import json
from pathlib import Path
import sys
from types import SimpleNamespace

HERE = Path(__file__).resolve().parent
ROOT = next(p for p in HERE.parents if (p/'C-VRP_Cold-chainVehicleRoutingProblem').is_dir())
REFERENCE = ROOT/'research/paper_preparation_20261023/bottleneck_plan/paired_route_repair_20261115'
sys.path.insert(0, str(REFERENCE))
import receiver_relax


class Clock:
    def __init__(self):
        self.time = 0

    def __call__(self):
        return self.time


class Task:
    def __init__(self, clock, *, cut=False, late=False, mismatch=False):
        self.clock, self.cut, self.late, self.mismatch = clock, cut, late, mismatch
        self.model = SimpleNamespace(price=100)
        self.ins = dict(distance=[[abs(a-b) for b in range(5)] for a in range(5)],
                        nodes=[[c,0,0,1,0,100,0] for c in range(5)])

    def route(self, route):
        if self.cut and tuple(route) == (2,1):
            self.clock.time = .6
        return SimpleNamespace(feasible=len(route)<=2,
                               net_benefit=50 if tuple(route)==(2,1) else 0)

    def evaluate(self, routes, audit=False):
        if self.late:
            self.clock.time = 3
        assert sorted(c for r in routes for c in r)==[1,2,3,4]
        value = sum(50 if r==(2,1) else 0 for r in routes)+int(self.mismatch)
        return dict(net_benefit_U=value, independently_audited=True)


def trial(**kwargs):
    clock = Clock()
    receiver_relax.perf_counter = clock
    result = receiver_relax.polish(Task(clock,**kwargs),((1,2),(3,4)),0,start=0,deadline=2)
    assert result['counts'].get('route_requests',0) <= 180000
    return result


def main():
    result = trial()
    assert result['history'][0]['gain_U']==50
    assert result['history'][0]['phase']=='ORDER'
    retained = trial(cut=True)
    assert retained['history'][0]['gain_U']==50
    assert retained['history'][0]['retained_after_cut']
    late = trial(late=True)
    assert not late['history'] and late['late']
    try:
        trial(mismatch=True)
    except ValueError as exc:
        assert 'audit mismatch' in str(exc)
    else:
        raise AssertionError('Independent audit mismatch accepted')
    clock = Clock()
    receiver_relax.perf_counter = clock
    expired = receiver_relax.polish(Task(clock),((1,2),(3,4)),0,start=0,deadline=0)
    assert not expired['history']
    assert expired['counts'].get('route_requests',0)==0
    report = dict(status='PASS',tests=['local economic improvement','coverage preservation',
        'complete witness retained on local cutoff','late audit rejection','audit disagreement rejection',
        'expired deadline no route requests'],real_route_evaluations=0)
    (HERE/'local_acceptance.json').write_text(json.dumps(report,indent=2),encoding='utf8')
    print(json.dumps(report))


if __name__=='__main__':
    main()
