"""Artificial clocks, shared budget state, archived bindings, and recipe selection."""
import ast
from collections import Counter
import json
from pathlib import Path
from types import SimpleNamespace
from unittest.mock import patch

from contract import HERE,read
from stage_plan import stage_plan
import probe_worker
import timing_pipeline as pipeline
import report


def main():
    checks=[]
    for path in HERE.glob('*.py'):
        ast.parse(path.read_text(encoding='utf8'))
    clock=[100.0]
    calls=[]
    states=[]
    def sleep(seconds):
        clock[0]+=seconds
    def fake_pipeline(task,routes,value,recipe,quota,cached,*,start,window_start,deadline,state,now):
        calls.append((now(),start,window_start,deadline,value))
        states.append(id(state))
        state['calls']+=1
        clock[0]+=.2
        event=dict(routes=routes,score=dict(net_benefit_U=value+1,independently_audited=True),
                   elapsed_s=now()-start,gain_U=1,ejected_chains=[])
        return dict(history=[event],records=[dict(component='native',gain_U=1,acceptances=1)],
                    state=dict(state),late=False,window_start_s=window_start-start,
                    deadline_s=deadline-start,finished_s=now()-start)
    result=probe_worker.replay(None,((1,),),0,'CORE',True,None,None,
        now=lambda:clock[0],sleep=sleep,pipeline=fake_pipeline)
    assert calls[0]==(100,42,100,101,0) and calls[1]==(101,42,101,102,1)
    assert states[0]==states[1] and result['tail']['state']['calls']==2
    assert all(abs(h['elapsed_s']-expected)<1e-10
               for h,expected in zip(result['tail']['history'],(58.2,59.2)))
    checks.append('global 58/59/60 clock, incumbent transfer, and no unused first-window transfer')

    clock[0]=100
    quota=SimpleNamespace(operations=Counter(),strict_cap=float('inf'))
    task=SimpleNamespace(ins=dict(distance=[[0]],nodes=[[0]*7]))
    native_caps=[]
    def event(value,start):
        clock[0]+=.01
        return dict(routes=((1,),),score=dict(net_benefit_U=value+1,independently_audited=True),
                    elapsed_s=clock[0]-start)
    def native(task,routes,value,mode,quota,cached,*,start,deadline):
        native_caps.append((pipeline.native_tail.PREFIX_CAP,pipeline.native_tail.STRICT_LIMIT))
        quota.operations['strict_requests']+=3
        return dict(history=[event(value,start)],counts=dict(strict_requests=3),
                    native=dict(native_prefixes=100),late=False)
    def fake_search(owner,class_name):
        def invoke(task,routes,value,*args,start,deadline,now,**kwargs):
            search=getattr(owner,class_name)(task,deadline,now)
            search.counts['route_requests']+=7
            quota.operations['strict_requests']+=7
            return dict(history=[event(value,start)],counts=dict(search.counts),cuts=[],exit='ACCEPTED',late=False)
        return invoke
    usage=pipeline.create_state()
    with patch.object(pipeline.native_screen,'native_polish',native), \
         patch.object(pipeline.long_tail_exchange,'polish',fake_search(pipeline.long_tail_exchange,'Search')), \
         patch.object(pipeline.reinsertion,'polish',fake_search(pipeline.reinsertion,'CompleteSearch')), \
         patch.object(pipeline.candidate,'polish',fake_search(pipeline.candidate,'MoveSearch')):
        first=pipeline.run(task,((1,),),0,'FULL',quota,None,start=42,window_start=100,deadline=101,
                           state=usage,now=lambda:clock[0])
        clock[0]=101
        second=pipeline.run(task,((1,),),4,'FULL',quota,None,start=42,window_start=101,deadline=102,
                            state=usage,now=lambda:clock[0])
    assert usage==dict(native_prefixes=200,native_strict=6,long_requests=14,rr_requests=14,swap_requests=14,calls=2)
    assert native_caps[0][0]==500000 and native_caps[1][0]==499900
    assert all(r['counts']['route_requests']==7 for result in (first,second) for r in result['records'][1:])
    assert len(first['history'])==4 and len(second['history'])==4
    assert all(h['score']['independently_audited'] for h in first['history']+second['history'])
    checks.append('native prefixes and each component soft route budget shared across fresh search objects')

    folder=HERE/'local_plan'
    folder.mkdir()
    plan=stage_plan('probe',folder,None,dict(cpu=0,gpu=None,threads=1))
    assert len(plan['cells'])==176 and len({c['source'] for c in plan['cells']})==44
    assert {c['block_seed'] for c in plan['cells']}=={14200,14201,14600,14800}
    assert all(c['seconds']==60 and c['replay_seconds']==2 and c['source_elapsed_s']<=58 for c in plan['cells'])
    assert plan['limits']['total']==read(HERE/'budget_request.json')['total_route_request_pools']
    assert not plan['checkpoints'] and not read(folder/'scope.json')['artifacts']
    checks.append('176 paired arms from 44 audited ALNS58 starts and zero-weight CPU accounting')

    terminals={}
    for cell in plan['cells']:
        source=read(folder/cell['source'])
        score=dict(source['final'])
        score['net_benefit_U']+=dict(FULL=100,CORE=0,FULL_SPLIT=100,CORE_SPLIT=98)[cell['arm']]
        terminals[cell['id']]=dict(history=[dict(routes=source['routes'],score=source['final'])],
            final=score,initial_distance=cell['archived60_distance'],distance_decomposition=cell['archived60_distance'],
            ejection=dict(history=[]),pipeline=dict(records=[],windows=[],state=pipeline.create_state()))
    output=folder/'artificial_report'
    output.mkdir()
    result=report.decision(plan['cells'],terminals,output)
    assert result['selected']=='CORE' and result['selection_basis']=='CORE_SPLIT_MINUS_FULL_SPLIT'
    assert result['comparisons']['core_minus_full_continuous']['mean']['U']==-100
    assert result['comparisons']['core_split_minus_full_split']['mean']['U']==-2
    checks.append('recipe gate uses split-form comparison while continuous difference stays diagnostic')
    dispatch=(HERE/'dispatch.py').read_text(encoding='utf8')
    assert 'read(ROOT/"authorization.json")' in dispatch and 'module.REMOTE = REMOTE_STAGE' in dispatch
    probe=dispatch.split('if phase == "probe":')[1].split('    else:')[0]
    assert "str(r/'regroup.cpp')" in probe and 'qualify(r)' in probe
    checks.append('root authorization is read-only and native compilation qualifies before submission')
    output=dict(status='PASS',checks=checks,real_route_evaluations=0,
                native_qualification='REQUIRED_ON_SERVER_BEFORE_SUBMISSION')
    (HERE/'local_acceptance.json').write_text(json.dumps(output,indent=2),encoding='utf8')
    print(json.dumps(output))


if __name__=='__main__':
    main()
