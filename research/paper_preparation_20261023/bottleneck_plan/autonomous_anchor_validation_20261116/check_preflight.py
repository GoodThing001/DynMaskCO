"""Validate frozen anchor identity, two-arm gates and complete accounting flow."""
import ast
import copy
import csv
import datetime as dt
import gzip
import importlib.util
import json
from pathlib import Path
import shutil
import sys
import tempfile

ROOT=Path(__file__).resolve().parent;FIRST=ROOT.parent/'autonomous_5h_20261116';ONLINE=ROOT/'online'
sys.path.insert(0,str(ONLINE))
import report
import stage_plan
def read(p):return json.loads(p.read_text(encoding='utf-8-sig'))
def put(p,v):p.parent.mkdir(parents=True,exist_ok=True);p.write_text(json.dumps(v),encoding='utf-8')

def main():
    checks={}
    for p in list(ROOT.glob('*.py'))+list(ONLINE.glob('*.py')):ast.parse(p.read_text(encoding='utf-8'))
    for name in read(ONLINE/'locked_modules.json'):assert (ONLINE/name).read_bytes()==(FIRST/'online'/name).read_bytes()
    checks['all_numerical_modules_identical_to_initial_anchor']=True
    b=read(ROOT/'budget_request.json');a=read(ROOT/'authorization.json')
    assert b==read(ONLINE/'budget_request.json') and sum(b['allocation_s'].values())==18000
    assert (dt.datetime.fromisoformat(a['deadline_utc'])-dt.datetime.fromisoformat(a['started_utc'])).total_seconds()==18000
    for phase,stage in b['stages'].items():
        rows=list(csv.DictReader((ONLINE/f'matrix_{phase}.csv').open(encoding='utf-8')))
        assert len(rows)==stage['cells'] and len({r['id'] for r in rows})==len(rows)
        assert {r['arm'] for r in rows}=={'ALNS','STANDARD'}
        assert {int(r['block_seed']) for r in rows}==report.SEEDS[phase]
        assert all(int(r['search_seed'])==10*int(r['block_seed']) and int(r['seconds'])==60 for r in rows)
        assert sum(stage['allocation'].values())==stage['wall_s']==b['allocation_s'][phase]
        assert stage['cells']*64+stage['allocation']['post']+stage['allocation']['worker_overhead']==stage['worker_s']
        assert stage['shell_s']==stage['worker_s']+30
        for k,v in stage['pools'].items():assert v==stage['load_limits'].get(k,0)+sum(stage['cell_limits'][r['arm']].get(k,0)+stage['post_limits'][r['arm']].get(k,0) for r in rows)
    assert sum(b['request_pools'].values())==1904576000
    assert 148753770+45290600+b['total_route_request_pools']==2098620370
    checks['same_absolute_deadline_all_potential_stages_and_request_budget']=True
    def blocks(phase,gain):return {(f'XTW{i}',f'case{i}',seed):{'ALNS':{'U':100},'STANDARD':{'U':100+gain}} for i in range(9 if phase=='confirm' else 11) for seed in report.SEEDS[phase]}
    for phase in ('screen','confirm'):
        data=blocks(phase,40);d=report.decision(phase,data)
        assert d['decision']==('RUN_CONFIRMATION' if phase=='screen' else 'CONFIRMATION_SUPPORTED')
        assert report.decision(phase,blocks(phase,20))['decision'].startswith('STOP_ANCHOR_')
        for key in data:
            if key[2]==min(report.SEEDS[phase]):data[key]['STANDARD']['U']=90
        assert report.decision(phase,data)['decision'].startswith('STOP_ANCHOR_')
    checks['development_and_confirmation_mean_geometry_seed_gates']=True
    with tempfile.TemporaryDirectory(prefix='anchor_preflight_') as tmp:
        tmp=Path(tmp);folder=tmp/'screen';folder.mkdir();plan=stage_plan.stage_plan('screen',folder,0,dict(cpu=0,gpu=None,threads=1));out=folder/'recovered/outputs';records=[]
        assert len(plan['cells'])==66 and plan['selected_variant'] is None
        for cell in plan['cells']:
            cid=cell['id'];enhanced=cell['arm']=='STANDARD'
            assert cell['variant']==cell['arm'] and cell['policy']==('SPLIT' if enhanced else None)
            score=dict(independently_audited=True,net_benefit_U=140 if enhanced else 100,quality_loss_value_U=0,distance_km=0,refrigeration_cost_U=0,used_vehicles=1)
            calls=[]
            if enhanced:
                for i,(start,end) in enumerate(b['policies']['SPLIT'],1):
                    continuation=dict(intervention='STANDARD',completed_iterations=100*i,before_temperature=1.,after_temperature=1.,reheated=False,
                        destroy_weights_before=[1,1,1],destroy_weights_after=[1,1,1],repair_weights_before=[1,1],repair_weights_after=[1,1],process_time_before_s=start,process_time_after_s=start+.1)
                    components=[dict(component=c,component_deadline_s=end,status='COMPLETE',counts={'strict_requests':1} if c=='native' else {'route_requests':1},gain_U=1) for c in ('native','long','rr','swap')]
                    calls.append(dict(call=i,scheduled_start_s=start,scheduled_end_s=end,actual_start_s=start+.05,status='COMPLETE',skipped=False,
                        feedback=dict(mode='RESET_BOTH',injected=True),cache_cleared_after_call=True,gain_U=1,continuation=continuation,
                        result=dict(recipe='FULL',records=components,history=[dict(score=score,elapsed_s=start+.1,component='native')])))
            terminal=dict(failure=None,selected_incumbent_in_budget=True,final=score,timing={'budget_s':60},history=[dict(elapsed_s=60)],variant=cell['variant'],
                feedback_mode='RESET_BOTH',timing_policy=cell['policy'],economic_calls=calls,distance_decomposition=dict(roundtrip_depot_km=0,customer_internal_km=0))
            assert report.validate_terminal(cell,terminal,plan)
            if enhanced:
                wrong=copy.deepcopy(terminal);wrong['economic_calls'][0]['continuation']['reheated']=True;assert not report.validate_terminal(cell,wrong,plan)
            for path in (out/'cells'/cid/'controller.json',out/'cells'/cid/'receipt.json',out/'audit'/(cid+'_receipt.json')):put(path,dict(status='COMPLETE'))
            with gzip.open(out/'cells'/cid/'terminal.json.gz','wt',encoding='utf-8') as f:json.dump(terminal,f)
            records.extend(dict(kind=k,id=cid) for k in ('search','post'))
        records.extend(dict(kind='load',id='data_admission_'+case) for case in plan['derived_instances'])
        put(out/'completion.json',dict(status='COMPLETE',accounting=dict(status='PASS',records=records,known_receipt_totals={})))
        put(folder/'RECOVERY.json',dict(status='PASS',worker_exit=0));result=report.close(folder,'screen')
        assert result['status']=='COMPLETE' and result['valid']==66 and result['decision']=='RUN_CONFIRMATION' and result['selected'] is None
        bad=tmp/'bad';bad.mkdir();shutil.copytree(folder/'recovered',bad/'recovered');put(bad/'plan.json',plan);put(bad/'RECOVERY.json',{'status':'PASS','worker_exit':0})
        d=read(bad/'recovered/outputs/completion.json');d['accounting']['records'].pop();put(bad/'recovered/outputs/completion.json',d)
        assert report.close(bad,'screen')['status']=='NOT_COMPLETE'
        spec=importlib.util.spec_from_file_location('writer',ROOT/'write_results.py');writer=importlib.util.module_from_spec(spec);spec.loader.exec_module(writer)
        writer.ROOT=tmp/'delivery';(writer.ROOT/'online').mkdir(parents=True);shutil.copytree(folder,writer.ROOT/'online/screen')
        put(writer.ROOT/'campaign_close.json',dict(status='COMPLETE',decision='STOP_ANCHOR_DEVELOPMENT',wall_used_s=100,remaining_s=17900,closed_utc='synthetic'))
        for name in ('autonomous_5h_20261116','autonomous_gain_scaled_20261116'):
            prior=read(ROOT.parent/name/'online/screen/summary.json');put(tmp/name/'online/screen/summary.json',prior)
        writer.main();assert 'STANDARD−ALNS' in (writer.ROOT/'RESULTS.md').read_text(encoding='utf-8')
        assert (tmp/'autonomous_5h_20261116/GOAL_RESULTS.md').exists()
    checks['complete_66_cell_report_missing_receipts_and_total_goal_report']=True
    assert not any((ONLINE/name).exists() for name in ('screen','confirm','selected.json'))
    assert not (ROOT/'campaign_start.json').exists()
    result=dict(status='PASS',utc=dt.datetime.now(dt.timezone.utc).isoformat(),checks=checks,real_route_evaluations=0,numerical_submissions=0)
    put(ROOT/'preflight.json',result);print(json.dumps(result,indent=2))
if __name__=='__main__':main()
