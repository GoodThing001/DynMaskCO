"""Validate registered windows and apply the second-slot progression gates."""
from collections import Counter, defaultdict
import csv
import gzip
import json
import math

import online_report_base as base
from contract import read
from stage_plan import save

EPS=1e-7
ARMS={'screen':{'STANDARD','REHEAT','GAIN_REHEAT'},'dev':{'ALNS','STANDARD','SELECTED'},'confirm':{'ALNS','STANDARD','SELECTED'}}
SEEDS={'screen':{21900,21901},'dev':{22000,22001},'confirm':{22100,22101}}


def decision(phase,blocks,positive=None):
    geos=6 if phase=='screen' else (9 if phase=='confirm' else 11)
    seeds=SEEDS[phase]
    if len(blocks)!=geos*len(seeds) or {k[2] for k in blocks}!=seeds or len({k[0] for k in blocks})!=geos:
        raise ValueError('Incomplete registered geometries and seeds')
    if any(set(arms)!=ARMS[phase] for arms in blocks.values()):
        raise ValueError('Incomplete paired arms')
    pairs=([('GAIN_REHEAT','GAIN_REHEAT','STANDARD'),('REHEAT','REHEAT','STANDARD'),('GAIN_MINUS_REHEAT','GAIN_REHEAT','REHEAT')] if phase=='screen' else
           [('ALNS','SELECTED','ALNS'),('STANDARD','SELECTED','STANDARD'),('STANDARD_ALNS','STANDARD','ALNS')])
    def metrics(data):return {name:base.stats(base.comparisons(data,left,right)) for name,left,right in pairs}
    effects=metrics(blocks)
    by_seed={str(seed):metrics({k:v for k,v in blocks.items() if k[2]==seed}) for seed in sorted(seeds)}
    selected=None
    if phase=='screen':
        positive=positive or {};checks={}
        item=effects['GAIN_REHEAT'];old=effects['GAIN_MINUS_REHEAT']
        checks['GAIN_REHEAT']=dict(mean_ge5=item['mean']['U']>=5,improved_ge4=item['improved']>=4,
            each_seed_positive=all(v['GAIN_REHEAT']['mean']['U']>0 for v in by_seed.values()),
            worst_ge_minus25=item['worst']>=-25,positive_geometries_ge3=len(positive.get('GAIN_REHEAT',[]))>=3)
        checks['VS_ORIGINAL_REHEAT']=dict(mean_nonnegative=old['mean']['U']>=0,improved_ge3=old['improved']>=3,
            each_seed_nonnegative=all(v['GAIN_MINUS_REHEAT']['mean']['U']>=0 for v in by_seed.values()),
            worst_ge_minus25=old['worst']>=-25)
        selected='GAIN_REHEAT' if all(v for group in checks.values() for v in group.values()) else None
        verdict='RUN_DEVELOPMENT' if selected else 'STOP_SCREEN'
    else:
        confirm=phase=='confirm';alns,control=effects['ALNS'],effects['STANDARD']
        checks=dict(alns_mean=alns['mean']['U']>=25,alns_geometries=alns['improved']>=(7 if confirm else 8),
            each_seed_positive=all(s['ALNS']['mean']['U']>0 for s in by_seed.values()),
            standard_mean=control['mean']['U']>0 if confirm else control['mean']['U']>=5,
            standard_geometries=control['improved']>=6,standard_worst=control['worst']>=-25,
            each_seed_standard_positive=all(s['STANDARD']['mean']['U']>0 for s in by_seed.values()))
        if confirm:checks['alns_interval']=alns['interval'][0]>0
        verdict=('CONFIRMATION_SUPPORTED' if confirm else 'RUN_CONFIRMATION') if all(checks.values()) else ('STOP_CONFIRMATION' if confirm else 'STOP_DEVELOPMENT')
    return dict(decision=verdict,selected=selected,comparisons=effects,by_seed=by_seed,checks=checks,
        positive_geometries={k:sorted(v) for k,v in (positive or {}).items()},
        method_final=False,publication_ready=False,interpretation='paired complete 60-second mechanism variants')


