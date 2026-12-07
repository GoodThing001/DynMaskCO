"""Independent full-route replay, anytime audit and ten-method evidence export."""
import hashlib
import json
import math
from pathlib import Path
import subprocess
import sys

sys.path.insert(0,str(Path(__file__).resolve().parents[1]/'scripts'))
from project_paths import WORKSPACE_ROOT as ROOT,EXTENSION_ROOT as EXT,configure_imports
configure_imports(('static_profit',))
from profit_core import ProfitTask,verify_research_freeze

OUT=ROOT/'CC_Compare/results/ten_methods_20261021/run01'
OLD=ROOT/'CC_Compare/results/validation_baselines_20261021'
NEURAL=['AttentionModel','POMO','CaDA','DeepACO','RouteFinder','CaR']
CASES=['c205','c206','c207','c208']

def read(p):return json.loads(p.read_text(encoding='utf-8'))
def sha(p):return hashlib.sha256(p.read_bytes()).hexdigest()
def save(p,x):p.parent.mkdir(parents=True,exist_ok=True);p.write_text(json.dumps(x,ensure_ascii=False,indent=2,allow_nan=False)+'\n',encoding='utf-8')
def relative(p):return p.relative_to(ROOT).as_posix()

def enrich(task,routes,expected):
    score=task.evaluate(routes,audit=True)
    for k,v in score.items():
        if isinstance(v,bool):continue
        if k in expected and not math.isclose(v,expected[k],rel_tol=1e-11,abs_tol=1e-6):raise ValueError('score mismatch '+k)
    results=[task.route(tuple(r)) for r in routes]
    score.update(waiting_min=sum(s['wait'] for r in results for s in r.stops),
        vehicle_time_min=sum(r.returned-r.departure for r in results),
        nominal_value_U=task.model.price*sum(r[3] for r in task.ins['nodes']))
    assert math.isclose(score['equivalent_loss_cost_U'],score['quality_loss_value_U']+score['distance_km']+score['refrigeration_cost_U'],abs_tol=1e-6)
    schedule=[dict(route=list(r.route),departure=r.departure,returned=r.returned,stops=r.stops) for r in results]
    return score,schedule

def audit_result(path,method,batch):
    d=read(path);case=d['task']['case'].lower();assert case in CASES
    task=ProfitTask(case,fold=0,role='validation')
    assert d['task']['source_sha256']==task.identity()['source_sha256']
    if method in NEURAL:
        identity=read(path.parent/'identity.json');args=identity['arguments']
        receipt_path=Path(args['budget_receipt'])
        if not receipt_path.is_absolute():receipt_path=ROOT/receipt_path
        receipt=read(receipt_path);settings=receipt['settings']
        assert receipt['method']==method and receipt['fold']==0 and receipt['total']<=12
        assert settings['checkpoint_sha256']==d['checkpoint_sha256']
        assert settings['seconds']==args['seconds']==60 and settings['starts']==args['starts']==4
        assert settings['seed']==args['seed']==1000 and settings['backend']==args['device']=='cpu'
        assert settings['source']==identity['adapter_sha256']
    events=d.get('history',[]);before=-math.inf;timestamp=-1
    for e in events:
        enrich(task,e['routes'],e['score'])
        assert timestamp<=e['elapsed_s']<=60 and e['score']['net_benefit_U']>before
        before,timestamp=e['score']['net_benefit_U'],e['elapsed_s']
    for t in (1,10,60):
        expected=[e for e in events if e['elapsed_s']<=t];actual=d['anytime'][str(t)]
        if expected:assert actual['status']=='VALID' and actual['incumbent']==expected[-1]
        else:assert actual['status']=='NO_VALID_INCUMBENT'
    if d.get('selected_incumbent_in_budget'):
        assert events and events[-1]['routes']==d['routes']
        score,schedule=enrich(task,d['routes'],d['final'])
    else:score,schedule=None,None
    policy_best=d.get('policy_best')
    if policy_best:
        assert policy_best['elapsed_s']<=60
        enrich(task,policy_best['routes'],policy_best['score'])
    row=dict(method=method,case=case,batch=batch,status=d['status'],feasible=score is not None,
        final=score,routes=d.get('routes'),schedule=schedule,failure=d.get('failure'),
        valid_history_events=len(events),anytime=d['anytime'],timing=d['timing'],
        selected_origin=d.get('selected_origin','CLASSICAL_SEARCH'),
        policy_best=policy_best,evidence=relative(path),sha256=sha(path),
        objective='frozen full net benefit U',same_objective=True,formal_test=False)
    return row

