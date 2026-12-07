"""Artificial clock and static matrix/accounting acceptance."""
import ast
import csv
import datetime as dt
import importlib
import json
from pathlib import Path
import sys
from types import SimpleNamespace
from unittest.mock import patch
import pilot_worker
from stage_plan import stage_plan

HERE=Path(__file__).resolve().parent


def main():
    for p in HERE.glob('*.py'):ast.parse(p.read_text(encoding='utf-8-sig'))
    fake_tail=SimpleNamespace()
    calls=[]
    def native(task,routes,value,mode,quota,cached,*,start,deadline):
        calls.append(('native',mode))
        return dict(history=[],gain_U=0,late=False)
    def pipeline(task,routes,value,*,start,deadline,iterative):
        calls.append(('pipeline',start,deadline,iterative))
        return dict(history=[dict(routes=routes,score=dict(net_benefit_U=value+1,independently_audited=True),elapsed_s=1.2,gain_U=1)],late=False)
    fake=dict(native_screen=SimpleNamespace(native_polish=native),iter_candidate=SimpleNamespace(polish=pipeline),xtw_adapter=SimpleNamespace(install=lambda p:None),tail_kernel=fake_tail)
    with patch.dict(sys.modules,fake),patch.object(pilot_worker,'configure_runtime',lambda p:None):
        module=importlib.import_module('ejection_worker')
        module.configure_runtime(dict(cell_limits=dict(EJECTION={},ALNS={},E0={})))
        for arm in ('EJECTION','E0'):
            quota=SimpleNamespace(operations=dict(strict_requests=3000))
            result=fake_tail.polish(None,((1,2),),10,arm,quota,None,start=155,deadline=160)
            assert quota.strict_cap==803000 and result['gain_U']==1
            assert calls[-1]==('pipeline',155,160,False)
        assert calls.count(('native','LABELLED'))==1
        now=[100.4];holder={};search_args=[]
        class Clock:
            def __init__(self,task,seconds):
                self.task=task;self.events=[];self.failure=None;self.rejected_late=0
            def finish(self,*a,**k):return dict(seconds=self.seconds,deadline=self.deadline,history=self.events)
        def alns(task,**kwargs):
            search_args.append(kwargs);now[0]=155.01;return dict(iterations=1)
        search=SimpleNamespace(alns_search=alns)
        def classical(task,method,**kwargs):
            assert kwargs['seconds']==55 and kwargs['iterations']==1000000
            clock=timed.SearchClock(task,55)
            clock.events=[dict(routes=((1,2),),score=dict(net_benefit_U=10,independently_audited=True),elapsed_s=54.9,iteration=1)]
            search.alns_search(task,**kwargs)
            return clock.finish('alns',1)
        timed=SimpleNamespace(SearchClock=Clock,classical_search=classical)
        quota=SimpleNamespace(snapshot=lambda:{},phase='core')
        bridge=SimpleNamespace(operations=dict(strict_requests=3000))
        original_append=pilot_worker.append_tail
        def append(*args,**kw):return original_append(*args,**kw,now=lambda:now[0])
        with patch.object(module.time,'perf_counter',lambda:now[0]),patch.object(pilot_worker,'append_tail',append):
            result=module.classical_tail(None,dict(search_seed=14000),quota,bridge,None,SimpleNamespace(progress=lambda *a,**k:None),holder,timed=timed,search=search,polish=fake_tail.polish,origin=100.,origin_utc=dt.datetime(2026,11,15,tzinfo=dt.timezone.utc))
        assert abs(search_args[0]['seconds']-54.6)<1e-9
        assert result['seconds']==60 and result['deadline']==160
        assert result['history'][-1]['elapsed_s']==56.2 and quota.phase=='closing'
    budget=json.loads((HERE/'budget_request.json').read_text())
    for phase,count,seeds in [('dev',44,{14000,14001}),('confirm',60,{14100,14101})]:
        folder=HERE/f'local_{phase}_plan';folder.mkdir()
        plan=stage_plan(phase,folder,0,dict(cpu=0,gpu=None if phase=='dev' else 1,threads=1))
        assert len(plan['cells'])==count and {c['block_seed'] for c in plan['cells']}==seeds
        assert all(c['seconds']==60 for c in plan['cells'])
        assert bool(plan['checkpoints'])==(phase=='confirm')
        scope=json.loads((folder/'scope.json').read_text())
        assert bool(scope['artifacts'])==(phase=='confirm')
        assert plan['cell_limits']['EJECTION']['forward_attempts']==0
        assert plan['limits']['forward_attempts']==(0 if phase=='dev' else 300002)
        stage=budget['stages'][phase]
        assert stage['worker_s']==count*68+240+180 and stage['shell_s']==stage['worker_s']+60
        for name in ('iter_candidate.py','swap_economic.py','reinsertion.py'):
            assert (folder/name).read_bytes()==(HERE/name).read_bytes()==(HERE.parent/'alns_tail_screen'/name).read_bytes()
    assert json.loads((HERE.parent/'alns_tail_screen/local_acceptance.json').read_text())['status']=='PASS'
    result=dict(status='PASS',checks=['ALNS55 task-origin and remaining-budget normalization','shared absolute60 tail and closing audit','candidate no native, control retains native','44/60 matrices and 4000/5000 budgets','no development checkpoint/forward; confirmation one checkpoint','screened pipeline byte identity'],real_route_evaluations=0,server_connections=0)
    (HERE/'local_acceptance.json').write_text(json.dumps(result,indent=2),encoding='utf8')
    print(json.dumps(result))

if __name__=='__main__':main()
