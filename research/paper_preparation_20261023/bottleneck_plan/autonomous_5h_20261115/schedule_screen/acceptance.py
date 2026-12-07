"""Check archived cutoffs, pipeline deadlines, and nested request accounting."""
import ast
import json
from pathlib import Path
from types import SimpleNamespace
import sys
from unittest.mock import patch

from stage_plan import archived_endpoint, stage_plan, read, save


def main():
    root=Path(__file__).resolve().parent
    for path in root.glob('*.py'):
        ast.parse(path.read_text(encoding='utf8'))
    terminal=dict(history=[dict(elapsed_s=t,score=dict(independently_audited=True))
                           for t in (49.9,50.1,54.9,55.1)])
    assert archived_endpoint(terminal,50)['elapsed_s']==49.9
    assert archived_endpoint(terminal,55)['elapsed_s']==54.9
    folder=root/'local_plan'
    if folder.exists():
        plan=read(folder/'plan.json')
    else:
        folder.mkdir()
        plan=stage_plan('probe',folder,None,dict(cpu=0,gpu=None,threads=1))
    assert len(plan['cells'])==66
    assert sum(c['seconds'] for c in plan['cells'])==495
    assert all(c['seconds']+c['cutoff_s']==60 and c['source_elapsed_s']<=c['cutoff_s'] for c in plan['cells'])
    assert plan['limits']['total']==53_455_600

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
         patch.object(ejection_worker.reinsertion,'polish',reinsertion), \
         patch.object(ejection_worker.candidate,'polish',candidate), \
         patch.object(ejection_worker.time,'perf_counter',lambda:102):
        ejection_worker.configure_runtime(plan)
        result=kernel.polish(None,((1,),),0,'EJECTION',bridge,None,start=100,deadline=110)
    assert calls==[('native',100,110),('reinsertion',100,110),('swap',100,104)]
    assert len(result['history'])==3 and result['gain_U']==3
    assert parent.strict==3 and parent.independent==3
    assert bridge.operations['strict_requests']==3 and bridge.operations['independent']==3
    output=dict(status='PASS',real_route_evaluations=0,checks=[
        '50/55 archived cutoff excludes future tail','66 paired sources and 495 nominal seconds',
        'request pools and state counts','shared pipeline absolute deadline and swap two-second cap',
        'one nested strict and independent debit per request'],native_qualification='REQUIRED_ON_SERVER_BEFORE_SUBMISSION')
    with (root/'local_acceptance.json').open('w',encoding='utf8') as stream:
        json.dump(output,stream,indent=2)
    print(json.dumps(output))


if __name__=='__main__':
    main()
