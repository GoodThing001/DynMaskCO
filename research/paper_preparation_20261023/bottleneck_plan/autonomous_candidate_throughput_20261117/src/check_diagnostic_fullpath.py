"""Run the actual diagnostic worker and accounting on an explicit fake oracle."""
from contextlib import ExitStack,contextmanager
from functools import lru_cache
import copy
import json
import math
import os
from pathlib import Path
import sys
import time
from types import SimpleNamespace
from unittest.mock import patch


def main():
    here=Path(__file__).resolve().parent
    fail_mode='--failure' in sys.argv
    plan_path=Path(sys.argv[1]) if len(sys.argv)>1 else here/'plan.json'
    plan=json.loads(plan_path.read_text(encoding='utf-8'))
    if os.name=='nt':
        project=next(p for p in here.parents if (p/'C-VRP_Cold-chainVehicleRoutingProblem/scripts/project_paths.py').exists())
        old=project/'research/paper_preparation_20261023/bottleneck_plan'
        sys.path[:0]=[str(here),str(old/'autonomous_candidate_throughput_20261117/src'),
            str(old/'autonomous_candidate_throughput_20261117/worktrees/prefilter'),
            str(old/'current_state_economic_plan_20261117/reference'),
            str(old/'order_flexible_split_prepared_20261108/runtime'),
            str(project/'C-VRP_Cold-chainVehicleRoutingProblem/scripts/static_profit')]
    else:
        sys.path[:0]=[str(here),str(Path(plan['frozen_root'])/'C-VRP_Cold-chainVehicleRoutingProblem/scripts/static_profit')]
    import diagnostic_worker as worker
    worker.configure(plan)
    import canonical_split_runtime as runtime,profit_core,economic_shortlist_phaseA,swap_split_core,diagnostic_core
    from canonical_split_report import reconstruct
    read,write=runtime.read,runtime.write
    identities={c['case']:c['task_identity'] for c in plan['cells']}
    routes=(tuple(range(1,51)),tuple(range(51,101)))

    class FakeModel:
        price=1000.;rate=1e-5;minimum=.8
        c=dict(routing=dict(speed_km_per_min=1.,capacity_kg=60.))
        def route(self,route):
            distance=sum(abs(a-b)*.01 for a,b in zip((0,)+tuple(route),tuple(route)+(0,)))
            return SimpleNamespace(feasible=len(route)<=60,net_benefit=1000.*len(route)-distance,
                quality_loss_value=0.,distance=distance,refrigeration_cost=0.)

    class FakeTask:
        def __init__(self,case,*,fold,role):
            self.case=case;self.model=FakeModel()
            nodes=[[0,0.,0.,0.,0.,10000.,0.]]+[[i,float(i),0.,1.,0.,10000.,0.] for i in range(1,101)]
            self.ins=dict(nodes=nodes,distance=[[abs(i-j)*.01 for j in range(101)] for i in range(101)])
            self.model.ins=self.ins;self.route=lru_cache(maxsize=30000)(self.model.route)
        def identity(self):return copy.deepcopy(identities[self.case])
        def evaluate(self,rs,*,audit=False):
            assert sorted(i for r in rs for i in r)==list(range(1,101))
            values=[self.route(tuple(r)) for r in rs]
            assert all(v.feasible for v in values)
            if audit:profit_core.independent_audit(self.model,values,True)
            return dict(net_benefit_U=math.fsum(v.net_benefit for v in values),
                quality_loss_value_U=0.,distance_km=math.fsum(v.distance for v in values),
                refrigeration_cost_U=0.,used_vehicles=len(values),independently_audited=audit)

    def independent(task,route,score,meter,log,metadata):
        meter.request('fake_oracle');meter.count['independent_route_recomputations']+=1
        log.write(json.dumps(dict(**metadata,fixture=True))+'\n')
        return dict(net_benefit=score.net_benefit,quality_loss_value=0.,distance=score.distance,refrigeration_cost=0.),0.

    @contextmanager
    def windows_protection(*args):yield

    fixture=here/'qualification'/os.environ.get('QUALIFICATION_ATTEMPT','failure' if fail_mode else 'local')/'diagnostic_fixture'
    out=fixture/'recovered/outputs';out.mkdir(parents=True)
    write(fixture/'NO_DATA_FIXTURE.json',dict(real_data=False,scientific_result=False),new=True)
    write(fixture/'scope.json',read(plan_path.parent/'scope.json'),new=True)
    plan=copy.deepcopy(plan);plan['scope_file']=str(fixture/'scope.json')
    for cell in plan['cells']:
        cell['source_snapshot']='snapshots/'+cell['id']+'.json'
        task=FakeTask(cell['case'],fold=0,role='validation')
        write(fixture/cell['source_snapshot'],dict(task=task.identity(),routes=routes,
              score=task.evaluate(routes),source_prefix_id='NO_DATA_FIXTURE'),new=True)
    with ExitStack() as stack:
        changes=[(profit_core,'ProfitTask',FakeTask),(profit_core,'independent_audit',lambda model,scores,*a,**k:tuple(scores)),
                 (economic_shortlist_phaseA,'independent_route',independent),
                 (swap_split_core,'solution_mileage',lambda *a:dict(roundtrip_depot_km=0.,customer_internal_km=0.))]
        for owner,name,value in changes:stack.enter_context(patch.object(owner,name,value))
        if os.name=='nt':
            stack.enter_context(patch.object(os,'sched_getaffinity',lambda pid:{plan['runtime']['cpu']},create=True))
            stack.enter_context(patch.object(runtime,'protection',windows_protection))
            original=diagnostic_core.benchmark
            def benchmark(*args,**kwargs):return original(*args,**dict(kwargs,cpu=time.perf_counter))
            stack.enter_context(patch.object(diagnostic_core,'benchmark',benchmark))
        if fail_mode:
            def fail_after_source(*args,**kwargs):
                raise TimeoutError('SYNTHETIC_FIXED_LIST_TIMEOUT')
            stack.enter_context(patch.object(diagnostic_core,'benchmark',fail_after_source))
        try:
            worker.run(fixture,out,plan)
        except TimeoutError as exc:
            if not fail_mode or str(exc)!='SYNTHETIC_FIXED_LIST_TIMEOUT':raise
        else:
            assert not fail_mode,'Injected timeout did not stop the worker'
    if fail_mode:
        failure=read(out/'failure.json');sample=plan['cells'][0]['id']
        receipt=read(out/'cells'/sample/'receipt.json')
        account=reconstruct(out,failure['quota'],plan)
        assert failure['status']=='NOT_COMPLETE' and failure['ledger']['complete']==0
        assert failure['ledger']['audited']==0 and failure['current']==sample
        assert receipt['status']=='FAILED' and receipt['cost']['core_strict']>0
        assert receipt['cost']['independent']>0
        assert account['issues']==["failed producer ('search', '"+sample+"')"]
        assert all(account['known_receipt_totals'][k]==failure['quota'][k] for k in account['known_receipt_totals'])
        assert not (out/'completion.json').exists()
        assert (out/'runtime_progress.json').exists() and (out/'runtime_events.jsonl').exists()
        result=dict(status='PASS',failure_status='NOT_COMPLETE',completed=0,post_audits=0,
                    charged_source_requests=True,partial_receipts_closed=True,raw_runtime_retained=True,
                    real_data_loaded=False,numerical_experiments_started=0)
        write(fixture.parent/'acceptance.json',result,new=True)
        print(json.dumps(result));return
    completion=read(out/'completion.json')
    assert completion['ledger']['complete']==len(plan['cells'])==22
    assert completion['ledger']['audited']==22 and completion['accounting']['status']=='PASS'
    assert len(completion['accounting']['records'])==len(plan['derived_instances'])+44
    for cell in plan['cells']:
        terminal=read(out/'cells'/cell['id']/'terminal.json.gz')
        assert terminal['timing']['budget_s']==30
        assert terminal['diagnostic']['verification']['false_prunes']==0
        assert terminal['diagnostic']['moves_count']==2000
        assert read(out/'audit'/(cell['id']+'_receipt.json'))['status']=='COMPLETE'
    sample=plan['cells'][0]['id'];receipt=out/'cells'/sample/'receipt.json';saved=read(receipt)
    altered=copy.deepcopy(saved);altered['cost']['core_strict']+=1;write(receipt,altered)
    assert reconstruct(out,completion['quota'],plan)['status']!='PASS'
    write(receipt,saved)
    assert reconstruct(out,completion['quota'],plan)['status']=='PASS'
    write(fixture/'plan.json',plan,new=True)
    write(fixture/'RECOVERY.json',dict(status='PASS',worker_exit=0,worker_exited=True,fixture=True),new=True)
    import stage_report
    report=stage_report.close(fixture)
    assert report['status']=='COMPLETE',report
    assert report['valid_tickets']==22 and report['audited_tickets']==22
    assert report['decision'] in ('RUN_SCREEN','STOP_THROUGHPUT')
    result=dict(status='PASS',cells=22,post_audits=22,actual_worker=True,actual_receipts=True,
        actual_independent_audit_interface=True,accounting='PASS',damaged_receipt_rejected=True,
        actual_report=True,report_status=report['status'],
        numerical_experiments_started=0,real_data_loaded=False,
        protection='REAL_LINUX' if os.name!='nt' else 'LOCAL_FIXTURE_ONLY',
        cpu_clock='process_time' if os.name!='nt' else 'fixture perf_counter')
    write(fixture.parent/'acceptance.json',result,new=True)
    print(json.dumps(result))


if __name__=='__main__':main()
