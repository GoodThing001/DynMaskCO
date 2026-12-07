"""Artificial checks of the long-component reservation for reinsertion."""
from collections import Counter
from copy import deepcopy
import importlib.util
import json
from pathlib import Path
import sys
from types import ModuleType, SimpleNamespace
from unittest.mock import patch

ROOT=Path(__file__).resolve().parent
OLD=ROOT.parent.parent/'second_slot_20261116/online/timing_pipeline.py'


class Clock:
    def __init__(self): self.t=0.0
    def __call__(self): return self.t


def load(path,name):
    spec=importlib.util.spec_from_file_location(name,path)
    module=importlib.util.module_from_spec(spec)
    spec.loader.exec_module(module)
    return module


def scenario(path,recipe,*,state=None,entered=0.,late=False):
    clock=Clock();clock.t=entered
    observed=[]
    mods={name:ModuleType(name) for name in ('candidate','long_tail_exchange','native_screen','native_tail','reinsertion')}
    class Search:
        def __init__(self,*args,**kwargs):self.counts=Counter()
    mods['candidate'].MoveSearch=Search
    mods['long_tail_exchange'].Search=Search
    mods['reinsertion'].CompleteSearch=Search
    mods['native_tail'].PREFIX_CAP=500_000
    mods['native_tail'].STRICT_LIMIT=400_000
    quota=SimpleNamespace(operations=Counter(),strict_cap=999)
    def native(task,routes,value,mode,q,cached,*,start,deadline):
        observed.append(('native',clock.t,deadline))
        q.operations['strict_requests']+=5;q.strict_cap=7
        clock.t=min(deadline,clock.t+.2)
        return dict(history=[],native={'native_prefixes':2})
    mods['native_screen'].native_polish=native
    def component(name,owner,cls):
        def run(task,routes,value,*args,start,deadline,now,**kwargs):
            observed.append((name,clock.t,deadline))
            search=getattr(mods[owner],cls)()
            hist=[]
            if now()<deadline-.1-1e-9:
                search.counts['route_requests']+=1
                clock.t=max(clock.t,deadline-.1) if name=='long' else min(deadline-.1,clock.t+.1)
                if name=='rr':
                    hist=[dict(routes=routes,score={'independently_audited':True,'net_benefit_U':value+3},elapsed_s=(deadline+.01 if late else clock.t)-start)]
            return dict(history=hist,counts=dict(search.counts),exit='TIME' if not hist else 'ACCEPTED')
        return run
    mods['long_tail_exchange'].polish=component('long','long_tail_exchange','Search')
    mods['reinsertion'].polish=component('rr','reinsertion','CompleteSearch')
    mods['candidate'].polish=component('swap','candidate','MoveSearch')
    with patch.dict(sys.modules,mods):
        module=load(path,'pipeline_under_test')
        result=module.run(None,((1,2),),10,recipe,quota,None,start=0,window_start=0,deadline=1.,state=state,now=clock)
    assert quota.strict_cap==999
    assert mods['long_tail_exchange'].Search is Search and mods['reinsertion'].CompleteSearch is Search
    return result,observed


def strip_record_metadata(result):
    result=deepcopy(result)
    for record in result['records']:record.pop('component_deadline_s',None)
    return result


def main():
    path=ROOT/'timing_pipeline.py'
    checks={}
    full,full_trace=scenario(path,'FULL')
    old,old_trace=scenario(OLD,'FULL')
    checks['full_behavior_unchanged']=strip_record_metadata(full)==old and full_trace==old_trace
    core,core_trace=scenario(path,'CORE')
    old_core,old_core_trace=scenario(OLD,'CORE')
    checks['core_behavior_unchanged']=strip_record_metadata(core)==old_core and core_trace==old_core_trace
    reserved,trace=scenario(path,'RR_RESERVE')
    checks['same_components_and_order']=[r['component'] for r in reserved['records']]==['native','long','rr','swap']
    checks['long_only_subdeadline']=[(c,d) for c,t,d in trace]==[('native',1.),('long',.7),('rr',1.),('swap',1.)]
    records={r['component']:r for r in reserved['records']}
    checks['registered_component_deadlines']=all(r['component_deadline_s']==(.7 if c=='long' else 1.) for c,r in records.items())
    checks['reinsertion_immediately_receives_time']=abs(records['rr']['started_s']-records['long']['finished_s'])<1e-9 and records['rr']['counts']['route_requests']==1
    checks['full_tail_has_no_search_time']=next(r for r in full['records'] if r['component']=='rr')['counts']['route_requests']==0
    checks['global_audited_endpoint']=reserved['finished_s']<=1. and all(h['elapsed_s']<=1. and h['score']['independently_audited'] for h in reserved['history'])
    state=dict(native_prefixes=499998,native_strict=399995,long_requests=179999,rr_requests=179999,swap_requests=179999,calls=3)
    shared,_=scenario(path,'RR_RESERVE',state=state)
    again,_=scenario(path,'RR_RESERVE',state=state)
    checks['shared_request_caps_preserved']=shared['state']==dict(native_prefixes=500000,native_strict=400000,long_requests=180000,rr_requests=180000,swap_requests=180000,calls=4) and all(r['status']=='SKIPPED_SHARED_BUDGET' for r in again['records']) and state['calls']==5
    ended,ended_trace=scenario(path,'RR_RESERVE',entered=1.)
    checks['expired_global_window_skips_all']=not ended_trace and all(r['status']=='SKIPPED_DEADLINE' for r in ended['records'])
    try:
        scenario(path,'RR_RESERVE',late=True)
        checks['late_incumbent_rejected']=False
    except ValueError:
        checks['late_incumbent_rejected']=True
    result=dict(status='PASS' if all(checks.values()) else 'FAIL',checks=checks,real_route_evaluations=0,server_connections=0,numerical_submissions=0)
    print(json.dumps(result,indent=2))
    assert all(checks.values()),checks


if __name__=='__main__':main()
