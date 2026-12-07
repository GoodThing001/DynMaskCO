"""Check the executable timing, mechanism, paired gates and total budget."""
import ast
import copy
import csv
import datetime as dt
import gzip
import importlib.util
import json
import math
from pathlib import Path
import shutil
import subprocess
import sys
import tempfile

ROOT=Path(__file__).resolve().parent;ONLINE=ROOT/'online'
sys.path.insert(0,str(ONLINE))
import report
import stage_plan
import timing_engine
def read(p):return json.loads(p.read_text(encoding='utf-8-sig'))
def put(p,v):p.parent.mkdir(parents=True,exist_ok=True);p.write_text(json.dumps(v),encoding='utf-8')

def main():
    checks={}
    for p in list(ROOT.glob('*.py'))+list(ONLINE.glob('*.py')):ast.parse(p.read_text(encoding='utf-8'))
    checks['syntax']=True
    for name in ('check_gain_reheat.py',):
        result=subprocess.run([sys.executable,'-B','-X','utf8',str(ROOT/'candidate'/name)],capture_output=True,text=True,encoding='utf-8')
        (ROOT/(name+'.log')).write_text(result.stdout+result.stderr,encoding='utf-8')
        assert result.returncode==0,(name,result.stderr)
    checks['25_mechanism_unit_checks']=True
    for name in ('timing_engine.py',):assert (ONLINE/name).read_bytes()==(ROOT/'candidate'/name).read_bytes()
    for name in read(ONLINE/'locked_modules.json'):
        assert (ONLINE/name).exists()
        if name not in ('timing_engine.py','timing_pipeline.py','ejection_worker.py'):
            assert (ONLINE/name).read_bytes()==(ROOT.parent/'autonomous_5h_20261116/online'/name).read_bytes()
    checks['candidate_binding_and_frozen_components']=True
    budget=read(ROOT/'budget_request.json');auth=read(ROOT/'authorization.json')
    assert budget==read(ONLINE/'budget_request.json')
    assert sum(budget['allocation_s'].values())==18000
    assert (dt.datetime.fromisoformat(auth['deadline_utc'])-dt.datetime.fromisoformat(auth['started_utc'])).total_seconds()==18000
    assert {k:[list(x) for x in v] for k,v in timing_engine.WINDOWS.items()}==budget['policies']
    for phase,s in budget['stages'].items():
        rows=list(csv.DictReader((ONLINE/f'matrix_{phase}.csv').open(encoding='utf-8')))
        assert len(rows)==s['cells'] and len({r['id'] for r in rows})==len(rows)
        assert set(int(r['block_seed']) for r in rows)==report.SEEDS[phase]
        assert set(r['arm'] for r in rows)==report.ARMS[phase]
        assert all(int(r['seconds'])==60 and int(r['search_seed'])==int(r['block_seed'])*10 for r in rows)
        assert sum(s['allocation'].values())==s['wall_s']==budget['allocation_s'][phase]
        assert s['cells']*64+s['allocation']['post']+s['allocation']['worker_overhead']==s['worker_s']
        assert s['shell_s']==s['worker_s']+30
        for k,v in s['pools'].items():assert v==s['load_limits'].get(k,0)+sum(s['cell_limits'][c['arm']].get(k,0)+s['post_limits'][c['arm']].get(k,0) for c in rows)
    assert all(v==sum(s['pools'][k] for s in budget['stages'].values()) for k,v in budget['request_pools'].items())
    assert sum(budget['request_pools'].values())==budget['total_route_request_pools']==2537441600
    checks['matrix_windows_and_18000_second_budget']=True
    def blocks(phase,values):return {(f'XTW{i}',f'case{i}',seed):{a:{'U':v} for a,v in values.items()} for i in range(6 if phase=='screen' else (9 if phase=='confirm' else 11)) for seed in report.SEEDS[phase]}
    positive={'GAIN_REHEAT':{f'XTW{i}' for i in range(6)}}
    assert report.decision('screen',blocks('screen',dict(STANDARD=100,REHEAT=110,GAIN_REHEAT=120)),positive)['selected']=='GAIN_REHEAT'
    assert report.decision('screen',blocks('screen',dict(STANDARD=100,REHEAT=120,GAIN_REHEAT=110)),positive)['decision']=='STOP_SCREEN'
    assert report.decision('screen',blocks('screen',dict(STANDARD=100,REHEAT=100,GAIN_REHEAT=101)),positive)['decision']=='STOP_SCREEN'
    assert report.decision('screen',blocks('screen',dict(STANDARD=100,REHEAT=110,GAIN_REHEAT=120)),{})['decision']=='STOP_SCREEN'
    for phase in ('dev','confirm'):
        data=blocks(phase,dict(ALNS=100,STANDARD=120,SELECTED=140))
        assert report.decision(phase,data)['decision']==('RUN_CONFIRMATION' if phase=='dev' else 'CONFIRMATION_SUPPORTED')
        for key in data:
            if key[2]==min(report.SEEDS[phase]):data[key]['SELECTED']['U']=90
        assert report.decision(phase,data)['decision'].startswith('STOP_')
    checks['fixed_preference_seed_stability_and_conditional_gates']=True
    with tempfile.TemporaryDirectory(prefix='a5_preflight_') as temp:
        temp=Path(temp);folder=temp/'screen';folder.mkdir()
        plan=stage_plan.stage_plan('screen',folder,0,dict(cpu=0,gpu=None,threads=1));out=folder/'recovered/outputs';records=[]
        assert plan['selected_variant'] is None and len(plan['cells'])==36
        assert set(plan['derived_instances'])=={c['case'] for c in plan['cells']}
        for cell in plan['cells']:
            cid=cell['id'];variant=cell['variant'];u={'STANDARD':100,'REHEAT':110,'GAIN_REHEAT':120}[variant]
            score=dict(independently_audited=True,net_benefit_U=u,quality_loss_value_U=0,distance_km=0,refrigeration_cost_U=0,used_vehicles=1)
            calls=[]
            for i,(a,b) in enumerate(budget['policies']['SPLIT'],1):
                reheat=variant in ('REHEAT','GAIN_REHEAT') and i==1;recipe='FULL'
                continuation=dict(intervention=variant if variant in ('REHEAT','GAIN_REHEAT') else 'STANDARD',completed_iterations=100*i,
                    before_temperature=1.,after_temperature=2. if reheat else 1.,reheated=reheat,
                    destroy_weights_before=[1,1,1],destroy_weights_after=[1,1,1],repair_weights_before=[1,1],repair_weights_after=[1,1],
                    process_time_before_s=a,process_time_after_s=a+.1)
                if variant=='GAIN_REHEAT':
                    target=1/math.log(2) if reheat else 1.
                    continuation.update(base_reset_temperature=2.,target_temperature=target,economic_gain_U=1.,acceptance_probability_scale=.5,after_temperature=target)
                component_records=[dict(component=c,component_deadline_s=b-.30 if recipe=='RR_RESERVE' and c=='long' else b,status='COMPLETE',counts={'route_requests':1},gain_U=1) for c in ('native','long','rr','swap')]
                calls.append(dict(call=i,scheduled_start_s=a,scheduled_end_s=b,actual_start_s=a+.05,status='COMPLETE',skipped=False,
                    feedback=dict(mode='RESET_BOTH',injected=True),cache_cleared_after_call=True,gain_U=1,continuation=continuation,
                    result=dict(recipe=recipe,records=component_records,history=[dict(score=score,elapsed_s=a+.1,component='native')])))
            terminal=dict(failure=None,selected_incumbent_in_budget=True,final=score,timing={'budget_s':60},history=[dict(elapsed_s=60)],
                variant=variant,feedback_mode='RESET_BOTH',timing_policy='SPLIT',economic_calls=calls,distance_decomposition=dict(roundtrip_depot_km=0,customer_internal_km=0))
            assert report.validate_terminal(cell,terminal,plan)
            wrong=copy.deepcopy(terminal);wrong['economic_calls'][0]['scheduled_end_s']+=1;assert not report.validate_terminal(cell,wrong,plan)
            wrong=copy.deepcopy(terminal);wrong['economic_calls'][1]['continuation']['reheated']=True;assert not report.validate_terminal(cell,wrong,plan)
            wrong=copy.deepcopy(terminal);wrong['economic_calls'][0]['result']['records'][1]['component_deadline_s']-=.1;assert not report.validate_terminal(cell,wrong,plan)
            for path in (out/'cells'/cid/'controller.json',out/'cells'/cid/'receipt.json',out/'audit'/(cid+'_receipt.json')):put(path,{'status':'COMPLETE'})
            with gzip.open(out/'cells'/cid/'terminal.json.gz','wt',encoding='utf-8') as f:json.dump(terminal,f)
            records.extend(dict(kind=k,id=cid) for k in ('search','post'))
        records.extend(dict(kind='load',id='data_admission_'+case) for case in plan['derived_instances'])
        put(out/'completion.json',dict(status='COMPLETE',accounting=dict(status='PASS',records=records,known_receipt_totals={})))
        put(folder/'RECOVERY.json',dict(status='PASS',worker_exit=0))
        result=report.close(folder,'screen');assert result['status']=='COMPLETE' and result['valid']==36 and result['selected']=='GAIN_REHEAT'
        bad=temp/'bad';bad.mkdir();shutil.copytree(folder/'recovered',bad/'recovered');put(bad/'plan.json',plan);put(bad/'RECOVERY.json',{'status':'PASS','worker_exit':0})
        d=read(bad/'recovered/outputs/completion.json');d['accounting']['records'].pop();put(bad/'recovered/outputs/completion.json',d)
        assert report.close(bad,'screen')['status']=='NOT_COMPLETE'
        dev=temp/'dev';dev.mkdir();original=stage_plan.read
        stage_plan.read=lambda p:{'variant':'GAIN_REHEAT'} if p.name=='selected.json' else original(p)
        devplan=stage_plan.stage_plan('dev',dev,0,dict(cpu=0,gpu=None,threads=1));stage_plan.read=original
        assert len(devplan['cells'])==66 and all(c['variant']=='GAIN_REHEAT' and c['policy']=='SPLIT' for c in devplan['cells'] if c['arm']=='SELECTED')
        alns=next(c for c in devplan['cells'] if c['arm']=='ALNS')
        t=dict(failure=None,selected_incumbent_in_budget=True,final={'independently_audited':True},timing={'budget_s':60},history=[{'elapsed_s':60}])
        assert report.validate_terminal(alns,t,devplan)
        spec=importlib.util.spec_from_file_location('result_writer',ROOT/'write_results.py');writer=importlib.util.module_from_spec(spec);spec.loader.exec_module(writer)
        writer.ROOT=temp/'delivery';(writer.ROOT/'online').mkdir(parents=True);shutil.copytree(folder,writer.ROOT/'online/screen')
        put(writer.ROOT/'campaign_close.json',dict(status='COMPLETE',decision='STOP_SCREEN',wall_used_s=100,remaining_s=17900,closed_utc='synthetic'))
        prior=temp/'autonomous_5h_20261116/online/screen/summary.json';put(prior,dict(request_totals={'core_strict':1}))
        writer.main();assert 'GAIN_REHEAT' in (writer.ROOT/'RESULTS.md').read_text(encoding='utf-8')
    checks['full_report_receipts_mechanisms_dev_binding_and_result_delivery']=True
    assert not any((ONLINE/p).exists() for p in ('screen','dev','confirm','selected.json'))
    assert not (ROOT/'campaign_start.json').exists()
    checks['no_existing_numerical_submission']=True
    result=dict(status='PASS',utc=dt.datetime.now(dt.timezone.utc).isoformat(),checks=checks,real_route_evaluations=0,numerical_submissions=0)
    put(ROOT/'preflight.json',result);print(json.dumps(result,indent=2))

if __name__=='__main__':main()
