"""Evidence-only CONFIRM aggregation and fee reconstruction."""
from collections import defaultdict
import csv
import json
import math
from pathlib import Path
import statistics
from canonical_split_runtime import read,write,KEYS,POOLS,LIMITS,cell_limits


METRICS=('net_benefit_U','quality_loss_U','roundtrip_depot_km',
         'customer_internal_km','refrigeration_U','vehicles')

def development_decision(matrix,records,*,accounting_closed,out):
    expected={c['id']:c for c in matrix};observed={};bad=[]
    for record in records:
        if record['id'] not in expected or record['id'] in observed:bad.append(record['id'])
        observed[record['id']]=record
    missing=sorted(set(expected)-set(observed))
    for rid,record in observed.items():
        if (record['status']!='COMPLETE' or record['audit_complete'] is not True
            or record['credited_seconds']!=60 or record['accepted_after_deadline']!=0
            or type(record['U']) not in (int,float) or not math.isfinite(record['U'])):
            bad.append(rid)
    if missing or bad or not accounting_closed or len(matrix)!=304:
        return dict(status='NOT_COMPLETE',decision='NOT_COMPLETE',missing=missing,
                    invalid=bad,accounting_closed=accounting_closed)
    lookup={};geometry={};mechanism={arm:dict(calls=0,accepted=0,truncated=0,
        full_candidates=0,feasible_full_candidates=0,call_seconds=0.,
        changed_receivers=0) for arm in ('S_C','M','J','ALNS')}
    for cell in matrix:
        result=read(Path(out)/'cells'/cell['id']/'terminal.json.gz')
        score=result['final'];distance=result['distance_decomposition'];arm=cell['arm']
        if not math.isclose(score['net_benefit_U'],observed[cell['id']]['U'],rel_tol=0,abs_tol=1e-7):
            raise ValueError('audit/terminal benefit differs')
        lookup[cell['case'],cell['search_seed'],arm]=dict(
            net_benefit_U=score['net_benefit_U'],
            quality_loss_U=score['quality_loss_value_U'],
            roundtrip_depot_km=distance['roundtrip_depot_km'],
            customer_internal_km=distance['customer_internal_km'],
            refrigeration_U=score['refrigeration_cost_U'],
            vehicles=score['used_vehicles'])
        geometry[cell['case']]=cell['geometry']
        if arm in ('M','J'):
            ordinals=[event['ordinal'] for event in result['split']['dispersal_events']]
            if ordinals != list(range(1,len(ordinals)+1)) or len(ordinals)>8:
                raise ValueError('dispersal event ordinal identity')
            for event in result['split']['dispersal_events']:
                mechanism[arm]['calls'] += int(event['invoked'])
                mechanism[arm]['accepted'] += int(event['accepted'])
                mechanism[arm]['truncated'] += int(event['truncated'])
                mechanism[arm]['full_candidates'] += event['full_candidates']
                mechanism[arm]['feasible_full_candidates'] += event['feasible_full_candidates']
                mechanism[arm]['call_seconds'] += event['elapsed_s']
                mechanism[arm]['changed_receivers'] += event['changed_receivers']
    cases=sorted(geometry)
    if len(cases)!=38 or set(geometry.values())!={'R','RC'}:
        return dict(status='NOT_COMPLETE',decision='NOT_COMPLETE',reason='case identity')
    per_case=[]
    for case in cases:
        row=dict(case=case,geometry=geometry[case])
        for arm in ('S_C','M','J','ALNS'):
            for field in METRICS:
                row[f'{arm}_{field}']=statistics.fmean(lookup[case,seed,arm][field]
                                                       for seed in (8300,8301))
        for label,other in (('M_minus_C','S_C'),('M_minus_J','J'),
                            ('M_minus_ALNS','ALNS'),('C_minus_ALNS','ALNS')):
            left='S_C' if label=='C_minus_ALNS' else 'M'
            for field in METRICS:
                row[f'{label}_{field}']=row[f'{left}_{field}']-row[f'{other}_{field}']
        per_case.append(row)
    comparisons={}
    for label in ('M_minus_C','M_minus_J','M_minus_ALNS','C_minus_ALNS'):
        by_geometry={g:{field:statistics.fmean(row[f'{label}_{field}']
                            for row in per_case if row['geometry']==g)
                        for field in METRICS} for g in ('R','RC')}
        comparisons[label]=dict(by_geometry=by_geometry,
            RC_positive_cases=sum(row[f'{label}_net_benefit_U']>0 for row in per_case
                                  if row['geometry']=='RC'),
            RC_worst_case_U=min(row[f'{label}_net_benefit_U'] for row in per_case
                                if row['geometry']=='RC'))
    mc=comparisons['M_minus_C'];mj=comparisons['M_minus_J']
    checks=dict(RC_net_ge25=mc['by_geometry']['RC']['net_benefit_U']>=25,
        RC_positive_cases_ge8=mc['RC_positive_cases']>=8,
        RC_worst_ge_minus25=mc['RC_worst_case_U']>=-25,
        RC_M_minus_J_positive=mj['by_geometry']['RC']['net_benefit_U']>0,
        RC_depot_le_minus25=mc['by_geometry']['RC']['roundtrip_depot_km']<=-25,
        RC_vehicles_decreased=mc['by_geometry']['RC']['vehicles']<0,
        R_net_ge_minus10=mc['by_geometry']['R']['net_benefit_U']>=-10,
        matrix_audit_cost_complete=True)
    return dict(status='COMPLETE',decision='PROPOSE_INDEPENDENT_CONFIRMATION' if all(checks.values())
                else 'STOP_FIXED_RECIPE',checks=checks,comparisons=comparisons,
                mechanism=mechanism,per_case=per_case,
                aggregation='paired seeds within case; cases equal within RC/R; no cross-geometry primary average')

