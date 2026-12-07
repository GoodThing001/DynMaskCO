"""Artificial checks of gain-scaled, capped first-injection reheating."""
import copy
import datetime as dt
import importlib.util
import json
import math
from pathlib import Path
import sys
from types import SimpleNamespace
import numpy as np

HERE=Path(__file__).resolve().parent
BASE=HERE.parent.parent
OLD=BASE/'autonomous_5h_20261116/online'
sys.path.insert(0,str(OLD))
sys.path.insert(0,str(HERE))
import timing_engine
spec=importlib.util.spec_from_file_location('artificial_fixture',BASE/'economic_feedback_resume03_20261116/online/check_local.py')
fixture=importlib.util.module_from_spec(spec);spec.loader.exec_module(fixture)
from alns import ALNS
from alns.Statistics import Statistics
from alns.Result import Result
from alns.accept import SimulatedAnnealing
from alns.select import RouletteWheel


def scenario(intervention, first_gain=True, missed_first=False, use_original=False, end_early=False, gain_U=10., temperature=.02):
    now=fixture.Time()
    task=fixture.Task();cache=fixture.Cache()
    quota=SimpleNamespace(strict_cap=100,mode='alns')
    clock=SimpleNamespace(start=0.,utc=dt.datetime.now(dt.timezone.utc),deadline=60.,
        events=[fixture.event(10.,0.)],rejected_late=0)
    pipeline_calls=[]
    def pipeline(task,routes,value,recipe,quota,cached,**kwargs):
        pipeline_calls.append((kwargs['window_start'],kwargs['deadline']))
        now.t+=.1
        gain=first_gain or kwargs['window_start']==58
        return dict(history=[fixture.event(value+gain_U,now.t,'native')] if gain else [],late=False)
    schedule=timing_engine.Schedule(task,clock,pipeline,'FULL',quota,cache,'RESET_BOTH',
        evaluate=task.evaluate,state={},policy='SPLIT',intervention=intervention,now=now)
    engine=ALNS(np.random.default_rng(718))
    selector=RouletteWheel([25,5,1,0],.8,1,1)
    accept=SimulatedAnnealing(temperature,.01,.98)
    calls=[];times=iter((10.,) if end_early else ((58.1,60.1) if missed_first else (29.1,58.1,60.1)))
    def destroy(state,rng):
        calls.append(('destroy',id(rng)));now.t=next(times);return state
    def repair(state,rng):calls.append(('repair',id(rng)));return state
    engine.add_destroy_operator(destroy);engine.add_repair_operator(repair)
    evaluated=[];old_eval=engine._eval_cand
    def evaluate(acceptor,best,current,candidate,**kwargs):
        evaluated.append(dict(accept_id=id(acceptor),temperature=acceptor._temperature,
            end=acceptor.end_temperature,step=acceptor.step,method=acceptor.method))
        calls.append(('evaluate',id(engine._rng)))
        return old_eval(acceptor,best,current,candidate,**kwargs)
    engine._eval_cand=evaluate
    before_boundary=[];after_boundary=[];old_boundary=schedule.boundary
    def boundary(best,current):
        before_boundary.append(copy.deepcopy(engine._rng.bit_generator.state))
        result=old_boundary(best,current)
        after_boundary.append(copy.deepcopy(engine._rng.bit_generator.state))
        return result
    schedule.boundary=boundary
    def stop(rng,best,current):calls.append(('stop',id(rng)));return now.t>=(10 if end_early else 60)
    function=timing_engine.iterate_scheduled
    if use_original:
        sp=importlib.util.spec_from_file_location('original_timing_engine',OLD/'timing_engine.py')
        original=importlib.util.module_from_spec(sp);sp.loader.exec_module(original)
        function=original.iterate_scheduled
    result=function(engine,fixture.State(90),selector,accept,stop,schedule=schedule,
        statistics_type=Statistics,result_type=Result)
    assert before_boundary==after_boundary
    assert len({id(selector)})==1
    assert len({r[1] for r in calls})==1
    return dict(records=schedule.records,evaluated=evaluated,calls=[c[0] for c in calls],
        final=result.best_state.objective(),rng=copy.deepcopy(engine._rng.bit_generator.state),
        destroy=selector.destroy_weights.tolist(),repair=selector.repair_weights.tolist(),
        pipeline_calls=pipeline_calls)



