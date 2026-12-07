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
    cache=object()
    def native(task,routes,value,mode,quota,cached,*,start,deadline):
        assert cached is cache
        calls.append(('native',mode,start,deadline))
        quota.operations['strict_requests']+=7
        return dict(history=[dict(routes=routes,score=dict(net_benefit_U=value+2,independently_audited=True),elapsed_s=.2)],gain_U=2,late=False)
    def rr(task,routes,value,depth,*,start,deadline,expanded):
        assert expanded
        calls.append(('rr',start,deadline))
        return dict(history=[dict(routes=routes,score=dict(net_benefit_U=value+1,independently_audited=True),elapsed_s=1.0,gain_U=1)],late=False)
    def swap(task,routes,value,*,start,deadline):
        calls.append(('swap',start,deadline))
        return dict(history=[dict(routes=routes,score=dict(net_benefit_U=value+1,independently_audited=True),elapsed_s=1.2,gain_U=1)],late=False)
    def control(task,routes,value,*,start,deadline,iterative):
        assert not iterative
        return swap(task,routes,value,start=start,deadline=deadline)
    fake=dict(iter_candidate=SimpleNamespace(polish=control),native_screen=SimpleNamespace(native_polish=native),reinsertion=SimpleNamespace(polish=rr),candidate=SimpleNamespace(polish=swap),xtw_adapter=SimpleNamespace(install=lambda p:None),tail_kernel=fake_tail)
    with patch.dict(sys.modules,fake),patch.object(pilot_worker,'configure_runtime',lambda p:None):
        module=importlib.import_module('ejection_worker')
        module.configure_runtime(dict(cell_limits=dict(EJECTION={},ALNS={},E0={})))
        for arm in ('EJECTION','E0'):
            quota=SimpleNamespace(operations=dict(strict_requests=3000))
            result=fake_tail.polish(None,((1,2),),10,arm,quota,cache,start=158,deadline=160)
            assert quota.strict_cap==(403007 if arm=='EJECTION' else 803000)
            assert result['gain_U']==(4 if arm=='EJECTION' else 1) and len(result['history'])==(3 if arm=='EJECTION' else 1)
            assert calls[-1][0]=='swap' and calls[-1][1]==158 and calls[-1][2]<=160
        assert calls.count(('native','LABELLED',158,160))==1
        now=[100.4];holder={'cached':cache};search_args=[]
        class Clock:
            def __init__(self,task,seconds):
                self.task=task;self.events=[];self.failure=None;self.rejected_late=0
            def finish(self,*a,**k):return dict(seconds=self.seconds,deadline=self.deadline,history=self.events)
        def alns(task,**kwargs):
            search_args.append(kwargs);now[0]=158.01;return dict(iterations=1)
        search=SimpleNamespace(alns_search=alns)
        def classical(task,method,**kwargs):
            assert kwargs['seconds']==58 and kwargs['iterations']==1000000
            clock=timed.SearchClock(task,58)
            clock.events=[dict(routes=((1,2),),score=dict(net_benefit_U=10,independently_audited=True),elapsed_s=57.9,iteration=1)]
            search.alns_search(task,**kwargs)
            return clock.finish('alns',1)
        timed=SimpleNamespace(SearchClock=Clock,classical_search=classical)
        quota=SimpleNamespace(snapshot=lambda:{},phase='core')
        bridge=SimpleNamespace(operations=dict(strict_requests=3000))
        original_append=pilot_worker.append_tail
        def append(*args,**kw):return original_append(*args,**kw,now=lambda:now[0])
        with patch.object(module.time,'perf_counter',lambda:now[0]),patch.object(pilot_worker,'append_tail',append):
            result=module.classical_tail(None,dict(search_seed=14600,arm='EJECTION'),quota,bridge,None,SimpleNamespace(progress=lambda *a,**k:None),holder,timed=timed,search=search,polish=fake_tail.polish,origin=100.,origin_utc=dt.datetime(2026,11,15,tzinfo=dt.timezone.utc))
        assert abs(search_args[0]['seconds']-57.6)<1e-9
        assert result['seconds']==60 and result['deadline']==160
        assert result['history'][-1]['elapsed_s']==59.2 and quota.phase=='closing'
    budget=json.loads((HERE/'budget_request.json').read_text())
    for phase,count,seeds in [('dev',22,{14600}),('confirm',50,{14700,14701})]:
        folder=HERE/f'local_{phase}_plan';folder.mkdir()
        plan=stage_plan(phase,folder,0,dict(cpu=0,gpu=None,threads=1))
        assert len(plan['cells'])==count and {c['block_seed'] for c in plan['cells']}==seeds
        assert all(c['seconds']==60 for c in plan['cells'])
        assert not plan['checkpoints']
        scope=json.loads((folder/'scope.json').read_text())
        assert not scope['artifacts']
        assert plan['cell_limits']['EJECTION']['forward_attempts']==0
        assert plan['limits']['forward_attempts']==0
        assert plan['state_limits']['EJECTION']==260 and plan['cell_limits']['EJECTION']['independent']==15000
        assert plan['cell_limits']['EJECTION']['core_strict']>=15000000+400000+400000
        stage=budget['stages'][phase]
        assert stage['worker_s']==count*66+stage['allocation']['post']+stage['allocation']['worker_overhead']
        assert stage['shell_s']==stage['worker_s']+30
        assert stage['shell_s']+stage['allocation']['qualification']+stage['allocation']['recovery']==stage['wall_s']
        assert plan['limits']['total']==stage['pools']['total_route_request_pools']
        for name in ('native_pipeline.py','candidate.py','reinsertion.py'):
            assert (folder/name).read_bytes()==(HERE/name).read_bytes()==(HERE.parent/'alns58_screen'/('ejection_worker.py' if name=='native_pipeline.py' else name)).read_bytes()
    for name in ('iter_candidate.py','swap_economic.py'):
        assert (HERE/name).read_bytes()==(HERE.parent/'alns_tail_online'/name).read_bytes()
    assert json.loads((HERE.parent/'alns58_screen/local_acceptance.json').read_text())['status']=='PASS'
    import report
    blocks={}
    for i in range(10):
        for seed in (14700,14701):
            arm_values={'EJECTION':30 if seed==14700 else 300,'ALNS':0}
            if seed==14700:arm_values['E0']=10
            blocks[(f'XTW-{i}',f'case{i}',seed)]={a:dict(U=v,ejection=False,withdrawal=False) for a,v in arm_values.items()}
    decision=report.decision('confirm',blocks)
    assert decision['comparisons']['E0']['mean']['U']==20
    assert decision['comparisons']['E0']['paired_seeds']==[14700]
    assert decision['comparisons']['ALNS']['paired_blocks']==20
    result=dict(status='PASS' ,checks=['ALNS58 task-origin and remaining-budget normalization','shared absolute60 tail and closing audit','candidate native-RR-SWAP versus no-native ALNS ablation and instrument cache','22/50 matrices and 1800/3600 budgets','zero checkpoints and forwards in both phases','screened pipeline byte identity'],real_route_evaluations=0,server_connections=0)
    (HERE/'local_acceptance.json').write_text(json.dumps(result,indent=2),encoding='utf8')
    print(json.dumps(result))

if __name__=='__main__':main()
