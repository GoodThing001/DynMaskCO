"""No-data acceptance against the frozen strict evaluator on toy fixtures."""
import copy
from functools import lru_cache
import importlib.util
import json
import math
from pathlib import Path
import random
import sys
from unittest.mock import patch

HERE = Path(__file__).resolve().parent
ROOT = Path(json.loads((HERE/'plan.json').read_text())['frozen_root']) if (HERE/'plan.json').exists() else next(p for p in HERE.parents if (p/'C-VRP_Cold-chainVehicleRoutingProblem/scripts/project_paths.py').exists())
ADAPTERS = ROOT/'C-VRP_Cold-chainVehicleRoutingProblem/comparisons/static_coldchain/adapters'
sys.path.insert(0,str(ADAPTERS))
from publication_model_v1_strict import PublicationModel
from safe_long_filter import EPS, FeasibilityFilter
import filtered_long_tail_exchange as filtered

spec=importlib.util.spec_from_file_location('reference_long',HERE/'long_tail_exchange.py')
reference=importlib.util.module_from_spec(spec)
spec.loader.exec_module(reference)
CONFIG=json.loads((ROOT/'C-VRP_Cold-chainVehicleRoutingProblem/configs/static_delivery/publication_model_v1.json').read_text())


def model_for(points, demands, services, *, capacity=20000., horizon=5000., windows=None, depot_open=0.):
    """Artificial inputs for implementation acceptance, never research instances."""
    config=copy.deepcopy(CONFIG)
    config['routing']['capacity_kg']=capacity
    nodes=[[0,0.,0.,0.,depot_open,horizon,0.]]
    for i,(point,demand,service) in enumerate(zip(points,demands,services),1):
        ready,due=windows[i-1] if windows is not None else (0.,horizon)
        nodes.append([i,*point,demand,ready,due,service])
    distances=[[math.dist(a[1:3],b[1:3]) for b in nodes] for a in nodes]
    return PublicationModel(dict(nodes=nodes,distance=distances),config)


class ToyTask:
    def __init__(self,model):
        self.model=model
        self.ins=model.ins
        self.route=lru_cache(maxsize=30000)(model.route)
        self.audit_calls=0
    def evaluate(self,routes,*,audit=False):
        assert sorted(i for r in routes for i in r)==list(range(1,len(self.ins['nodes'])))
        scores=[self.route(r) for r in routes]
        assert all(score.feasible for score in scores)
        self.audit_calls+=int(audit)
        return dict(net_benefit_U=math.fsum(s.net_benefit for s in scores),independently_audited=audit)


def compare_all_cuts(model,routes):
    task=ToyTask(model)
    assert all(task.route(r).feasible for r in routes)
    bound=FeasibilityFilter(task)
    bound.prepare(routes)
    rejected={}
    checked=0
    for a in range(len(routes[0])+1):
        for b in range(len(routes[1])+1):
            candidate=reference.exchange(routes[0],routes[1],a,b)
            reason=bound.rejection(0,1,a,b)
            feasible=all(not route or model.route(route).feasible for route in candidate)
            assert not (reason and feasible),(reason,a,b,candidate)
            if reason:rejected[reason]=rejected.get(reason,0)+1
            checked+=1
    value=task.evaluate(routes)['net_benefit_U']
    original=reference.Search(task,1000.,lambda:0.)
    candidate=filtered.Search(task,1000.,lambda:0.)
    original.scan(routes,value)
    candidate.scan(routes,value)
    assert original.best==candidate.best
    assert original.counts['complete_candidates']==candidate.counts['complete_candidates']
    assert candidate.counts['route_requests']<=original.counts['route_requests']
    return dict(cuts=checked,rejected=rejected,reference_requests=original.counts['route_requests'],
                filtered_requests=candidate.counts['route_requests'])


