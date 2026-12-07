"""Targeted artificial acceptance of the new data and accounting bindings."""
from collections import Counter
import hashlib,importlib.util,json,math,py_compile,sys,tempfile
from pathlib import Path
from unittest.mock import patch

HERE=Path(__file__).resolve().parent
ROOT=next(p for p in HERE.parents if (p/'C-VRP_Cold-chainVehicleRoutingProblem/scripts/project_paths.py').is_file())
def main():
    from xtw_adapter import mapped_source
    import xtw_adapter
    checks=[]
    with tempfile.TemporaryDirectory(dir=HERE,prefix='t_') as folder:
        tmp=Path(folder);entries={};values={}
        for dim in (106,110):
            lines=[f'NAME : XTW-n{dim}',f'DIMENSION : {dim}','CAPACITY : 1000','NODE_COORD_SECTION']
            lines += [f'{i} {i} {i*2}' for i in range(1,dim+1)]
            lines += ['DEMAND_SECTION']+[f'{i} {0 if i==1 else 7}' for i in range(1,dim+1)]
            lines += ['SERVICE_TIME_SECTION']+[f'{i} {0 if i==1 else 21}' for i in range(1,dim+1)]
            lines += ['TIME_WINDOW_SECTION']+[f'{i} 0 2880' for i in range(1,dim+1)]+['EOF']
            source=tmp/f'artificial{dim}.vrp';source.write_text('\n'.join(lines),encoding='utf-8')
            d=mapped_source(source);assert len(d['nodes'])==101 and d['selected_source_ids']==list(range(1,102))
            assert d['nodes'][2][3]==140 and d['nodes'][2][6]==10.5 and d['nodes'][0][5]==1440
            assert math.isclose(math.dist(d['nodes'][2][1:3],d['nodes'][3][1:3]),math.sqrt(5)/2)
            name=d['case']+'.json';raw=json.dumps(d).encode();(tmp/name).write_bytes(raw)
            values[d['case']]=d;entries[d['case']]=dict(file=name,sha256=hashlib.sha256(raw).hexdigest(),geometry_sha256='artificial')
        checks.append('two artificial dimensions use exact same ID projection and mass/time/service/Euclidean mapping')
        scripts=ROOT/'C-VRP_Cold-chainVehicleRoutingProblem/scripts/static_profit';sys.path.insert(0,str(scripts))
        import profit_core,experiment_scope as policy
        xtw_adapter.install(dict(paths=dict(workspace=str(tmp)),derived_instances=entries))
        sc=policy.Scope.from_dict(dict(schema='static-profit-scope-v1',status='ACTIVE_ACCESS_POLICY',scope_id='ARTIFICIAL_LOCAL_ONLY',allowed=[dict(case=c,fold=0,role='validation') for c in entries],operations=['initialize','search','infer','warmup'],artifacts=[]))
        with policy.restricted_scope(sc):
            for case in entries:
                t=profit_core.ProfitTask(case,fold=0,role='validation');assert t.ins['nodes']==values[case]['nodes'];assert t.identity()['case']==case
            for case,role in [(next(iter(entries)),'train'),(next(iter(entries)),'test'),('xtw_n999_p100','validation')]:
                try:profit_core.ProfitTask(case,fold=0,role=role)
                except (ValueError,policy.ScopeViolation):pass
                else:raise AssertionError('outside scope accepted')
        checks.append('actual task/scope adapter resolves distinct declared cases and rejects wrong roles; no route evaluation')
        spec=importlib.util.spec_from_file_location('budget_check',HERE/'pilot_worker.py');worker=importlib.util.module_from_spec(spec);spec.loader.exec_module(worker)
        p=json.loads((HERE/'plan.json').read_text());worker.ARMS=('OFS_C','TAIL_PAIR','TAIL_TRIPLE','TAIL_LABELLED','ALNS')
        assert all(p[k]==v for k,v in worker.budget(p['cells']).items())
        assert len({c['id'] for c in p['cells']})==250
        assert set(Counter((i%5,c['arm']) for i,c in enumerate(p['cells'])).values())=={10}
        assert p['stage_limits']['load']['independent']==2000 and p['limits']['independent']==7242000
        checks.append('actual parent budget derives250 balanced cells, scaled stage pools and10 admission receipts plus one load')
        sys.path.insert(0,str(HERE/'report_runtime'))
        import canonical_split_runtime as runtime
        for attr,key in [('LIMITS','limits'),('STAGES','stage_limits'),('CELL','cell_limits'),('POST','post_limits'),('STATE_LIMIT','state_limits')]:getattr(runtime,attr).update(p[key])
        q=runtime.Pools(p['limits'],p['stage_limits']);q.begin('artificial_fail',domain='prep',limits=dict(prep_strict=1,independent=1,forward_attempts=0));q.route()
        try:q.route()
        except RuntimeError:pass
        else:raise AssertionError('request protection did not propagate')
        assert q.snapshot()['prep_strict']==1 and q.snapshot()['first_failure'];q.end()
        try:q.begin('next',domain='online',limits=p['cell_limits']['OFS_C'])
        except RuntimeError:pass
        else:raise AssertionError('next cell after failure started')
        checks.append('actual request protection saves charged count and stops next ticket; pools are not silently refilled')
        import report
        baseline={a:dict(mean=dict(net_benefit_U=30),positive_geometries=8,worst_geometry_U=-10) for a in report.ARMS if a!='TAIL_LABELLED'}
        assert all(report.gates(baseline).values());baseline['TAIL_PAIR']['mean']['net_benefit_U']=0
        assert not all(report.gates(baseline).values())
        checks.append('actual report gate rejects tie againstPAIR and keeps worst/coverage gates geometry-level')
        for path in HERE.glob('*.py'):py_compile.compile(str(path),cfile=str(tmp/(path.stem+'.pyc')),doraise=True)
        import dispatch
        with patch.object(dispatch,'HERE',tmp):
            first=dispatch.enter_recovery();second=dispatch.enter_recovery();assert first==second
        checks.append('actual dispatch shares one recovery/report deadline and all new entry modules compile')
    result=dict(status='LOCAL_ACCEPTANCE',checks=checks,count=len(checks),route_evaluations=0,weights_loaded=0,forwards=0,remote_connections=0)
    with (HERE/'LOCAL_ACCEPTANCE.json').open('x',encoding='utf-8') as f:json.dump(result,f,ensure_ascii=False,indent=2)
    print(json.dumps(result,ensure_ascii=False))
if __name__=='__main__':main()
