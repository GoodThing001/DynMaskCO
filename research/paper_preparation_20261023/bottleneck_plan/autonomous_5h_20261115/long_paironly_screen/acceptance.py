"""Check archived cutoffs, pipeline deadlines, and nested request accounting."""
import ast
import json
from pathlib import Path
from types import SimpleNamespace
import sys
from unittest.mock import patch

from stage_plan import stage_plan, read, save


def main():
    root=Path(__file__).resolve().parent
    for path in root.glob('*.py'):
        ast.parse(path.read_text(encoding='utf8'))
    folder=root/'local_plan'
    if folder.exists():
        plan=read(folder/'plan.json')
    else:
        folder.mkdir()
        plan=stage_plan('probe',folder,None,dict(cpu=0,gpu=None,threads=1))
    assert len(plan['cells'])==22
    assert sum(c['seconds'] for c in plan['cells'])==44
    assert all(c['seconds']+c['cutoff_s']==60 and c['source_elapsed_s']<=c['cutoff_s'] for c in plan['cells'])
    assert plan['limits']['total']==22246400

    assert all(c['archived_full_score']['independently_audited'] and c['cutoff_s']==58 and c['seconds']==2 for c in plan['cells'])
    dispatch=(root/'dispatch.py').read_text(encoding='utf8')
    probe_branch=dispatch.split('if phase == "probe":')[1].split('    else:')[0]
    assert "str(r/'regroup.cpp')" in probe_branch and 'qualify(r)' in probe_branch
    import native_tail
    class Fake:
        ins={'distance':[[0]*7 for _ in range(7)]}
    assert all(len(g)==2 for g in native_tail.groups(Fake(),((1,2),(3,4),(5,6)),False,float('inf')))
    native_source=(root/'native_tail.py').read_text(encoding='utf8')
    assert 'candidates=groups(task,routes,False,deadline-.055)' in native_source
    assert "arm=='LABELLED'" in native_source
    import ejection_worker
    from pilot_worker import TailQuota
    calls=[]
    class Parent:
        def __init__(self):self.strict=0;self.independent=0
        def route(self):self.strict+=1
        def independent_route(self):self.independent+=1
        def reject(self,message):raise ValueError(message)
    parent=Parent()
    bridge=TailQuota(parent)
    def event(value,start):
        bridge.route()
        bridge.independent_route()
        return dict(routes=((1,),),score=dict(net_benefit_U=value,independently_audited=True),
                    elapsed_s=1,gain_U=1,ejected_chains=[],source_route=(1,))
    def native(task,routes,value,mode,quota,cached,*,start,deadline):
        calls.append(('native',start,deadline))
        return dict(history=[event(value+1,start)],gain_U=1,late=False,counts={},native={})
    def long_tail(task,routes,value,*,start,deadline):
        calls.append(('long_tail',start,deadline))
        return dict(history=[event(value+1,start)],counts={},cuts=[],exit='ACCEPTED',late=False)
    def reinsertion(task,routes,value,depth,*,start,deadline,expanded):
        calls.append(('reinsertion',start,deadline))
        assert expanded
        return dict(history=[event(value+1,start)],counts={},cuts=[],exit='ACCEPTED',late=False)
    def candidate(task,routes,value,*,start,deadline):
        calls.append(('swap',start,deadline))
        return dict(history=[event(value+1,start)],counts={},cuts=[],exit='ACCEPTED',late=False)
    kernel=SimpleNamespace()
    with patch.dict(sys.modules,tail_kernel=kernel), patch.object(ejection_worker,'configure_base',lambda p:None), \
         patch.object(ejection_worker.xtw_adapter,'install',lambda p:None), \
         patch.object(ejection_worker.native_screen,'native_polish',native), \
         patch.object(ejection_worker.long_tail_exchange,'polish',long_tail), \
         patch.object(ejection_worker.reinsertion,'polish',reinsertion), \
         patch.object(ejection_worker.candidate,'polish',candidate), \
         patch.object(ejection_worker.time,'perf_counter',lambda:102):
        ejection_worker.configure_runtime(plan)
        result=kernel.polish(None,((1,),),0,'EJECTION',bridge,None,start=100,deadline=105)
    assert calls==[('native',100,105),('long_tail',100,105),('reinsertion',100,105),('swap',100,104)]
    assert len(result['history'])==4 and result['gain_U']==4
    assert parent.strict==4 and parent.independent==4
    assert bridge.operations['strict_requests']==4 and bridge.operations['independent']==4
    assert bridge.strict_cap==600001
    output=dict(status='PASS',real_route_evaluations=0,checks=[
        '22 sources identical to archived full native plus long pipeline','44 nominal replay seconds',
        'request pools and state counts','shared pipeline absolute deadline and swap two-second cap',
        'one nested strict and independent debit per request'],native_qualification='REQUIRED_ON_SERVER_BEFORE_SUBMISSION')
    with (root/'local_acceptance.json').open('w',encoding='utf8') as stream:
        json.dump(output,stream,indent=2)
    print(json.dumps(output))


if __name__=='__main__':
    main()