def comparable(result):
    result=copy.deepcopy(result)
    for row in result['evaluated']:row.pop('accept_id',None)
    for record in result['records']:
        continuation=record['continuation']
        for key in ('process_time_before_s','process_time_after_s','base_reset_temperature','target_temperature','economic_gain_U','acceptance_probability_scale'):
            continuation.pop(key,None)
    return result


def main():
    checks={}
    for mode in ('STANDARD','REHEAT'):
        actual=scenario(mode)
        old=scenario(mode,use_original=True)
        checks[mode+'_unchanged']=comparable(actual)==comparable(old)
        checks[mode+'_new_fields_null']=all(all(r['continuation'][k] is None for k in ('base_reset_temperature','target_temperature','economic_gain_U','acceptance_probability_scale')) for r in actual['records'])
    small=scenario('GAIN_REHEAT',gain_U=.1)
    first=small['records'][0]['continuation']
    checks['small_gain_scaled_temperature']=math.isclose(first['after_temperature'],.1/math.log(2),abs_tol=1e-12)
    checks['scale_probability_half_when_not_clipped']=math.isclose(math.exp(-.1/first['after_temperature']),.5,abs_tol=1e-12)
    large=scenario('GAIN_REHEAT',gain_U=10.)
    first_large=large['records'][0]['continuation']
    checks['large_gain_capped_by_original_reheat']=first_large['after_temperature']==1.6
    high=scenario('GAIN_REHEAT',gain_U=.1,temperature=10.)
    first_high=high['records'][0]['continuation']
    checks['never_lowers_existing_temperature']=first_high['after_temperature']==first_high['before_temperature']==9.8
    for name,result in [('small',small),('large',large),('high',high)]:
        records=result['records'];first=records[0]['continuation'];second=records[1]['continuation']
        checks[name+'_only_first_injection_reheated']=[r['continuation']['reheated'] for r in records]==[True,False]
        checks[name+'_formula_and_telemetry']=(math.isclose(first['target_temperature'],max(first['before_temperature'],min(max(1.,.02*(100.-records[0]['feedback']['candidate_U'])),records[0]['gain_U']/math.log(2.))),abs_tol=1e-12) and first['base_reset_temperature']==max(1.,.02*(100.-records[0]['feedback']['candidate_U'])) and first['economic_gain_U']==records[0]['gain_U'] and first['acceptance_probability_scale']==.5)
        checks[name+'_second_temperature_unchanged']=second['after_temperature']==second['before_temperature']==second['target_temperature']
        checks[name+'_same_rng_and_roulette']=all(result[k]==scenario('STANDARD',gain_U=(.1 if name!='large' else 10.),temperature=(10. if name=='high' else .02))[k] for k in ('rng','destroy','repair','calls','final'))
    empty=scenario('GAIN_REHEAT',first_gain=False)
    checks['no_first_injection_no_reheat']=not any(r['continuation']['reheated'] for r in empty['records']) and empty['records'][1]['feedback']['injected']
    missed=scenario('GAIN_REHEAT',missed_first=True)
    checks['missed_first_never_reheated']=not any(r['continuation']['reheated'] for r in missed['records'])
    ended=scenario('GAIN_REHEAT',end_early=True)
    checks['early_stop_complete_telemetry']=all(r['status']=='SEARCH_ENDED_BEFORE_WINDOW' and not r['continuation']['reheated'] and r['continuation']['target_temperature']==r['continuation']['before_temperature'] for r in ended['records'])
    checks['acceptance_parameters_preserved']=all((x['end'],x['step'],x['method'])==(.01,.98,'exponential') for x in small['evaluated'])
    checks['fixed_split_windows']=timing_engine.WINDOWS=={'SPLIT':((29,30),(58,59))}
    result=dict(status='PASS' if all(checks.values()) else 'FAIL',checks=checks,real_route_evaluations=0,server_connections=0,numerical_submissions=0)
    print(json.dumps(result,indent=2));assert all(checks.values()),checks


if __name__=='__main__':main()