def main():
    frozen=verify_research_freeze();prior=read(OLD/'comparison.json')
    assert sha(OLD/'MASKCO_对比方法_数据集与指标总表_v1.xlsx')=='2e1079174765b1fa2c8204457874e2195d81befeecc1b4a10b32b06fa642ea6f'
    status=read(OUT/'complete_epoch_process_status.json')
    assert set(status)==set(NEURAL) and all(x['exit_code']==0 for x in status.values())
    rows=[];pilots=[];training={};environments={};failures=[]
    for method in NEURAL:
        folder=OUT/method;train=folder/'train_full38';tc=read(train/'training_complete.json');ident=read(train/'identity.json')
        cp=train/'checkpoint.pt';assert sha(cp)==tc['checkpoint_sha256']
        assert tc['encoded_tensor_exact_match'] and tc['optimizer_restored'] and not tc['validation_used']
        hist=read(train/'training_history.json')
        assert len(hist)==38 and set(r['case'] for r in hist)==set(ident['train_cases'])
        for name,digest in ident['adapter_sha256'].items():assert sha(train/'source_at_run'/name)==digest
        for r,score in zip(tc['routes'],tc['scores']):
            task=ProfitTask(tc['train_case']['case'],fold=0,role='train');enrich(task,r,score)
        training[method]=dict(checkpoint=relative(cp),checkpoint_sha256=sha(cp),steps=38,
            unique_training_cases=38,training_cost_s=tc['elapsed_s'],parameters=tc['parameters'],
            nonzero_gradient_steps=sum(r['grad_norm']>0 for r in hist),changed_parameter_tensors=len(tc['changed_parameter_tensors']),
            improvement_head_updated=any('kopt_decoder' in k for k in tc['changed_parameter_tensors']) if method=='CaR' else None,
            identity=relative(train/'identity.json'),identity_sha256=sha(train/'identity.json'),
            source_snapshot=relative(train/'source_at_run'),reload_exact=True,optimizer_restored=True)
        completed_training=[]
        for prior_train in folder.glob('train*/training_complete.json'):
            td=read(prior_train)
            completed_training.append(dict(evidence=relative(prior_train),steps=td['steps'],elapsed_s=td['elapsed_s'],checkpoint_sha256=td['checkpoint_sha256']))
        training[method].update(completed_training_runs=completed_training,
            cumulative_completed_training_s=sum(r['elapsed_s'] for r in completed_training),
            failed_training_elapsed_s=None,
            training_command=ident.get('command'),validation_command=read(folder/'validation_full38_command.json')['command'])
        restoration=folder/'checkpoint_restoration_audit.json'
        if restoration.exists():training[method]['fresh_object_restoration_audit']=dict(evidence=relative(restoration),**read(restoration))
        for case in CASES:rows.append(audit_result(folder/'validation_full38'/(case+'.json'),method,'local CPU 1 core; fixed complete epoch 38'))
        if (folder/'validation01/validation_complete.json').exists():
            for case in CASES:pilots.append(audit_result(folder/'validation01'/(case+'.json'),method,'pilot32 retained; not selected by rank'))
        for fp in folder.glob('train*/failure.json'):
            failures.append(dict(method=method,evidence=relative(fp),sha256=sha(fp),**read(fp)))
    for method,label in [('ALNS','alns'),('VNS','vns')]:
        for case in CASES:rows.append(audit_result(OUT/method/'validation01'/(case+'_'+label+'.json'),method,'local CPU 1 core; fixed 60s'))
    # Recompute reference routes; no new checkpoint selection or configuration.
    references=[];controls=[]
    for r in prior['rows']:
        if r['method'] in ('maskco_base','directed_only'):
            task=ProfitTask(r['case'],fold=0,role='validation');score,schedule=enrich(task,r['routes'],r['final'])
            references.append(dict(r,method='MASKCO-base' if r['method']=='maskco_base' else 'Ours-D-candidate',
                final=score,schedule=schedule,reused=True,formal_test=False,
                interpretation='dev11 reference on other hardware/batch; D is candidate, not established winner'))
        if r['method'] in ('ortools','pyvrp'):
            assert not r['feasible'] and r['final'] is None
            task=ProfitTask(r['case'],fold=0,role='validation')
            try:task.evaluate(r['routes'],audit=True)
            except ValueError:pass
            else:raise ValueError('formerly invalid control unexpectedly feasible')
            controls.append(dict(r,method='OR-Tools' if r['method']=='ortools' else 'PyVRP',same_objective=False,formal_test=False))
    pins=read(ROOT/'CC_Compare/configs/SOURCE_PINS.json');methods=read(ROOT/'CC_Compare/configs/methods.json')['selected_by_user']
    qualification=[]
    for method in methods+['MASKCO-base','Ours-D-candidate']:
        pin=next((x for x in pins if x['method']==method),None)
        files=list((ROOT/'CC_Compare/models'/method).rglob('*')) if method in methods else []
        licenses=[dict(path=relative(p),sha256=sha(p)) for p in files if p.is_file() and p.name.upper().startswith(('LICENSE','COPYING'))]
        selected=[r for r in rows+references+controls if r['method']==method]
        metric=[r for r in selected if r.get('final') is not None]
        qualification.append(dict(method=method,counts_as_comparator=method in methods,
            source_downloaded=method!='VNS',source_pin=pin,licenses=licenses,
            original_paper_training_replicated=False,
            native_network_executed=method in NEURAL,native_entry_full_experiment=False,
            same_objective_adaptation_passed=method not in ['OR-Tools','PyVRP'],
            validation_completed=len(selected)==4,formal_comparison_qualified=False,formal_test_open=False,
            status='DISTANCE_CONTROL_INVALID_QUALITY' if method in ['OR-Tools','PyVRP'] else 'DEVELOPMENT_VALIDATION_AUDITED',
            training=training.get(method),valid_instances=len(metric),expected_instances=4,
            mean_net_benefit_U=sum(r['final']['net_benefit_U'] for r in metric)/4 if len(metric)==4 else None,
            mean_equivalent_loss_cost_U=sum(r['final']['equivalent_loss_cost_U'] for r in metric)/4 if len(metric)==4 else None))
    # Inventory packages without pip mutating or reinstalling inherited packages.
    code='import sys,json,importlib.metadata as m; print(json.dumps(dict(executable=sys.executable,version=sys.version,packages=sorted([(d.metadata["Name"],d.version) for d in m.distributions()]))))'
    for method in NEURAL+['ALNS_cpu','VNS_cpu']:
        executable=OUT/'envs'/method/'Scripts/python.exe'
        d=json.loads(subprocess.check_output([str(executable),'-B','-c',code],text=True))
        d['isolation']='method-specific writable venv overlay; read-only inherited clean_env packages; shared environment unmodified'
        save(OUT/'dependency_locks'/(method+'.json'),d)
        environments[method]=dict(path=relative(OUT/'dependency_locks'/(method+'.json')),sha256=sha(OUT/'dependency_locks'/(method+'.json')))
    budgets={m:read(OUT/'budget'/(m+'_full38.json'))['total'] for m in NEURAL}
    canonical={'alns':'ALNS','vns':'VNS','maskco_base':'MASKCO-base','directed_only':'Ours-D-candidate'}
    budgets.update({canonical[k]:v for k,v in read(OUT/'classical_budget.json')['total'].items()})
    assert all(v<=12 for v in budgets.values())
    verification_failures=[dict(evidence=relative(OUT/'checkpoint_audit_first_failure.json'),**read(OUT/'checkpoint_audit_first_failure.json'))] if (OUT/'checkpoint_audit_first_failure.json').exists() else []
    result=dict(study='ten_methods_20261021_run01',rows=rows,references=references,controls=controls,pilots=pilots,
        qualification=qualification,training=training,dependencies=environments,failures=failures,verification_failures=verification_failures,
        retained_original_failures=prior['failed_attempts'],retained_environment_failure=prior['environment_failure'],
        local_environment_failures=[dict(method=m,error='base Python venv ensurepip failed and inherited numpy unavailable; retained unused environment, successful clean_env overlay is separate') for m in ['ALNS','VNS']],
        source_pins=pins,dataset=prior['dataset'],folds=prior['folds'],neural_reference_hardware=prior['neural_hardware'],
        pilot_selection='fixed complete epoch 38 across all six methods; pilots retained and not selected by rank',
        validation_budget_total=budgets,scientific_freeze=frozen,scientific_freeze_after=verify_research_freeze(),
        independent_replayed_history_events=sum(r['valid_history_events'] for r in rows+pilots),
        formal_test_enabled=False,outer_test_cases_used=0,
        limitations=['one full training epoch only, no convergence claim','one validation geometry, development seed only',
            'all new runs explicitly local CPU, no GPU comparison claim','MASKCO-base/D historical reference batch differs',
            'OR-Tools and PyVRP retained as invalid distance controls','no formal method/checkpoint lock across four folds'])
    save(OUT/'comparison_v2.json',result)
    print(json.dumps(dict(qualification=[{k:r[k] for k in ['method','status','valid_instances','mean_net_benefit_U']} for r in qualification],budgets=budgets,history_events=result['independent_replayed_history_events'])))

if __name__=='__main__':main()
