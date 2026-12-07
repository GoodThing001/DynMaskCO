"""Prepare data-free full-path fixtures for the approved workers."""
from pathlib import Path
import ast

ROOT=Path(__file__).resolve().parent


def main():
    old=ROOT.parent/'cache_interference_diagnostic_resume01_20261117/run/check_fullpath.py'
    text=old.read_text(encoding='utf-8').split('    records=[]')[0]
    text=text.replace('    import report','    import stage_report as report')
    text=text.replace('return SimpleNamespace(feasible=True,net_benefit=float(1000+route[0]),','return SimpleNamespace(feasible=True,net_benefit=float(1000+route[0]) if improved else float(sum(route)),')
    text+='''    records=[]
    plan['prefix_target_s']=.02
    for improved in (True,False):
        fixture=root/'qualification'/__import__('os').environ['QUALIFICATION_ATTEMPT']/('D_positive' if improved else 'D_zero')
        out=fixture/'recovered/outputs';out.mkdir(parents=True)
        write(fixture/'NO_DATA_FIXTURE.json',dict(real_data=False,scientific_result=False),new=True)
        write(fixture/'scope.json',read(root/'scope.json'),new=True)
        sources=read(root/'sources.json')
        for source in sources:
            source['routes']=[list(range(1,101))]
            source['score']=FakeTask(next(iter(identities)),fold=0,role='validation').evaluate(source['routes'],audit=True)
        write(fixture/'sources.json',sources,new=True)
        def probe(task,routes,value,recipe,quota,cached,*,start,window_start,deadline,state):
            history=[]
            if improved:
                candidate=(tuple(range(100,0,-1)),)
                score=task.evaluate(candidate,audit=True)
                history=[dict(routes=candidate,score=score,elapsed_s=time.perf_counter()-start,component='fixture')]
            return dict(history=history,records=[],recipe='FULL')
        with ExitStack() as stack:
            for owner,name,value in [(profit_core,'ProfitTask',FakeTask),
                (profit_core,'independent_audit',fake_audit),
                (fork_engine,'capture',fake_capture),(timing_pipeline,'run',probe),
                (swap_split_core,'solution_mileage',mileage),
                (economic_shortlist_phaseA,'independent_route',fake_independent),
                (worker,'advance_until',short_advance)]:
                stack.enter_context(patch.object(owner,name,value))
            worker.run(fixture,out,plan)
        completion=read(out/'completion.json')
        assert completion['ledger']['complete']==158 and completion['ledger']['audited']==158
        assert completion['accounting']['status']=='PASS'
        write(fixture/'plan.json',plan,new=True)
        write(fixture/'RECOVERY.json',dict(status='PASS',worker_exit=0,worker_exited=True,synthetic=True),new=True)
        summary=report.close(fixture)
        assert summary['status']=='COMPLETE',summary['errors']
        assert summary['decision']==('RUN_B' if improved else 'LOCK_P'),summary
        missing=out/'audit'/(plan['cells'][0]['id']+'_receipt.json')
        saved=missing.read_bytes();missing.unlink()
        incomplete=report.close(fixture)
        assert incomplete['status']=='NOT_COMPLETE' and incomplete['metrics'] is None
        missing.write_bytes(saved);assert report.close(fixture)['status']=='COMPLETE'
        records.append(dict(candidate_present=improved,tickets=158,post_audits=158,accounting='PASS',report=summary['decision'],real_data_loaded=False))
    result=dict(status='PASS',records=records,scientific_result=False)
    write(root/'qualification'/(__import__('os').environ['QUALIFICATION_ATTEMPT']+'_D_fullpath.json'),result,new=True)
    print(json.dumps(result))


if __name__=='__main__':main()
'''
    # Fixture sources use their explicit synthetic oracle, not the scientific audit.
    text=text.replace("source['score']=FakeTask(next(iter(identities)),fold=0,role='validation').evaluate(source['routes'],audit=True)","source['score']=dict(net_benefit_U=1001. if improved else 5050.,quality_loss_value_U=0.,distance_km=0.,refrigeration_cost_U=0.,used_vehicles=1,independently_audited=True)")
    ast.parse(text);(ROOT/'src/check_D_fullpath.py').write_text(text,encoding='utf-8')
    text=(ROOT.parent/'autonomous_timewindow_throughput_20261117/src/check_online_fullpath.py').read_text(encoding='utf-8')
    text=text.replace('expected_cells in (66,81)','expected_cells in (120,90)')
    text=text.replace("active_cell['arm']=='PREFILTER'","active_cell['arm'] in ('PREFILTER','SPLIT_PREFILTER')")
    text=text.replace("increment=2 if active_cell['arm'] in ('PREFILTER','SPLIT_PREFILTER') else 1","increment={'REFERENCE':1,'PREFILTER':2,'SPLIT_PREFILTER':3}[active_cell['arm']]")
    text=text.replace("'PREFILTER':1017.}","'PREFILTER':1017.,'SPLIT_PREFILTER':1018.}")
    text=text.replace("summary=stage_report.close(fixture);", "\n    if plan['phase']=='C':write(fixture/'source_admission.json',dict(status='PASS_METADATA',synthetic=True),new=True)\n    summary=stage_report.close(fixture);")
    text=text.replace("root/'qualification/online_fullpath_acceptance.json'","root/'qualification'/(os.environ['QUALIFICATION_ATTEMPT']+'_online_fullpath.json')")
    ast.parse(text);(ROOT/'src/check_online_fullpath.py').write_text(text,encoding='utf-8')


if __name__=='__main__':main()
