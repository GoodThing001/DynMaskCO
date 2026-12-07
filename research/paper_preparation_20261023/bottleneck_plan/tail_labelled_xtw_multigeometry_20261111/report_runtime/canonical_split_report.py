"""OFS paired development decision and record-by-record accounting."""
import csv,json,math,statistics
from pathlib import Path
from canonical_split_runtime import read,write,KEYS,POOLS,LIMITS,cell_limits
from ofs_budget import ARMS,POST,STAGES

METRICS=('net_benefit_U','quality_loss_U','roundtrip_depot_km','customer_internal_km','refrigeration_U','vehicles')
PAIRS=(('J_minus_C',ARMS[3],ARMS[0]),('J_minus_P',ARMS[3],ARMS[1]),
       ('J_minus_E',ARMS[3],ARMS[2]),('J_minus_ALNS',ARMS[3],'ALNS'))


def development_decision(matrix,records,*,accounting_closed,out):
    expected={c['id']:c for c in matrix};seen={};bad=[]
    for r in records:
        if r['id'] in seen or r['id'] not in expected:bad.append(r['id'])
        seen[r['id']]=r
        if (r['status']!='COMPLETE' or r['audit_complete'] is not True or r['credited_seconds']!=60
            or r['accepted_after_deadline']!=0 or not math.isfinite(r['U'])):bad.append(r['id'])
    if len(matrix)!=380 or set(expected)!=set(seen) or bad or not accounting_closed:
        return dict(status='NOT_COMPLETE',decision='NOT_COMPLETE',missing=sorted(set(expected)-set(seen)),invalid=bad)
    values={};geometry={};mechanism={a:dict(triggers=0,calls=0,truncated=0,closed_arcs=0,submissions=0,accepted=0,
        permutation_requests=0,c_reused=0,internal_cache_hits=0,bound_queries=0,exact_s=0.,bounds_s=0.,dag_s=0.,
        audit_s=0.,full_evaluation_s=0.,log_s=0.,elapsed_s=0.,overrun_s=0.,final_adopted_orders=0,
        reconstructions=0,gap='UNKNOWN') for a in ARMS}
    for c in matrix:
        t=read(Path(out)/'cells'/c['id']/'terminal.json.gz');s=t['final'];d=t['distance_decomposition']
        if abs(s['net_benefit_U']-seen[c['id']]['U'])>1e-7:raise ValueError('terminal/audit mismatch')
        values[c['case'],c['search_seed'],c['arm']]=dict(net_benefit_U=s['net_benefit_U'],quality_loss_U=s['quality_loss_value_U'],
            roundtrip_depot_km=d['roundtrip_depot_km'],customer_internal_km=d['customer_internal_km'],
            refrigeration_U=s['refrigeration_cost_U'],vehicles=s['used_vehicles'])
        geometry[c['case']]=c['geometry'];m=mechanism[c['arm']];m['reconstructions']+=t['iterations']
        if c['arm']!='ALNS':
            hook=t['split'];events=hook['events'];ordinals=[e['ordinal'] for e in events]
            if hook['module']!=c['arm'] or ordinals!=list(range(1,len(events)+1)) or len(events)>8:raise ValueError('OFS hook identity/ordinal')
            m['triggers']+=hook['triggered'];m['final_adopted_orders']+=len(hook['final_new_orders'])
            for e in events:
                m['calls']+=int(e['invoked'])
                for k in m:
                    if k in e and k not in ('triggers','calls','final_adopted_orders','reconstructions','gap'):m[k]+=e[k]
            for h in t['history']:
                if h.get('cause')=='OFS' and h['elapsed_s']>h['local_deadline_s']:raise ValueError('late local acceptance')
    cases=sorted(geometry);per_case=[]
    if len(cases)!=38 or sum(geometry[c]=='RC' for c in cases)!=15:raise ValueError('38 case geometry identity')
    for case in cases:
        row=dict(case=case,geometry=geometry[case])
        for label,left,right in PAIRS:
            for metric in METRICS:
                row[label+'_'+metric]=statistics.fmean(values[case,seed,left][metric]-values[case,seed,right][metric] for seed in (8300,8301))
        per_case.append(row)
    comparisons={}
    for label,_,_ in PAIRS:
        by={g:{m:statistics.fmean(r[label+'_'+m] for r in per_case if r['geometry']==g) for m in METRICS} for g in ('R','RC')}
        comparisons[label]=dict(by_geometry=by,two_geometry_equal={m:(by['R'][m]+by['RC'][m])/2 for m in METRICS},
            RC_positive_cases=sum(r[label+'_net_benefit_U']>1e-7 for r in per_case if r['geometry']=='RC'),
            RC_worst_case_U=min(r[label+'_net_benefit_U'] for r in per_case if r['geometry']=='RC'))
    jc=comparisons['J_minus_C']
    checks=dict(RC_J_C_ge25=jc['by_geometry']['RC']['net_benefit_U']>=25,
        RC_improved_ge10=jc['RC_positive_cases']>=10,RC_worst_ge_minus25=jc['RC_worst_case_U']>=-25,
        R_J_C_nondecrease=jc['by_geometry']['R']['net_benefit_U']>=0,
        equal_J_P_positive=comparisons['J_minus_P']['two_geometry_equal']['net_benefit_U']>1e-7,
        equal_J_E_positive=comparisons['J_minus_E']['two_geometry_equal']['net_benefit_U']>1e-7,complete_audit_cost=True)
    return dict(status='COMPLETE',decision='DEVELOPMENT_CANDIDATE' if all(checks.values()) else 'STOP_FIXED_RECIPE',
        checks=checks,comparisons=comparisons,per_case=per_case,mechanism=mechanism,
        efficiency_gate=False,certified_gap='UNKNOWN',aggregation='paired seeds within instance; equal instances per geometry; equal R/RC')


