"""Artificial-state checks of the single first-injection reheating contrast."""
import copy
import datetime as dt
import importlib.util
import json
from pathlib import Path
import sys
from types import SimpleNamespace
import numpy as np

HERE=Path(__file__).resolve().parent
BASE=HERE.parent.parent
OLD=BASE/'second_slot_20261116/online'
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


def scenario(intervention, first_gain=True, missed_first=False, use_original=False, end_early=False):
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
        return dict(history=[fixture.event(value+10,now.t,'native')] if gain else [],late=False)
    schedule=timing_engine.Schedule(task,clock,pipeline,'FULL',quota,cache,'RESET_BOTH',
        evaluate=task.evaluate,state={},policy='SPLIT',intervention=intervention,now=now)
    engine=ALNS(np.random.default_rng(718))
    selector=RouletteWheel([25,5,1,0],.8,1,1)
    accept=SimulatedAnnealing(.02,.01,.98)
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


def main():
    checks={}
    standard=scenario('STANDARD');original=scenario('STANDARD',use_original=True)
    checks['standard_operator_order_and_state_unchanged']=all(standard[k]==original[k] for k in
        ('calls','final','rng','destroy','repair','pipeline_calls'))
    checks['standard_accept_object_retained']=len({x['accept_id'] for x in standard['evaluated']})==1
    heated=scenario('REHEAT')
    records=heated['records'];temps=[r['continuation'] for r in records]
    checks['only_first_successful_injection_reheated']=[r['reheated'] for r in temps]==[True,False]
    checks['registered_initial_formula']=temps[0]['after_temperature']==1.6
    checks['temperature_decay_and_parameters_preserved']=(heated['evaluated'][1]['temperature']==1.6
        and abs(heated['evaluated'][2]['temperature']-1.6*.98)<1e-12
        and all((x['end'],x['step'],x['method'])==(.01,.98,'exponential') for x in heated['evaluated']))
    checks['rng_and_roulette_unchanged']=all(heated[k]==standard[k] for k in ('rng','destroy','repair','calls','final'))
    checks['new_accept_object_only_after_first_call']=(heated['evaluated'][0]['accept_id']!=heated['evaluated'][1]['accept_id']==heated['evaluated'][2]['accept_id'])
    empty=scenario('REHEAT',first_gain=False)
    checks['no_first_gain_no_reheat_even_if_second_positive']=not any(r['continuation']['reheated'] for r in empty['records']) and empty['records'][1]['feedback']['injected']
    missed=scenario('REHEAT',missed_first=True)
    checks['missed_first_never_reheated']=not any(r['continuation']['reheated'] for r in missed['records'])
    ended=scenario('REHEAT',end_early=True)
    checks['early_stop_retains_complete_telemetry']=all(r['status']=='SEARCH_ENDED_BEFORE_WINDOW' and not r['continuation']['reheated'] for r in ended['records'])
    checks['both_modes_same_telemetry_schema']=all(set(a['continuation'])==set(b['continuation']) for a,b in zip(standard['records'],records))
    checks['completed_iteration_count']=[r['completed_iterations'] for r in temps]==[1,2]
    checks['cpu_and_weight_snapshots']=all(r['process_time_after_s']>=r['process_time_before_s']
        and r['destroy_weights_before']==r['destroy_weights_after']
        and r['repair_weights_before']==r['repair_weights_after'] for r in temps)
    checks['fixed_split_windows']=timing_engine.WINDOWS=={'SPLIT':((29,30),(58,59))}
    result=dict(status='PASS' if all(checks.values()) else 'FAIL',checks=checks,
        real_route_evaluations=0,server_connections=0,numerical_submissions=0)
    (HERE/'continuation_acceptance.json').write_text(json.dumps(result,indent=2)+'\n',encoding='utf-8')
    print(json.dumps(result,indent=2));assert all(checks.values())

if __name__=='__main__':main()
