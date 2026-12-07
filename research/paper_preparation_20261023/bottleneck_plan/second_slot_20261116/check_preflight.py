"""Exercise registered scheduling, complete report fixtures and budget binding."""
import ast
import copy
import csv
import datetime as dt
import gzip
import importlib.util
import json
from pathlib import Path
import sys
import tempfile

ROOT=Path(__file__).resolve().parent
ONLINE=ROOT/'online'
sys.path.insert(0,str(ONLINE))
import report
import stage_plan
import timing_engine

def read(p): return json.loads(p.read_text(encoding='utf-8-sig'))
def put(p,v):
    p.parent.mkdir(parents=True,exist_ok=True)
    p.write_text(json.dumps(v),encoding='utf-8')

def main():
    checks={}
    for p in list(ONLINE.glob('*.py'))+list(ROOT.glob('*.py')): ast.parse(p.read_text(encoding='utf-8'))
    checks['python_syntax']=True
    budget=read(ROOT/'budget_request.json');auth=read(ROOT/'authorization.json')
    assert sum(budget['allocation_s'].values())==18100
    assert (dt.datetime.fromisoformat(auth['deadline_utc'])-dt.datetime.fromisoformat(auth['started_utc'])).total_seconds()==18100
    for phase,s in budget['stages'].items():
        matrix=list(csv.DictReader((ONLINE/f'matrix_{phase}.csv').open(encoding='utf-8')))
        assert len(matrix)==s['cells']
        assert sum(s['allocation'].values())==s['wall_s']
        assert s['cells']*64+s['allocation']['post']+s['allocation']['worker_overhead']==s['worker_s']
        assert s['shell_s']==s['worker_s']+30
        for k,v in s['pools'].items():
            assert v==s['load_limits'].get(k,0)+sum(s['cell_limits'][c['arm']].get(k,0)+s['post_limits'][c['arm']].get(k,0) for c in matrix)
    assert all(v==sum(s['pools'][k] for s in budget['stages'].values()) for k,v in budget['request_pools'].items())
    assert sum(budget['request_pools'].values())==budget['total_route_request_pools']
    assert {k:[list(w) for w in v] for k,v in timing_engine.WINDOWS.items()}==budget['policies']
    checks['windows_matrix_and_budget_binding']=True
    old=ROOT.parent/'economic_feedback_resume03_20261116/online'
    proposal=ROOT.parent/'feedback_followup_20261116/check_candidate.py'
    spec=importlib.util.spec_from_file_location('schedule_checks',proposal)
    test=importlib.util.module_from_spec(spec);spec.loader.exec_module(test)
    for policy,windows in timing_engine.WINDOWS.items():
        schedule,calls,best,current,clock=test.scenario(policy,[a+.05 for a,b in windows]+[59.5])
        assert calls==list(windows) and best is current and len(schedule.records)==len(windows)
    schedule,calls,*_=test.scenario('EARLY_SECOND',[31.])
    assert not calls and all(r['status']=='MISSED_WINDOW' for r in schedule.records)
    schedule,calls,*_=test.scenario('SPLIT',[29.05]);schedule.close()
    assert schedule.records[-1]['status']=='SEARCH_ENDED_BEFORE_WINDOW'
    def node(p,name): return ast.dump(next(n for n in ast.parse(p.read_text(encoding='utf-8')).body if isinstance(n,ast.FunctionDef) and n.name==name))
    assert node(ONLINE/'timing_engine.py','iterate_scheduled')==node(old/'timing_engine.py','iterate_scheduled')
    for name in ('feedback.py','timing_pipeline.py','kernel.py','reinsertion.py','swap_economic.py','pilot_worker.py'):
        assert (ONLINE/name).read_bytes()==(old/name).read_bytes()
    checks['scheduling_and_frozen_search']=True
    def blocks(phase,values):
        return {(f'XTW{i}',f'case{i}',s):{a:{'U':v} for a,v in values.items()} for i in range(9 if phase=='confirm' else 11) for s in report.SEEDS[phase]}
    positive={a:{f'XTW{i}' for i in range(11)} for a in ('SINGLE','EARLY_SECOND')}
    assert report.decision('screen',blocks('screen',dict(SPLIT=100,SINGLE=110,EARLY_SECOND=120)),positive)['selected']=='EARLY_SECOND'
    assert report.decision('screen',blocks('screen',dict(SPLIT=100,SINGLE=110,EARLY_SECOND=111)),positive)['selected']=='SINGLE'
    assert report.decision('screen',blocks('screen',dict(SPLIT=100,SINGLE=101,EARLY_SECOND=102)),positive)['decision']=='STOP_SCREEN'
    assert report.decision('screen',blocks('screen',dict(SPLIT=100,SINGLE=110,EARLY_SECOND=120)),{})['decision']=='STOP_SCREEN'
    for phase in ('dev','confirm'):
        data=blocks(phase,dict(ALNS=100,LATE=120,SELECTED=140))
        assert report.decision(phase,data)['decision']==('RUN_CONFIRMATION' if phase=='dev' else 'CONFIRMATION_SUPPORTED')
        for key in data:
            if key[2]==min(report.SEEDS[phase]):data[key]['SELECTED']['U']=90
        assert report.decision(phase,data)['decision'].startswith('STOP_')
    checks['selection_and_conditional_gates']=True
    with tempfile.TemporaryDirectory(prefix='second_slot_preflight_') as tmp:
        temp=Path(tmp);folder=temp/'screen';folder.mkdir()
        plan=stage_plan.stage_plan('screen',folder,0,dict(cpu=0,gpu=None,threads=1))
        assert len(plan['cells'])==66 and plan['selected_policy'] is None
        out=folder/'recovered/outputs';records=[]
        for cell in plan['cells']:
            cid=cell['id'];policy=cell['policy'];u={'SPLIT':100,'SINGLE':110,'EARLY_SECOND':120}[policy]
            score=dict(independently_audited=True,net_benefit_U=u,quality_loss_value_U=0,distance_km=0,refrigeration_cost_U=0,used_vehicles=1)
            calls=[dict(call=i,scheduled_start_s=a,scheduled_end_s=b,actual_start_s=a+.05,status='COMPLETE',skipped=False,feedback={'mode':'RESET_BOTH'},cache_cleared_after_call=True,gain_U=1,result={'history':[dict(score=score,elapsed_s=a+.1)]}) for i,(a,b) in enumerate(budget['policies'][policy],1)]
            terminal=dict(failure=None,selected_incumbent_in_budget=True,final=score,timing={'budget_s':60},history=[dict(elapsed_s=60)],feedback_mode='RESET_BOTH',timing_policy=policy,economic_calls=calls,distance_decomposition=dict(roundtrip_depot_km=0,customer_internal_km=0))
            assert report.validate_terminal(cell,terminal,plan)
            wrong=copy.deepcopy(terminal);wrong['economic_calls'][0]['scheduled_end_s']+=1
            assert not report.validate_terminal(cell,wrong,plan)
            late=copy.deepcopy(terminal);late['economic_calls'][0]['result']['history'][0]['elapsed_s']=61
            assert not report.validate_terminal(cell,late,plan)
            for p in (out/'cells'/cid/'controller.json',out/'cells'/cid/'receipt.json',out/'audit'/(cid+'_receipt.json')):put(p,{'status':'COMPLETE'})
            with gzip.open(out/'cells'/cid/'terminal.json.gz','wt',encoding='utf-8') as f:json.dump(terminal,f)
            records.extend(dict(kind=k,id=cid) for k in ('search','post'))
        records.extend(dict(kind='load',id='data_admission_'+c) for c in plan['derived_instances'])
        put(out/'completion.json',dict(status='COMPLETE',accounting=dict(status='PASS',records=records,known_receipt_totals={})))
        put(folder/'RECOVERY.json',dict(status='PASS',worker_exit=0))
        result=report.close(folder,'screen')
        assert result['status']=='COMPLETE' and result['valid']==66 and result['selected']=='EARLY_SECOND'
        dev=temp/'dev';dev.mkdir();original_read=stage_plan.read
        stage_plan.read=lambda p: {'policy':'SINGLE'} if p.name=='selected.json' else original_read(p)
        devplan=stage_plan.stage_plan('dev',dev,0,dict(cpu=0,gpu=None,threads=1));stage_plan.read=original_read
        assert len(devplan['cells'])==99 and all(c['policy']=='SINGLE' for c in devplan['cells'] if c['arm']=='SELECTED')
    checks['complete_66_cell_report_and_dev_binding']=True
    assert not any((ONLINE/p).exists() for p in ('screen','dev','confirm','selected.json'))
    assert not (ROOT/'campaign_start.json').exists()
    checks['fresh_single_submission']=True
    result=dict(status='PASS',utc=dt.datetime.now(dt.timezone.utc).isoformat(),checks=checks,real_route_evaluations=0,numerical_submissions=0)
    put(ROOT/'preflight.json',result);print(json.dumps(result,indent=2))

if __name__=='__main__':main()
