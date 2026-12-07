"""Exercise the production worker and report using an explicit fake oracle."""
from contextlib import ExitStack
from functools import lru_cache
import copy
import json
import math
from pathlib import Path
import sys
import time
from types import SimpleNamespace
from unittest.mock import patch


def main():
    root=Path(__file__).resolve().parent
    plan=json.loads((root/'plan.json').read_text())
    sys.path[:0]=[str(Path(plan['frozen_root'])/'C-VRP_Cold-chainVehicleRoutingProblem/scripts/static_profit')]
    import diagnostic_worker as worker
    worker.configure(plan)
    import fork_engine,profit_core,swap_split_core,economic_shortlist_phaseA,timing_pipeline
    import report
    import numpy as np
    sys.path.insert(0,str(profit_core.EXTENSION_ROOT/'comparisons/static_coldchain/upstream/ALNS'))
    from alns import ALNS
    from alns.accept import SimulatedAnnealing
    from alns.select import RouletteWheel
    from canonical_split_runtime import write,read

    identities={c['case']:c['task_identity'] for c in plan['cells']}

    class FakeModel:
        price=20.
        def route(self,route):
            return SimpleNamespace(feasible=True,net_benefit=float(1000+route[0]),
                quality_loss_value=0.,distance=0.,refrigeration_cost=0.)

    class FakeTask:
        def __init__(self,case,*,fold,role):
            self.case=case;self.model=FakeModel()
            self.ins=dict(distance=None,nodes=[[0,0,0,0]]+[[i,0,0,1] for i in range(1,101)])
            self.route=lru_cache(maxsize=30000)(self.model.route)
        def identity(self):return copy.deepcopy(identities[self.case])
        def evaluate(self,routes,*,audit=False):
            rows=[self.route(tuple(r)) for r in routes]
            if audit:profit_core.independent_audit(self.model,rows,True)
            return dict(net_benefit_U=math.fsum(s.net_benefit for s in rows),
                quality_loss_value_U=0.,distance_km=0.,refrigeration_cost_U=0.,
                used_vehicles=len(rows),independently_audited=bool(audit))

    class State:
        def __init__(self,task,routes):
            self.routes=tuple(map(tuple,routes));self.pending=();self.fallback=None
            self.value=2000-task.evaluate(self.routes)['net_benefit_U']
        def objective(self):return self.value

    def fake_capture(task,seed,deadline):
        engine=ALNS(np.random.default_rng(seed))
        for k in range(3):engine.add_destroy_operator(lambda state,rng:state,name='d'+str(k))
        for k in range(2):
            engine.add_repair_operator(lambda state,rng:State(task,state.routes),name='r'+str(k))
        initial=State(task,(tuple(range(1,101)),))
        return dict(engine=engine,best=initial,current=initial,
            selector=RouletteWheel([25,5,1,0],.8,3,2),accept=SimulatedAnnealing(20.,.01,.98))

    def fake_audit(model,rows,*args,**kwargs):return math.fsum(s.net_benefit for s in rows)
    def fake_independent(task,route,score,meter,log,metadata):
        meter.request('fake_oracle');meter.count['independent_route_recomputations']+=1
        log.write(json.dumps(dict(**metadata,oracle='NO_DATA_FAKE_ORACLE'))+'\n')
        return dict(net_benefit=score.net_benefit,quality_loss_value=0.,distance=0.,refrigeration_cost=0.),0.
    def mileage(*args):return dict(roundtrip_depot_km=0.,customer_internal_km=0.)

    original_advance=worker.advance_until
    def short_advance(state,tracker,target,deadline,runtime):
        return original_advance(state,tracker,min(target,time.perf_counter()+.05),deadline,runtime)

    records=[]
    for improved in (True,False):
        fixture=root/'outputs/qualification_fixtures'/('positive_candidate' if improved else 'no_candidate')
        out=fixture/'run/recovered/outputs';out.mkdir(parents=True)
        write(fixture/'NO_DATA_FIXTURE.json',dict(real_data=False,scientific_result=False),new=True)
        def probe(task,routes,value,recipe,quota,cached,*,start,window_start,deadline,state):
            cached.cache_clear()
            history=[]
            if improved:
                candidate=(tuple(range(100,0,-1)),)
                score=task.evaluate(candidate,audit=True)
                history=[dict(routes=candidate,score=score,elapsed_s=time.perf_counter()-start)]
            return dict(history=history,records=[],recipe='FULL')
        with ExitStack() as stack:
            for owner,name,value in [(profit_core,'ProfitTask',FakeTask),
                (profit_core,'independent_audit',fake_audit),
                (fork_engine,'capture',fake_capture),(timing_pipeline,'run',probe),
                (swap_split_core,'solution_mileage',mileage),
                (economic_shortlist_phaseA,'independent_route',fake_independent),
                (worker,'advance_until',short_advance)]:
                stack.enter_context(patch.object(owner,name,value))
            worker.run(root,out,plan)
        completion=read(out/'completion.json')
        assert completion['ledger']['complete']==84 and completion['ledger']['audited']==84
        assert completion['accounting']['status']=='PASS'
        write(fixture/'run/plan.json',plan,new=True)
        write(fixture/'run/RECOVERY.json',dict(status='PASS',worker_exit=0,worker_exited=True,synthetic=True),new=True)
        with patch.object(report,'ROOT',fixture):summary=report.close()
        assert summary['status']=='COMPLETE',summary['errors']
        assert summary['injected_blocks']==(12 if improved else 0)
        assert summary['decision']=='STOP_CACHE_DIAGNOSTIC'
        sample=plan['blocks'][0]['branch_ids'][0]
        terminal=read(out/'cells'/sample/'terminal.json.gz')
        assert all(type(t['destroy']) is int and type(t['repair']) is int for t in terminal['trace'])
        records.append(dict(candidate_present=improved,tickets=84,branches=60,
            post_audits=84,accounting='PASS',report='COMPLETE',fork_cache_and_state='PASS',
            strict_json_and_gzip='PASS',real_data_loaded=False))
        if improved:
            selected=next(c for c in plan['cells'] if c['arm']=='WAIT_KEEP')
            p=out/'cells'/selected['id']/'terminal.json.gz';saved=read(p)
            altered=copy.deepcopy(saved);altered['cache_after_intervention']['currsize']+=1
            write(p,altered)
            with patch.object(report,'ROOT',fixture):negative=report.close()
            assert negative['status']=='NOT_COMPLETE' and negative['comparisons'] is None
            write(p,saved)
            missing=out/'audit'/(selected['id']+'_receipt.json');saved_receipt=missing.read_bytes();missing.unlink()
            with patch.object(report,'ROOT',fixture):negative=report.close()
            assert negative['status']=='NOT_COMPLETE' and negative['comparisons'] is None
            missing.write_bytes(saved_receipt)
            with patch.object(report,'ROOT',fixture):restored=report.close()
            assert restored['status']=='COMPLETE'
    failure_fixture=root/'outputs/qualification_fixtures/worker_failure'
    failure_out=failure_fixture/'run/recovered/outputs';failure_out.mkdir(parents=True)
    def fail_capture(*args,**kwargs):raise ValueError('intentional NO_DATA capture failure')
    with ExitStack() as stack:
        for owner,name,value in [(profit_core,'ProfitTask',FakeTask),
            (profit_core,'independent_audit',fake_audit),(fork_engine,'capture',fail_capture)]:
            stack.enter_context(patch.object(owner,name,value))
        try:worker.run(root,failure_out,plan)
        except ValueError as exc:assert 'intentional NO_DATA' in str(exc)
        else:raise AssertionError('Injected failure did not stop the worker')
    failure=read(failure_out/'failure.json')
    assert failure['ledger']['branches']==0 and 'intentional NO_DATA' in failure['error']
    write(failure_fixture/'run/plan.json',plan,new=True)
    write(failure_fixture/'run/RECOVERY.json',dict(status='PASS',worker_exit=1,worker_exited=True,synthetic=True),new=True)
    with patch.object(report,'ROOT',failure_fixture):failed_report=report.close()
    assert failed_report['status']=='NOT_COMPLETE' and failed_report['comparisons'] is None
    assert 'intentional NO_DATA' in failed_report['failure']['error']
    assert failed_report['failure_cost_reconciled']
    result=dict(status='PASS',scenarios=records,incorrect_cache_rejected=True,
        missing_receipt_rejected=True,actual_pinned_alns_selector=True,
        worker_failure_receipt_and_report=True,
        test_only_shortened_search=True,real_data_loaded=False,numerical_experiments_started=0)
    write(root/'outputs/fullpath_acceptance.json',result,new=True)
    print(json.dumps(result))

if __name__=='__main__':main()
