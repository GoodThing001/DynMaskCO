"""Validate registered windows and apply the second-slot progression gates."""
from collections import Counter, defaultdict
import csv
import gzip
import json

import online_report_base as base
from contract import read
from stage_plan import save

EPS=1e-7
ARMS={'screen':{'ALNS','STANDARD'},'confirm':{'ALNS','STANDARD'}}
SEEDS={'screen':{22200,22201,22202},'confirm':{22300,22301,22302}}

def decision(phase,blocks,positive=None):
    geos=9 if phase=='confirm' else 11;seeds=SEEDS[phase]
    if len(blocks)!=geos*len(seeds) or {k[2] for k in blocks}!=seeds or len({k[0] for k in blocks})!=geos:
        raise ValueError('Incomplete registered geometries and seeds')
    if any(set(arms)!=ARMS[phase] for arms in blocks.values()):raise ValueError('Incomplete paired arms')
    def metric(data):return base.stats(base.comparisons(data,'STANDARD','ALNS'))
    effect=metric(blocks);by_seed={str(seed):{'ALNS':metric({k:v for k,v in blocks.items() if k[2]==seed})} for seed in sorted(seeds)}
    checks=dict(mean_ge25=effect['mean']['U']>=25,improved_ge7_of9=effect['improved']>=7) if phase=='confirm' else dict(mean_ge25=effect['mean']['U']>=25,improved_ge8_of11=effect['improved']>=8)
    checks['each_seed_positive']=all(v['ALNS']['mean']['U']>0 for v in by_seed.values())
    if phase=='confirm':checks['interval_lower_positive']=effect['interval'][0]>0
    verdict=('CONFIRMATION_SUPPORTED' if phase=='confirm' else 'RUN_CONFIRMATION') if all(checks.values()) else ('STOP_ANCHOR_CONFIRMATION' if phase=='confirm' else 'STOP_ANCHOR_DEVELOPMENT')
    return dict(decision=verdict,selected=None,comparisons={'ALNS':effect},by_seed=by_seed,checks=checks,
        positive_geometries={k:sorted(v) for k,v in (positive or {}).items()},anchor_validation=True,
        fixed_anchor='FULL_RESET_BOTH_SPLIT',method_final=False,publication_ready=False,
        interpretation='fixed initial economic ALNS anchor versus simultaneous ALNS; no new mechanism selected')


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
        intervention='REHEAT' if cell['variant']=='REHEAT' else 'STANDARD'
        reheated=intervention=='REHEAT' and index==1 and call['status']=='COMPLETE' and bool(call.get('feedback',{}).get('injected'))
        if (continuation.get('intervention')!=intervention or continuation.get('reheated')!=reheated
            or continuation.get('completed_iterations',-1)<0
            or continuation.get('before_temperature',0)<=0 or continuation.get('after_temperature',0)<=0
            or continuation.get('destroy_weights_before')!=continuation.get('destroy_weights_after')
            or continuation.get('repair_weights_before')!=continuation.get('repair_weights_after')
            or continuation.get('process_time_after_s',-1)<continuation.get('process_time_before_s',0)):
            return False
        if not reheated and continuation['before_temperature']!=continuation['after_temperature']:
            return False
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