def boundary_tests():
    for extra,expected in [(.5*EPS,None),(2*EPS,'CAPACITY')]:
        model=model_for([(0.,0.)]*2,[50.,50.+extra],[0.,0.],capacity=100.)
        bound=FeasibilityFilter(ToyTask(model));bound.prepare(((1,),(2,)))
        assert bound.rejection(0,1,0,1)==expected
        assert model.route((2,1)).feasible==(expected is None)
    base=model_for([(0.,0.)]*2,[1.,1.],[0.,0.])
    for epsilon,expected in [(.5*EPS,None),(2*EPS,'QUALITY_AGE')]:
        age=(1.-base.minimum+epsilon)/base.rate
        model=model_for([(0.,0.)]*2,[1.,1.],[age/2,age/2])
        bound=FeasibilityFilter(ToyTask(model));bound.prepare(((1,),(2,)))
        assert bound.rejection(0,1,0,1)==expected
        assert model.route((2,1)).feasible==(expected is None)
    for extra,expected in [(.5*EPS,None),(3*EPS,'DEPOT_DURATION')]:
        model=model_for([(0.,0.)]*2,[1.,1.],[10.,10.+extra],horizon=20.)
        bound=FeasibilityFilter(ToyTask(model));bound.prepare(((1,),(2,)))
        assert bound.rejection(0,1,0,1)==expected
        assert model.route((2,1)).feasible==(expected is None)
    # Exchanging complete routes, or producing an empty route, remains defined.
    model=model_for([(1.,0.),(2.,0.)],[1.,1.],[1.,1.])
    bound=FeasibilityFilter(ToyTask(model));bound.prepare(((1,),(2,)))
    assert bound.rejection(0,1,0,0) is None
    assert bound.rejection(0,1,1,1) is None
    assert bound.rejection(0,1,0,1) is None
    return 9


def retention_test():
    points=[(1. if i%2 else 50.,0.) for i in range(1,17)]
    model=model_for(points,[100.]*16,[1.]*16)
    routes=(tuple(range(1,9)),tuple(range(9,17)))
    results=[]
    for module in (reference,filtered):
        task=ToyTask(model);value=task.evaluate(routes)['net_benefit_U']
        class StopAfterBest(module.Search):
            def check(self):
                if self.best is not None:raise module.SearchCut('TEST_CUT')
                super().check()
        with patch.object(module,'Search',StopAfterBest):
            result=module.polish(task,routes,value,start=0.,deadline=100.,now=lambda:0.)
        assert len(result['history'])==1 and result['history'][0]['retained_after_cut']
        assert result['cuts'][0]['retained_candidates']==1 and task.audit_calls==1
        results.append(result['history'])
    assert results[0]==results[1]
    # A completed candidate audited after the deadline must remain unselected.
    task=ToyTask(model);value=task.evaluate(routes)['net_benefit_U'];clock=[0.]
    original_evaluate=task.evaluate
    def late_evaluate(routes,*,audit=False):
        result=original_evaluate(routes,audit=audit)
        if audit:clock[0]=1.1
        return result
    task.evaluate=late_evaluate
    result=filtered.polish(task,routes,value,start=0.,deadline=1.,now=lambda:clock[0])
    assert result['late'] and result['exit']=='LATE_AUDIT' and not result['history']