def reconstruct(outputs,aggregate,plan=None):
    outputs=Path(outputs);path=outputs/'receipts.jsonl';issues=[];records=[];seen=set()
    totals={k:0 for k in KEYS};stages={s:{k:0 for k in KEYS} for s in STAGES}
    if not path.exists():return dict(status='UNKNOWN',issues=['missing receipts'],records=[],known_receipt_totals=None)
    for line in path.read_text(encoding='utf-8').splitlines():
        r=json.loads(line);kind,rid,cost=r['kind'],r['id'],r['cost'];token=(kind,rid)
        if token in seen:issues.append('duplicate '+str(token));continue
        seen.add(token)
        file=outputs/'loads'/(rid+'.json') if kind=='load' else outputs/'audit'/(rid+'_receipt.json') if kind=='post' else outputs/'cells'/rid/'receipt.json'
        if not file.exists():issues.append('missing producer '+str(token));continue
        producer=read(file);counts=producer.get('counts');stage={'load':'load','search':'online','post':'post'}[kind]
        if producer.get('cost')!=cost:issues.append('producer cost differs '+str(token))
        if producer.get('status') not in ('PASS','COMPLETE'):issues.append('failed producer '+str(token))
        for k in KEYS:
            if type(cost.get(k)) is not int or cost[k]<0:raise ValueError('unknown request cost')
            totals[k]+=cost[k];stages[stage][k]+=cost[k]
        if plan:
            c=next((c for c in plan['cells'] if c['id']==rid),None)
            cap=dict(prep_strict=20000,independent=1000,forward_attempts=2) if kind=='load' else POST[c['arm']] if kind=='post' else cell_limits(c['arm'])
            if any(cost[k]>cap.get(k,0) for k in KEYS):issues.append('operation limit '+str(token))
        required=('route_requests','direct_model_requests','cache_hit','cache_miss','strict_actual_computation_attempts','forward_attempts',
            'independent_route_recomputations' if kind=='post' else 'online_independent_routes')
        if not isinstance(counts,dict) or any(type(counts.get(k)) is not int for k in required):issues.append('UNKNOWN counters '+str(token))
        else:
            if counts['route_requests']+counts['direct_model_requests']!=sum(cost[k] for k in POOLS if k!='independent'):issues.append('strict interface count '+str(token))
            if counts['cache_hit']+counts['cache_miss']!=counts['route_requests']:issues.append('cache count '+str(token))
            if counts['cache_miss']+counts['direct_model_requests']!=counts['strict_actual_computation_attempts']:issues.append('underlying computation count '+str(token))
            if counts[required[-1]]!=cost['independent'] or counts['forward_attempts']!=cost['forward_attempts']:issues.append('audit/forward count '+str(token))
        records.append(dict(kind=kind,id=rid,cost=cost,counts=counts,status=producer['status'],phase_seconds=producer.get('phase_seconds')))
    if aggregate is None or any(aggregate.get(k)!=totals[k] for k in KEYS):issues.append('aggregate unknown/mismatch')
    elif aggregate.get('total')!=sum(totals[k] for k in POOLS) or aggregate.get('stages')!=stages:issues.append('pool/stage mismatch')
    for k in KEYS:
        if totals[k]>LIMITS[k]:issues.append('global '+k)
    for s in STAGES:
        if any(stages[s][k]>STAGES[s].get(k,0) for k in KEYS):issues.append('stage '+s)
    return dict(status='PASS' if not issues else 'UNKNOWN',issues=issues,records=records,known_receipt_totals=totals,stage_totals=stages)


def csv_write(path,rows):
    if not rows:return
    with Path(path).open('x',encoding='utf-8-sig',newline='') as f:
        writer=csv.DictWriter(f,fieldnames=list(rows[0]));writer.writeheader();writer.writerows(rows)


