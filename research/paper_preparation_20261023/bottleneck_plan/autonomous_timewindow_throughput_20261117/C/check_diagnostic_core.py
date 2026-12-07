"""No-data fixed-list equivalence, deadline, and rejection checks."""
import copy
import importlib.util
import json
from pathlib import Path
import sys
from time import perf_counter

HERE=Path(__file__).resolve().parent


def main():
    sys.path.insert(0,str(HERE))
    fixture=HERE/'check_filter.py'
    spec=importlib.util.spec_from_file_location('filter_fixtures',fixture)
    fixtures=importlib.util.module_from_spec(spec);spec.loader.exec_module(fixtures)
    from diagnostic_core import benchmark,verify_passes
    orders=['REFERENCE','FILTER','FILTER','REFERENCE','REFERENCE','FILTER']
    routes=(tuple(range(1,9)),tuple(range(9,17)))
    cases=[fixtures.model_for([(1.,0.)]*16,[100.]*16,[1.]*16,capacity=800.),
           fixtures.model_for([(0.,0.)]*16,[100.]*16,[100.]*16),
           fixtures.model_for([(1.,0.)]*8+[(4.,0.)]*8,[100.]*16,[1.]*16,horizon=20.)]
    records=[]
    for model in cases:
        task=fixtures.ToyTask(model);value=task.evaluate(routes)['net_benefit_U']
        result=benchmark(task,routes,value,cached=task.route,orders=orders,deadline=perf_counter()+15,cpu=perf_counter)
        assert result['verification']['status']=='PASS' and len(result['passes'])==6
        assert len(result['moves'])==79
        assert sum(sum(p['rejections'].values()) for p in result['passes'])>0
        for reference,filtered in [(result['passes'][0],result['passes'][1]),(result['passes'][3],result['passes'][2]),(result['passes'][4],result['passes'][5])]:
            assert filtered['oracle_requests']<reference['oracle_requests']
        records.append(dict(moves=len(result['moves']),false_prunes=0))
    modified=copy.deepcopy(result['passes']);modified[1]['verdicts']=modified[1]['verdicts'][:-1]
    try:verify_passes(result['moves'],modified,deadline=perf_counter()+5)
    except ValueError as exc:assert 'Partial' in str(exc)
    else:raise AssertionError('Partial pass accepted')
    task=fixtures.ToyTask(fixtures.model_for([(1.,0.)]*4,[1.]*4,[0.]*4))
    small=((1,2),(3,4));value=task.evaluate(small)['net_benefit_U']
    empty=benchmark(task,small,value,cached=task.route,orders=orders,deadline=perf_counter()+5,cpu=perf_counter)
    assert empty['empty_domain'] and not empty['moves']
    assert all(p['cpu_ratio']==1 and p['oracle_saving']==0 and not p['faster'] for p in empty['pair_metrics'])
    try:benchmark(task,small,value,cached=task.route,orders=orders,deadline=perf_counter()-1)
    except TimeoutError:pass
    else:raise AssertionError('Expired budget accepted')
    task=fixtures.ToyTask(fixtures.model_for([(1.,0.)]*16,[1.]*16,[0.]*16))
    value=task.evaluate(routes)['net_benefit_U']
    class Unsafe:
        def __init__(self,task):pass
        def prepare(self,routes):pass
        def rejection(self,*args):return 'INVALID_FILTER'
    try:benchmark(task,routes,value,cached=task.route,orders=orders,deadline=perf_counter()+5,filter_type=Unsafe,cpu=perf_counter)
    except ValueError as exc:assert 'strictly feasible' in str(exc)
    else:raise AssertionError('False prune accepted')
    report=dict(status='PASS',real_route_evaluations=0,scenarios=records,
        partial_rejected=True,false_prune_rejected=True,expired_budget_rejected=True,
        empty_domain_retained=True,cold_cache_each_pass=True,fixture_timing_clock='perf_counter; numerical worker uses process_time')
    (HERE/'diagnostic_core_acceptance.json').write_text(json.dumps(report,indent=2),encoding='utf-8')
    print(json.dumps(report))


if __name__=='__main__':main()
