"""Exercise the online worker, audits and report using only a fake oracle."""
from contextlib import ExitStack
from functools import lru_cache
import copy
import datetime as dt
import json
import math
import os
from pathlib import Path
import sys
from types import SimpleNamespace
from unittest.mock import patch


def main():
    root=Path(__file__).resolve().parent;plan=json.loads((root/'plan.json').read_text())
    sys.path[:0]=[str(Path(plan['frozen_root'])/'C-VRP_Cold-chainVehicleRoutingProblem/scripts/static_profit')]
    import online_worker as online
    online.configure_runtime(plan)
    import profit_core,profit_search,timed_search,timing_pipeline,economic_shortlist_phaseA,swap_split_core,canonical_split_bindings
    import stage_report
    import filtered_long_tail_exchange
    reference_long_module=timing_pipeline.long_tail_exchange
    expected_cells=len(plan['cells'])
    assert expected_cells in (120,90)
    active_cell={}
    module_visits=[]
    from canonical_split_runtime import read,write
    sys.path.insert(0,str(Path(plan['frozen_root'])/'C-VRP_Cold-chainVehicleRoutingProblem/comparisons/static_coldchain/upstream/ALNS'))
    from alns import ALNS
    from alns.accept import SimulatedAnnealing
    from alns.select import RouletteWheel
    import numpy as np

    identities={c['case']:c['task_identity'] for c in plan['cells']}
    def routes(head):return (tuple([head]+[i for i in range(1,101) if i!=head]),)
    class Model:
        price=20.
        def route(self,r):return SimpleNamespace(feasible=True,net_benefit=float(1000+r[0]),quality_loss_value=0.,distance=0.,refrigeration_cost=0.)
    class Task:
        def __init__(self,case,*,fold,role):
            self.case,self.role=case,role;self.model=Model();self.route=lru_cache(maxsize=30000)(self.model.route)
            self.ins=dict(nodes=[[0,0,0,0]]+[[i,0,0,1] for i in range(1,101)],distance=None)
        def identity(self):return copy.deepcopy(identities[self.case])
        def initial(self):return routes(10)
        def evaluate(self,rs,*,audit=False):
            vals=[self.route(tuple(r)) for r in rs]
            if audit:profit_core.independent_audit(self.model,vals,True)
            return dict(net_benefit_U=math.fsum(x.net_benefit for x in vals),quality_loss_value_U=0.,distance_km=0.,refrigeration_cost_U=0.,used_vehicles=len(vals),independently_audited=audit)
    class State:
        def __init__(self,head):self.routes=routes(head);self.pending=();self.fallback=None;self.value=2000-(1000+head)
        def objective(self):return self.value
    class Clock:
        def __init__(self):self.t=0.
        def __call__(self):return self.t
    now=Clock()
    def artificial_search(task,*,seconds,iterations,seed):
        task.initial()
        engine=ALNS(np.random.default_rng(seed));steps=[0]
        def destroy(state,rng):
            steps[0]+=1;now.t=(29.1,31.,58.1,60.1)[steps[0]-1]
            head=8 if steps[0]==1 else 15 if steps[0]==2 else state.routes[0][0]
            candidate=State(head);task.evaluate(candidate.routes)
            return candidate
        engine.add_destroy_operator(destroy);engine.add_repair_operator(lambda state,rng:state)
        engine.iterate(State(10),RouletteWheel([25,5,1,0],.8,1,1),SimulatedAnnealing(1e12,.01,.98),lambda *args:now.t>=60)
        return dict(iterations=steps[0])
    def tracked_solve(cell,predictor,quota,out):
        assert timing_pipeline.long_tail_exchange is reference_long_module
        active_cell.clear();active_cell.update(cell)
        try:
            return online.solve_timing(cell,predictor,quota,out)
        finally:
            assert timing_pipeline.long_tail_exchange is reference_long_module
    original_bind=online.bind_session
    def bind(*args,**kwargs):
        now.t=0.;original_mode=kwargs['feedback_mode']
        expected_mode='ALNS' if active_cell['arm']=='ALNS' else 'BEST_GLOBAL'
        assert original_mode==expected_mode
        kwargs.update(now=now,origin=0.,origin_utc=dt.datetime.now(dt.timezone.utc))
        if original_mode=='ALNS':kwargs.update(feedback_mode='BEST_GLOBAL',policy='SPLIT')
        def pipeline(task,rs,value,*a,**kw):
            expected_module=filtered_long_tail_exchange if active_cell['arm'] in ('PREFILTER','SPLIT_PREFILTER') else reference_long_module
            assert timing_pipeline.long_tail_exchange is expected_module
            module_visits.append(dict(id=active_cell['id'],arm=active_cell['arm'],module=expected_module.__name__))
            now.t+=.1
            if original_mode=='ALNS':return dict(history=[],late=False)
            increment={'REFERENCE':1,'PREFILTER':2,'SPLIT_PREFILTER':3}[active_cell['arm']]
            candidate=routes(rs[0][0]+increment);score=task.evaluate(candidate,audit=True)
            return dict(history=[dict(routes=candidate,score=score,elapsed_s=now.t,iteration=0,component='native')],late=False)
        kwargs['pipeline']=pipeline
        return original_bind(*args,**kwargs)
    def independent(task,route,score,meter,log,metadata):
        meter.request('fake');meter.count['independent_route_recomputations']+=1
        log.write(json.dumps(dict(**metadata,fixture=True))+'\n')
        return dict(net_benefit=score.net_benefit,quality_loss_value=0.,distance=0.,refrigeration_cost=0.),0.
    fixture=root/'qualification'/os.environ['QUALIFICATION_ATTEMPT']/'online_fixture'
    out=fixture/'recovered/outputs';out.mkdir(parents=True)
    with ExitStack() as stack:
        changes=[(profit_core,'ProfitTask',Task),(profit_core,'independent_audit',lambda *a,**k:None),
            (profit_search,'alns_search',artificial_search),(online,'bind_session',bind),
            (swap_split_core,'solution_mileage',lambda *a:dict(roundtrip_depot_km=0.,customer_internal_km=0.)),
            (economic_shortlist_phaseA,'independent_route',independent),
            (online.worker,'solve_tail',tracked_solve),
            (canonical_split_bindings,'launch_alns',lambda cell,quota,out,plan:tracked_solve(cell,None,quota,out)),
            (timed_search,'single_cpu_guard',lambda:[0])]
        for owner,name,value in changes:stack.enter_context(patch.object(owner,name,value))
        online.worker.run(fixture,out,plan)
    completion=read(out/'completion.json')
    assert completion['ledger']['complete']==expected_cells and completion['accounting']['status']=='PASS'
    write(fixture/'plan.json',plan,new=True)
    write(fixture/'RECOVERY.json',dict(status='PASS',worker_exit=0,worker_exited=True,fixture=True),new=True)
    
    if plan['phase']=='C':write(fixture/'source_admission.json',dict(status='PASS_METADATA',synthetic=True),new=True)
    summary=stage_report.close(fixture);assert summary['status']=='COMPLETE',summary['errors']
    assert summary['valid_tickets']==expected_cells
    expected_final={'ALNS':1015.,'REFERENCE':1016.,'PREFILTER':1017.,'SPLIT_PREFILTER':1018.}
    for cell in plan['cells']:
        terminal=read(out/'cells'/cell['id']/'terminal.json.gz')
        assert terminal['final']['net_benefit_U']==expected_final[cell['arm']]
        frontier=[e['score']['net_benefit_U'] for e in terminal['output_frontier']]
        assert all(a<b for a,b in zip(frontier,frontier[1:]))
        assert frontier[-1]==terminal['final']['net_benefit_U']
        assert max(e['score']['net_benefit_U'] for e in terminal['history'])==frontier[-1]
        visits=[v for v in module_visits if v['id']==cell['id']]
        assert len(visits)==2 and all(v['arm']==cell['arm'] for v in visits)
        if cell['arm']!='ALNS':
            assert terminal['feedback_mode']=='BEST_GLOBAL' and terminal['component']=='FULL'
            assert len(terminal['economic_calls'])==2
            assert all(not call['feedback']['local_only'] for call in terminal['economic_calls'])
            assert read(out/'audit'/(cell['id']+'_receipt.json'))['states']>=4
    assert timing_pipeline.long_tail_exchange is reference_long_module
    result=dict(status='PASS',cells=expected_cells,post_audits=expected_cells,accounting='PASS',report='COMPLETE',
                candidate_independently_reaudited=True,monotone_output=True,
                correct_whole_module_switch=True,module_restored_between_cells=True,
                module_visits=len(module_visits),expected_fake_final_U=expected_final,
                actual_online_worker=True,real_route_evaluations=0,
                baseline_child_transport='UNCHANGED_FROZEN_INTERFACE_MOCKED_FOR_FAKE_ORACLE')
    write(root/'qualification'/(os.environ['QUALIFICATION_ATTEMPT']+'_online_fullpath.json'),result,new=True)
    print(json.dumps(result))


if __name__=='__main__':main()