def window_boundary_tests():
    # Waiting at customer 1 fixes the next arrival at 50; only the strict
    # customer's due+EPS acceptance boundary changes between the two cases.
    for extra,expected in [(.5*EPS,None),(2*EPS,'TIME_WINDOW')]:
        model=model_for([(0.,0.)]*2,[1.,1.],[10.,0.],horizon=100.,
                        windows=[(40.,50.),(0.,50.-extra)])
        assert model.route((1,)).feasible and model.route((2,)).feasible
        bound=FeasibilityFilter(ToyTask(model));bound.prepare(((1,),(2,)))
        assert bound.rejection(0,1,1,0)==expected
        assert model.route((1,2)).feasible==(expected is None)
    # A valid latest departure avoids a long quality-age wait. The time-window
    # filter checks existence, not the feasibility of its earliest-departure bound.
    model=model_for([(0.,0.)]*2,[1.,1.],[10.,10.],horizon=2000.,
                    windows=[(1500.,1550.),(1520.,1580.)])
    bound=FeasibilityFilter(ToyTask(model));bound.prepare(((1,),(2,)))
    assert model.route((1,2)).feasible
    assert bound.rejection(0,1,1,0) is None
    # The strict evaluator permits departure at depot_open-EPS. Customer due
    # slightly before depot opening must survive the prefilter's window bound.
    model=model_for([(0.,0.)]*2,[1.,1.],[0.,0.],horizon=100.,depot_open=10.,
                    windows=[(0.,10.-.5*EPS)]*2)
    bound=FeasibilityFilter(ToyTask(model));bound.prepare(((1,),(2,)))
    assert model.route((1,2)).feasible
    assert bound.rejection(0,1,1,0) is None
    # Empty prefix, suffix and resulting route use the depot endpoint directly.
    for a,b in ((0,0),(1,1),(0,1),(1,0)):
        assert bound.rejection(0,1,a,b) is None
    return 8


def main():
    routes=(tuple(range(1,9)),tuple(range(9,17)))
    cases={
        'capacity':model_for([(1.,0.)]*16,[100.]*16,[1.]*16,capacity=800.),
        'quality':model_for([(0.,0.)]*16,[100.]*16,[100.]*16),
        'depot':model_for([(1.,0.)]*8+[(4.,0.)]*8,[100.]*16,[1.]*16,horizon=20.),
        'time_window_waiting':model_for([(0.,0.)]*16,[100.]*16,[1.]*16,horizon=100.,
                                       windows=[(0.,30.)]*8+[(40.,70.)]*8),
    }
    results={name:compare_all_cuts(model,routes) for name,model in cases.items()}
    assert results['capacity']['rejected'].get('CAPACITY',0)>0
    assert results['quality']['rejected'].get('QUALITY_AGE',0)>0
    assert results['depot']['rejected'].get('DEPOT_DURATION',0)>0
    assert results['time_window_waiting']['rejected'].get('TIME_WINDOW',0)>0
    rng=random.Random(20261117)
    for index in range(20):
        points=[(rng.uniform(0,5),rng.uniform(0,5)) for _ in range(16)]
        demands=[rng.uniform(80,120) for _ in range(16)]
        capacity=max(sum(demands[:8]),sum(demands[8:]))+.001
        model=model_for(points,demands,[rng.uniform(50,80) for _ in range(16)],capacity=capacity,horizon=1500.)
        results['varied_'+str(index)]=compare_all_cuts(model,routes)
    for index in range(12):
        model=model_for([(rng.uniform(0,1),rng.uniform(0,1)) for _ in range(16)],
                        [1.]*16,[rng.uniform(.5,1.5) for _ in range(16)],horizon=100.,
                        windows=[(0.,30.)]*8+[(40.,70.)]*8)
        results['window_varied_'+str(index)]=compare_all_cuts(model,routes)
    model=model_for([(0.,0.)]*100,[1.]*100,[.1]*100,horizon=100.,
                    windows=[(0.,30.)]*50+[(40.,70.)]*50)
    results['window_100_customers']=compare_all_cuts(model,(tuple(range(1,51)),tuple(range(51,101))))
    assert results['window_100_customers']['rejected'].get('TIME_WINDOW',0)>0
    boundary_count=boundary_tests()
    window_boundary_count=window_boundary_tests()
    retention_test()
    record=dict(status='PASS',real_data_loaded=False,real_route_evaluations=0,
        toy_fixture_cases=len(results),toy_cut_checks=sum(r['cuts'] for r in results.values()),
        false_rejections=0,exhaustive_best_equal=True,feasible_candidate_counts_equal=True,
        boundary_checks=boundary_count,window_boundary_checks=window_boundary_count,
        early_cut_retention=True,late_audit_excluded=True,
        results=results)
    (HERE/'filter_acceptance.json').write_text(json.dumps(record,indent=2),encoding='utf-8')
    print(json.dumps(record))


if __name__=='__main__':main()