def validate_terminal(cell,t,plan):
    seconds=cell['seconds']
    if (t['failure'] or not t['selected_incumbent_in_budget'] or not t['final']['independently_audited']
        or t['timing']['budget_s']!=seconds or any(not 0<=h['elapsed_s']<=seconds for h in t['history'])):
        return False
    policy=cell['policy']
    calls=t.get('economic_calls',[])
    if policy is None: return cell['arm']=='ALNS' and not calls
    windows=plan['timing_contract']['policy_windows'][policy]
    if t.get('variant')!=cell['variant'] or t.get('feedback_mode')!='RESET_BOTH' or t.get('timing_policy')!=policy or len(calls)!=len(windows):
        return False
    for index,(call,(begin,end)) in enumerate(zip(calls,windows),1):
        if call.get('call')!=index or (call.get('scheduled_start_s'),call.get('scheduled_end_s'))!=(begin,end):
            return False
        continuation=call.get('continuation',{})
        intervention=cell['variant'] if cell['variant'] in ('REHEAT','GAIN_REHEAT') else 'STANDARD'
        reheated=intervention in ('REHEAT','GAIN_REHEAT') and index==1 and call['status']=='COMPLETE' and bool(call.get('feedback',{}).get('injected'))
        if (continuation.get('intervention')!=intervention or continuation.get('reheated')!=reheated
            or continuation.get('completed_iterations',-1)<0
            or continuation.get('before_temperature',0)<=0 or continuation.get('after_temperature',0)<=0
            or continuation.get('destroy_weights_before')!=continuation.get('destroy_weights_after')
            or continuation.get('repair_weights_before')!=continuation.get('repair_weights_after')
            or continuation.get('process_time_after_s',-1)<continuation.get('process_time_before_s',0)):
            return False
        if not reheated and continuation['before_temperature']!=continuation['after_temperature']:
            return False
        if intervention=='GAIN_REHEAT':
            if continuation.get('acceptance_probability_scale')!=0.5 or continuation.get('economic_gain_U')!=call.get('gain_U'):
                return False
            target=max(continuation['before_temperature'],min(continuation['base_reset_temperature'],call['gain_U']/math.log(2))) if reheated else continuation['before_temperature']
            if abs(continuation.get('target_temperature',-1)-target)>1e-8 or abs(continuation['after_temperature']-target)>1e-8:return False
        if call['status']=='COMPLETE':
            if call.get('skipped') or not begin<=call['actual_start_s']<end:
                return False
            if call.get('feedback',{}).get('mode')!='RESET_BOTH' or not call.get('cache_cleared_after_call'):
                return False
            if any(not h['score']['independently_audited'] or not call['actual_start_s']<=h['elapsed_s']<=end
                   for h in call['result']['history']): return False
            recipe='RR_RESERVE' if cell['variant']=='RR_RESERVE' else 'FULL'
            if call['result'].get('recipe')!=recipe:return False
            for component in call['result']['records']:
                registered=end-0.30 if recipe=='RR_RESERVE' and component['component']=='long' else end
                if abs(component['component_deadline_s']-registered)>1e-8:return False
            if recipe=='RR_RESERVE' and any(h.get('component')=='long' and h['elapsed_s']>end-0.30 for h in call['result']['history']):return False
        elif call['status'] not in ('MISSED_WINDOW','SEARCH_ENDED_BEFORE_WINDOW') or not call.get('skipped'):
            return False
    return True


def close(folder,phase):
    plan=read(folder/'plan.json');recovery=read(folder/'RECOVERY.json')
    out=folder/'recovered/outputs'
    completion=read(out/'completion.json') if (out/'completion.json').exists() else {}
    failure=read(out/'failure.json') if (out/'failure.json').exists() else {}
    accounting=completion.get('accounting',{})
    expected={(k,c['id']) for k in ('search','post') for c in plan['cells']}
    expected|={('load','data_admission_'+case) for case in plan['derived_instances']}
    records=accounting.get('records',[])
    actual={(r['kind'],r['id']) for r in records}
    blocks=defaultdict(dict);positive=defaultdict(set);rows=[]
    for cell in plan['cells']:
        cid=cell['id'];path=out/'cells'/cid
        row={k:cell[k] for k in ('id','case','geometry','block_seed','arm','policy','variant')}
        row['status']='NOT_COMPLETE' if path.exists() else 'NOT_STARTED'
        receipts=[path/'controller.json',path/'receipt.json',out/'audit'/(cid+'_receipt.json')]
        if all(p.exists() and read(p)['status']=='COMPLETE' for p in receipts):
            with gzip.open(path/'terminal.json.gz','rt',encoding='utf-8') as stream: t=json.load(stream)
            if validate_terminal(cell,t,plan):
                calls=t.get('economic_calls',[])
                data=base.scores(t['final'],t['distance_decomposition'],[])
                blocks[(cell['geometry'],cell['case'],cell['block_seed'])][cell['arm']]=data
                if sum(c.get('gain_U',0) for c in calls)>EPS: positive[cell['arm']].add(cell['geometry'])
                row.update(status='COMPLETE',**data,completed_calls=sum(c['status']=='COMPLETE' for c in calls),
                    missed_calls=sum(bool(c.get('skipped')) for c in calls))
        rows.append(row)
    valid=sum(r['status']=='COMPLETE' for r in rows)
    passed=(valid==len(plan['cells']) and completion.get('status')=='COMPLETE' and not failure
            and recovery['status']=='PASS' and recovery['worker_exit']==0
            and accounting.get('status')=='PASS' and actual==expected and len(records)==len(expected))
    result=dict(status='COMPLETE' if passed else 'NOT_COMPLETE',decision='NOT_COMPLETE',selected=None,
        valid=valid,expected=len(rows),accounting=accounting.get('status','UNKNOWN'),
        request_totals=accounting.get('known_receipt_totals'),ledger=(completion or failure).get('ledger'),
        worker_exit=recovery['worker_exit'],failure=failure.get('error'),missing_receipts=sorted(expected-actual))
    if passed: result.update(decision(phase,blocks,positive))
    fields=list(dict.fromkeys(k for row in rows for k in row))
    with (folder/'matrix_status.csv').open('x',encoding='utf-8',newline='') as f:
        writer=csv.DictWriter(f,fieldnames=fields);writer.writeheader();writer.writerows(rows)
    save(folder/'summary.json',result)
    return result