def reconstruct(outputs,aggregate,plan=None):
    outputs=Path(outputs);issues=[];proof=[];totals={k:0 for k in KEYS};producer_totals={k:0 for k in KEYS};seen=set()
    path=outputs/'receipts.jsonl'
    if not path.exists():return dict(status='UNKNOWN',issues=['receipts absent'],known_receipt_totals=None,producer_totals=None,records=[])
    for number,line in enumerate(path.read_text(encoding='utf-8').splitlines(),1):
        try:r=json.loads(line);kind,rid=r['kind'],r['id'];cost=r['cost']
        except (ValueError,KeyError,TypeError) as exc:issues.append(f'receipt {number} invalid: {exc}');continue
        if not isinstance(cost,dict):issues.append(f'receipt {number}: UNKNOWN cost object');continue
        token=(kind,rid)
        if token in seen:issues.append('duplicate receipt '+str(token));continue
        seen.add(token)
        known=True
        for key in KEYS:
            if key not in cost or type(cost[key]) is not int or cost[key]<0:issues.append(f'{token}: UNKNOWN receipt {key}');known=False
            else:totals[key]+=cost[key]
        if known and plan is not None:
            cap={k:0 for k in KEYS}
            if kind=='load':cap.update(prep_strict=20000,independent=1000,forward_attempts=2)
            elif kind=='post':cap.update(post_closing_strict=20000,independent=20000)
            elif kind=='search':
                candidates=[c for c in plan['cells'] if c['id']==rid]
                if len(candidates)!=1:issues.append(f'{token}: unknown declared slot')
                else:cap.update(cell_limits(candidates[0]['arm']))
            if any(cost[k]>cap[k] for k in KEYS):issues.append(f'{token}: per-operation budget exceeded')
        file=outputs/'loads'/(rid+'.json') if kind=='load' else outputs/'cells'/rid/'receipt.json' if kind=='search' else outputs/'audit'/(rid+'_receipt.json') if kind=='post' else None
        record=dict(kind=kind,id=rid,producer=str(file),status='UNKNOWN')
        if file is None or not file.exists():issues.append(f'{token}: UNKNOWN missing producer');proof.append(record);continue
        try:p=read(file)
        except (OSError,ValueError) as exc:issues.append(f'{token}: UNKNOWN unreadable producer {exc}');proof.append(record);continue
        if 'cost' not in p or p['cost']!=cost:issues.append(f'{token}: producer/receipt cost mismatch')
        else:
            for key in KEYS:
                if key in p['cost'] and type(p['cost'][key]) is int:producer_totals[key]+=p['cost'][key]
        if p.get('status') not in ('PASS','COMPLETE'):issues.append(f'{token}: failed or unknown production status')
        counts=p.get('counts');required=('route_requests','direct_model_requests','cache_hit','cache_miss','forward_attempts',
            'independent_route_recomputations' if kind=='post' else 'online_independent_routes')
        if not isinstance(counts,dict) or any(k not in counts or type(counts[k]) is not int or counts[k]<0 for k in required):
            issues.append(f'{token}: UNKNOWN producer counts');proof.append(record);continue
        if known:
            if counts['route_requests']+counts['direct_model_requests']!=sum(cost[k] for k in POOLS if k!='independent'):issues.append(f'{token}: strict count mismatch')
            if counts['cache_hit']+counts['cache_miss']!=counts['route_requests']:issues.append(f'{token}: cache count mismatch')
            if counts[required[-1]]!=cost['independent'] or counts['forward_attempts']!=cost['forward_attempts']:issues.append(f'{token}: independent/forward count mismatch')
        record.update(status=p.get('status','UNKNOWN'),cost=p.get('cost'),counts=counts);proof.append(record)
    if aggregate is None:issues.append('UNKNOWN global aggregate')
    elif any(k not in aggregate or aggregate[k]!=totals[k] for k in KEYS):issues.append('receipt/global mismatch or unknown')
    if aggregate is not None:
        if 'total' not in aggregate or aggregate['total']!=sum(totals[k] for k in POOLS):issues.append('UNKNOWN or mismatched global route total')
        ceilings=plan['limits'] if plan is not None else LIMITS
        if any(k not in aggregate or type(aggregate[k]) is not int or aggregate[k]<0 or aggregate[k]>ceilings[k] for k in KEYS):issues.append('global request budget exceeded or unknown')
    return dict(status='PASS' if not issues else 'UNKNOWN',issues=issues,known_receipt_totals=totals,producer_totals=producer_totals,records=proof)