def report(plan,recovered,out,*,identity_passed,numerical_exit):
    outputs=Path(recovered)/'outputs';out=Path(out);out.mkdir(parents=True,exist_ok=False)
    completion=read(outputs/'completion.json') if (outputs/'completion.json').exists() else None
    failure=read(outputs/'failure.json') if (outputs/'failure.json').exists() else None
    startup=Path(recovered)/'root/startup_failure.json'
    if failure is None and startup.exists():failure=read(startup)
    state=read(outputs/'campaign_state.json') if (outputs/'campaign_state.json').exists() else None
    saved=completion or failure or state or {};accounting=reconstruct(outputs,saved.get('quota'),plan)
    rows=[];records=[]
    for c in plan['cells']:
        row={k:c[k] for k in ('id','order','case','geometry','search_seed','arm','display_arm')};row['status']='NOT_STARTED'
        file=outputs/'cells'/c['id']/'terminal.json.gz';a=outputs/'audit'/(c['id']+'_receipt.json')
        if (file.parent/'receipt.json').exists():row['status']='NOT_COMPLETE'
        if file.exists():
            control=file.parent/'controller_status.json'
            t=read(file);ok=a.exists() and read(a)['status']=='COMPLETE' and control.exists() and read(control)['status']=='COMPLETE' and not t['failure'] and t['selected_incumbent_in_budget']
            row.update(status='COMPLETE' if ok else 'NOT_COMPLETE',U=t['final']['net_benefit_U'])
            for point in ('1','10','30','60'):
                h=t['anytime'][point]['incumbent'];row['U_'+point+'s']=h['score']['net_benefit_U'] if h else None
            records.append(dict(id=c['id'],status=row['status'],U=row['U'],audit_complete=ok,credited_seconds=t['timing']['budget_s'],
                accepted_after_deadline=sum(h['elapsed_s']>60 for h in t['history'])))
        rows.append(row)
    expected={('load','f0_r0')}|{(k,c['id']) for c in plan['cells'] for k in ('search','post')}
    actual={(r['kind'],r['id']) for r in accounting['records']}
    closed=completion is not None and not failure and numerical_exit==0 and identity_passed and accounting['status']=='PASS' and actual==expected
    decision=development_decision(plan['cells'],records,accounting_closed=closed,out=outputs)
    result=dict(status=decision['status'],decision=decision['decision'],valid_cells=sum(r['status']=='COMPLETE' for r in rows),
        development=decision,accounting=accounting,completion=completion,failure=failure,numerical_exit=numerical_exit,
        identity_passed=identity_passed,missing_receipts=sorted(expected-actual))
    by_arm={a:dict(cost={k:0 for k in KEYS},counts={},phase_seconds={}) for a in ARMS}
    identities={c['id']:c['arm'] for c in plan['cells']}
    for rec in accounting['records']:
        if rec['kind']!='search':continue
        group=by_arm[identities[rec['id']]]
        for field in ('cost','counts','phase_seconds'):
            if rec.get(field) is None:group[field]=None
            elif group[field] is not None:
                for k,v in rec[field].items():group[field][k]=group[field].get(k,0)+v
    result['by_arm_usage']=by_arm
    columns=list(dict.fromkeys(k for row in rows for k in row))
    csv_write(out/'matrix_status_380.csv',[{k:r.get(k) for k in columns} for r in rows])
    csv_write(out/'paired_by_case.csv',decision.get('per_case',[]));write(out/'summary.json',result,new=True)
    write(out/'accounting_reconstruction.json',accounting,new=True)
    lines=['# 访问顺序—车辆切分联合优化', '', '**'+result['status']+' / '+result['decision']+'**','',f"有效槽位 {result['valid_cells']}/380。"]
    for label,_,_ in PAIRS:
        if decision['status']!='COMPLETE':break
        lines.extend(['','## '+label,'','|几何|净效益U|品质损失U|往返仓km|客户间km|制冷费U|车辆数|','|---|---:|---:|---:|---:|---:|---:|'])
        for g in ('RC','R'):
            v=decision['comparisons'][label]['by_geometry'][g];lines.append('|'+g+'|'+'|'.join(f'{v[m]:.6f}' for m in METRICS)+'|')
    lines+=['','效率指标见summary.json，不设效率通过门槛；轨迹分叉，运行级费用差不解释为同状态提速比。','认证gap为UNKNOWN。']
    (out/'RESULTS.md').write_text('\n'.join(lines)+'\n',encoding='utf-8',newline='\n');return result


def exit_code(numerical_exit,result):return (numerical_exit if numerical_exit>0 else 1) if numerical_exit else (0 if result['status']=='COMPLETE' else 1)
