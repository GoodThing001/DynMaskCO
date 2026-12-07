"""Artificial checks of the registered second-slot scheduling contrast."""
import ast
import datetime as dt
import importlib.util
import json
from pathlib import Path
import sys
from types import SimpleNamespace

ROOT=Path(__file__).resolve().parent
OLD=ROOT.parent/'economic_feedback_resume03_20261116/online'
sys.path.insert(0,str(ROOT/'candidate'))
import timing_engine
spec=importlib.util.spec_from_file_location('fixture',OLD/'check_local.py')
fixture=importlib.util.module_from_spec(spec)
spec.loader.exec_module(fixture)


def scenario(policy,times):
    now=fixture.Time()
    task=fixture.Task()
    cache=fixture.Cache()
    quota=SimpleNamespace(strict_cap=100,mode='alns')
    state={'calls':0}
    calls=[]
    clock=SimpleNamespace(start=0.,utc=dt.datetime.now(dt.timezone.utc),deadline=60.,
        events=[fixture.event(10.,0.)],rejected_late=0)
    def pipeline(task,routes,value,recipe,quota,cached,**kwargs):
        assert kwargs['state'] is state
        assert quota.mode=='economic'
        state['calls']+=1
        calls.append((kwargs['window_start'],kwargs['deadline']))
        quota.strict_cap=17
        now.t+=.1
        return dict(history=[fixture.event(value+1,now.t,'native')],late=False)
    schedule=timing_engine.Schedule(task,clock,pipeline,'FULL',quota,cache,'RESET_BOTH',
        evaluate=task.evaluate,state=state,policy=policy,now=now)
    best,current=fixture.State(90),fixture.State(92)
    for t in times:
        now.t=t
        best,current=schedule.boundary(best,current)
    assert quota.strict_cap==100 and quota.mode=='alns'
    assert cache.clears==len(calls)==state['calls']
    return schedule,calls,best,current,now


def main():
    checks={}
    expected={'SPLIT':[(29,30),(58,59)],'SINGLE':[(29,30)],
              'EARLY_SECOND':[(29,30),(30,31)],'LATE':[(58,59),(59,60)]}
    for policy,windows in expected.items():
        times=[begin+.05 for begin,end in windows]+[59.5]
        schedule,calls,best,current,now=scenario(policy,times)
        checks[policy+'_exact_windows_and_reset']=calls==windows and best is current
        checks[policy+'_shared_quota_cache_and_state']=len(schedule.records)==len(windows)
    schedule,calls,best,current,now=scenario('EARLY_SECOND',[31.])
    checks['missed_slots_retained_not_shifted']=not calls and len(schedule.records)==2 and all(r['status']=='MISSED_WINDOW' for r in schedule.records)
    schedule,calls,best,current,now=scenario('SINGLE',[29.05])
    checks['unused_window_returned_immediately']=abs(now.t-29.15)<1e-7
    schedule,calls,best,current,now=scenario('SPLIT',[29.05])
    schedule.close()
    checks['early_search_end_keeps_missing_call']=len(schedule.records)==2 and schedule.records[-1]['status']=='SEARCH_ENDED_BEFORE_WINDOW'
    def node(path,name):
        return ast.dump(next(n for n in ast.parse(path.read_text(encoding='utf-8')).body if isinstance(n,ast.FunctionDef) and n.name==name),include_attributes=False)
    checks['ALNS_loop_unchanged']=node(ROOT/'candidate/timing_engine.py','iterate_scheduled')==node(OLD/'timing_engine.py','iterate_scheduled')
    checks['feedback_unchanged']=(ROOT/'candidate/feedback.py').read_bytes()==(OLD/'feedback.py').read_bytes()
    result=dict(status='PASS' if all(checks.values()) else 'FAIL',checks=checks,
        real_route_evaluations=0,new_candidates=0,server_connections=0,numerical_submissions=0)
    (ROOT/'local_acceptance.json').write_text(json.dumps(result,indent=2)+'\n',encoding='utf-8')
    print(json.dumps(result,indent=2))
    assert all(checks.values())


if __name__=='__main__': main()