def csv_write(path,rows):
    with Path(path).open('x',encoding='utf-8-sig',newline='') as f:
        w=csv.DictWriter(f,fieldnames=list(rows[0]));w.writeheader();w.writerows(rows)

def report(plan,recovered,out,*,identity_passed,numerical_exit):
    if plan['stage']!='DEVELOP' or len(plan['cells'])!=304:raise ValueError('report requires locked DEVELOPMENT/304 budget')
    recovered=Path(recovered);outputs=recovered/'outputs';out=Path(out);out.mkdir(parents=True,exist_ok=False)
    completion=read(outputs/'completion.json') if (outputs/'completion.json').exists() else None
    failure=read(outputs/'failure.json') if (outputs/'failure.json').exists() else None
    state=read(outputs/'campaign_state.json') if (outputs/'campaign_state.json').exists() else None
    saved=completion or failure or state;aggregate=saved.get('quota') if saved else None
    accounting=reconstruct(outputs,aggregate,plan);rows=[];records=[];issues=[];attempts=[]
    ledger=saved.get('ledger') if saved else None
    starts=ledger.get('search_starts') if isinstance(ledger,dict) else None
    if starts is not None and (type(starts) is not int or not 0<=starts<=304):issues.append('invalid saved search-start count');starts=None
    declared_started=({plan['cells'][0]['id']}|{c['id'] for c in plan['cells'][1:1+starts]}) if starts is not None else None
    for cell in plan['cells']:
        folder=outputs/'cells'/cell['id'];terminal=folder/'terminal.json.gz';audit=outputs/'audit'/(cell['id']+'_receipt.json')
        row={k:cell[k] for k in ('id','source_slot_id','order','case','geometry','fold','role','arm','display_arm','search_seed','training_repeat','checkpoint_id')}
        initial_status='UNKNOWN' if declared_started is None else 'STARTED_RECORD_UNKNOWN' if cell['id'] in declared_started else 'NOT_STARTED'
        row.update(status=initial_status,U=None,quality_loss_U=None,distance_km=None,roundtrip_depot_km=None,customer_internal_km=None,refrigeration_U=None,vehicles=None,
            U_1s=None,U_10s=None,U_30s=None,U_60s=None,audit_complete=False)
        if (folder/'identity.json').exists():row['status']='FAILED_OR_INCOMPLETE';attempts.append(dict(id=cell['id'],status=row['status']))
        if terminal.exists():
            try:
                t=read(terminal);a=read(audit) if audit.exists() else None
                ok=a is not None and a.get('status')=='COMPLETE'
                final=t['final'];late=sum(h['elapsed_s']>60 for h in t['history'])
                row.update(status='COMPLETE' if ok and not t['failure'] and t['selected_incumbent_in_budget'] else 'NOT_COMPLETE',
                    U=final['net_benefit_U'],quality_loss_U=final['quality_loss_value_U'],distance_km=final['distance_km'],
                    roundtrip_depot_km=t['distance_decomposition']['roundtrip_depot_km'],
                    customer_internal_km=t['distance_decomposition']['customer_internal_km'],
                    refrigeration_U=final['refrigeration_cost_U'],vehicles=final['used_vehicles'],audit_complete=ok)
                for point in ('1','10','30','60'):
                    h=t['anytime'][point]['incumbent'];row['U_'+point+'s']=h['score']['net_benefit_U'] if h else None
                records.append(dict(id=cell['id'],status=row['status'],audit_complete=ok,credited_seconds=t['timing']['budget_s'],accepted_after_deadline=late,U=row['U']))
                if attempts and attempts[-1]['id']==cell['id']:attempts[-1]['status']=row['status']
            except (KeyError,ValueError,OSError,TypeError) as exc:issues.append(cell['id']+': UNKNOWN '+str(exc));row['status']='UNKNOWN'
        rows.append(row)
    # Every successful load/search/post receipt must exist; partial aggregates cannot pass.
    expected_receipts={('load',cid) for cid in plan['checkpoints']}|{('post',c['id']) for c in plan['cells']}|{('search',c['id']) for c in plan['cells'][1:]}
    actual_receipts={(r['kind'],r['id']) for r in accounting['records']}
    missing=sorted(expected_receipts-actual_receipts)
    from canonical_split_plan import history_for
    history_closed=False
    try:history_closed=history_for(plan['project'])==plan['history']
    except (OSError,ValueError,KeyError,TypeError) as exc:issues.append('historical fee source: '+str(exc))
    if not history_closed:issues.append('historical fee identity differs')
    closed=accounting['status']=='PASS' and history_closed and not missing and not issues and identity_passed and numerical_exit==0 and completion is not None
    decision=development_decision(plan['cells'],records,accounting_closed=closed,out=outputs)
    combined_cost={k:plan['history']['spent'][k]+accounting['known_receipt_totals'][k] for k in KEYS} if accounting['known_receipt_totals'] else None
    result=dict(status=decision['status'],decision=decision['decision'],valid_cells=sum(r['status']=='COMPLETE' for r in rows),search_starts=starts,known_started_records=len(attempts),
        total_search_starts=None if starts is None else plan['history']['old_search_starts']+starts,
        historical_failed_M_cost=plan['history']['old_failed_M_cost'],inherited_C_cost=plan['history']['old_C_cost'],
        historical_cost_closed=history_closed,combined_cost=combined_cost,
        stage_a_strict=plan['history']['stage_a_strict'],
        development=decision,accounting=accounting,missing_receipts=missing,record_issues=issues,identity_passed=identity_passed,
        numerical_exit=numerical_exit,completion=completion,failure=failure,early_outputs_absent=not outputs.exists())
    csv_write(out/'matrix_status_304.csv',rows)
    if attempts:csv_write(out/'search_attempts.csv',attempts)
    if decision['status']=='COMPLETE':csv_write(out/'paired_by_case.csv',decision['per_case'])
    write(out/'summary.json',result,new=True);write(out/'accounting_reconstruction.json',accounting,new=True)
    text='# 规范经济Split后的整车客户分流：fold0/train开发比较\n\n**'+result['status']+' / '+result['decision']+'**\n\n'
    text+=f"完成且独立审计单元 {result['valid_cells']}/304；本批新增搜索 {starts if starts is not None else 'UNKNOWN'}，历史加本批累计 {result['total_search_starts'] if starts is not None else 'UNKNOWN'}。首项C搜索沿用attempt01且在本批独立审计，历史失败M另计。\n\n"
    if decision['status']=='COMPLETE':
        text+='每例先平均8300/8301配对差，再在RC的15例、R的23例内分别等权。\n\n'
        for label in ('M_minus_C','M_minus_J','M_minus_ALNS','C_minus_ALNS'):
            text+=f"### {label}\n\n|几何|净效益U|品质损失U|往返仓km|客户间km|制冷费U|车辆数|\n|---|---:|---:|---:|---:|---:|---:|\n"
            for geo in ('RC','R'):
                item=decision['comparisons'][label]['by_geometry'][geo]
                text+='|'+geo+'|'+'|'.join(f'{item[k]:.6f}' for k in METRICS)+'|\n'
            text+='\n'
        text+='RC改善实例：'+str(decision['comparisons']['M_minus_C']['RC_positive_cases'])+'/15；RC最差实例差额 '+str(decision['comparisons']['M_minus_C']['RC_worst_case_U'])+' U。\n\n'
        text+='门槛：`'+json.dumps(decision['checks'],ensure_ascii=False)+'`。\n\n'
        text+='分流调用与接受：`'+json.dumps(decision['mechanism'],ensure_ascii=False)+'`。\n\n'
    text+='逐实例与完整原件分别见 paired_by_case.csv、matrix_status_304.csv 和回收目录。缺失记录保持UNKNOWN。\n\n'
    text+='METHOD_FINAL、12终点、16/5/4/4及历史STOP保持；本次仅开发结论，不开启正式测试或周期监控。\n'
    (out/'RESULTS.md').write_text(text,encoding='utf-8',newline='\n')
    return result

def exit_code(numerical_exit,result):
    if numerical_exit:return numerical_exit if numerical_exit>0 else 1
    return 0 if result['status']=='COMPLETE' else 1
