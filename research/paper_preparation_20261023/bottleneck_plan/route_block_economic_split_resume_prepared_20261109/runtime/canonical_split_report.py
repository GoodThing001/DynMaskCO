"""Fixed route-block paired decision and producer-based cost reconstruction."""
import csv,json,math,statistics
from pathlib import Path
from canonical_split_runtime import read,write,KEYS,POOLS,LIMITS,cell_limits
from rbs_budget import ARMS,POST,STAGES
METRICS=('net_benefit_U','quality_loss_U','distance_cost_U','total_distance_km','roundtrip_depot_km','customer_internal_km','refrigeration_U','vehicles')
PAIRS=(('G_minus_C',ARMS[2],ARMS[0]),('G_minus_D_block',ARMS[2],ARMS[1]),('G_minus_ALNS',ARMS[2],'ALNS'),('C_minus_ALNS',ARMS[0],'ALNS'))
EVENT_SUMS=('pool_size','scored_candidates','positive_candidates','fallback_candidates','pair_split_attempts','pair_split_completed',
 'pair_cache_hits','sequence_lookups','sequence_cache_hits','strict_sequence_requests','pair_strict_requests','full_strict_requests',
 'full_candidates_started','full_candidates_completed','submissions','accepted','generation_s','scoring_s','route_evaluation_s',
 'dag_s','full_split_s','full_evaluation_s','audit_s','log_s','elapsed_s','overrun_s')


def development_decision(matrix,records,*,accounting_closed,out,inherited=None):
    expected={c['id']:c for c in matrix};seen={};bad=[]
    for r in records:
        if r['id'] in seen or r['id'] not in expected:bad.append(r['id'])
        seen[r['id']]=r
        if r['status']!='COMPLETE' or r['audit_complete'] is not True or r['credited_seconds']!=60 or r['accepted_after_deadline']!=0 or not math.isfinite(r['U']):bad.append(r['id'])
    if len(matrix)!=304 or set(expected)!=set(seen) or bad or not accounting_closed:
        return dict(status='NOT_COMPLETE',decision='NOT_COMPLETE',missing=sorted(set(expected)-set(seen)),invalid=bad)
    values={};geometry={};mechanism={a:dict({k:0 for k in EVENT_SUMS},triggers=0,calls=0,truncated=0,scoring_truncated=0,
        complete_pools=0,priority_order_changed_events=0,mechanism_exposed_events=0,reconstructions=0,
        accepted_economic_priority=0,accepted_distance_fallback=0,completed_economic_priority=0,completed_distance_fallback=0,
        final_complete_solution_from_increment=0) for a in ARMS}
    for c in matrix:
        t=read((inherited or {}).get(c['id'],Path(out))/'cells'/c['id']/'terminal.json.gz');s=t['final'];d=t['distance_decomposition']
        if abs(s['net_benefit_U']-seen[c['id']]['U'])>1e-7:raise ValueError('terminal/audit mismatch')
        values[c['case'],c['search_seed'],c['arm']]=dict(net_benefit_U=s['net_benefit_U'],quality_loss_U=s['quality_loss_value_U'],
            distance_cost_U=s['distance_km'],total_distance_km=s['distance_km'],roundtrip_depot_km=d['roundtrip_depot_km'],
            customer_internal_km=d['customer_internal_km'],refrigeration_U=s['refrigeration_cost_U'],vehicles=s['used_vehicles'])
        geometry[c['case']]=c['geometry'];m=mechanism[c['arm']];m['reconstructions']+=t['iterations']
        if c['arm']!='ALNS':
            hook=t['split'];events=hook['events'];ordinals=[e['ordinal'] for e in events]
            if hook['module']!=c['arm'] or ordinals!=list(range(1,len(events)+1)) or len(events)>8:raise ValueError('RBS actual hook identity/ordinal')
            m['triggers']+=hook['triggered'];final_key=tuple(sorted(map(tuple,t['routes'])));accepted_keys=set()
            for e in events:
                m['calls']+=int(e['invoked']);m['truncated']+=int(e.get('truncated',False));m['scoring_truncated']+=int(e.get('scoring_truncated',False))
                m['complete_pools']+=int(e.get('pool_complete',False));m['priority_order_changed_events']+=int(e.get('priority_order_changed',False))
                m['mechanism_exposed_events']+=int(e.get('mechanism_exposed',False))
                for k in EVENT_SUMS:m[k]+=e.get(k,0)
                for candidate in e.get('candidate_records',[]):
                    prefix='economic_priority' if c['arm']==ARMS[2] and candidate['economic_score'] is not None and candidate['economic_score']>1e-7 else 'distance_fallback'
                    m['completed_'+prefix]+=int(candidate['status']=='COMPLETE');m['accepted_'+prefix]+=int(candidate['accepted'])
                    if candidate['accepted']:accepted_keys.add(tuple(sorted(map(tuple,candidate['routes']))))
            m['final_complete_solution_from_increment']+=int(final_key in accepted_keys)
            for h in t['history']:
                if h.get('cause')=='RBS' and (h['elapsed_s']>h['local_deadline_s'] or h['elapsed_s']>60):raise ValueError('late local acceptance')
    for m in mechanism.values():
        m['g_candidate_completion_rate']=m['scored_candidates']/m['pool_size'] if m['pool_size'] else 'UNKNOWN'
        m['pair_completion_rate']=m['pair_split_completed']/m['pair_split_attempts'] if m['pair_split_attempts'] else 'UNKNOWN'
        m['distance_fallback_fraction']=m['fallback_candidates']/m['pool_size'] if m['pool_size'] else 'UNKNOWN'
    cases=sorted(geometry);per_case=[]
    if len(cases)!=38 or sum(geometry[c]=='RC' for c in cases)!=15:raise ValueError('38-case geometry identity')
    for case in cases:
        row=dict(case=case,geometry=geometry[case])
        for label,left,right in PAIRS:
            for metric in METRICS:row[label+'_'+metric]=statistics.fmean(values[case,seed,left][metric]-values[case,seed,right][metric] for seed in (8400,8401))
        per_case.append(row)
    comparisons={}
    for label,_,_ in PAIRS:
        by={g:{m:statistics.fmean(r[label+'_'+m] for r in per_case if r['geometry']==g) for m in METRICS} for g in ('R','RC')}
        comparisons[label]=dict(by_geometry=by,two_geometry_equal={m:(by['R'][m]+by['RC'][m])/2 for m in METRICS},
            RC_positive_cases=sum(r[label+'_net_benefit_U']>1e-7 for r in per_case if r['geometry']=='RC'),
            RC_worst_case_U=min(r[label+'_net_benefit_U'] for r in per_case if r['geometry']=='RC'))
    gc=comparisons['G_minus_C']
    checks=dict(RC_G_C_ge25=gc['by_geometry']['RC']['net_benefit_U']>=25,RC_improved_ge10=gc['RC_positive_cases']>=10,
        RC_worst_ge_minus25=gc['RC_worst_case_U']>=-25,R_G_C_nondecrease=gc['by_geometry']['R']['net_benefit_U']>=0,
        equal_G_D_positive=comparisons['G_minus_D_block']['two_geometry_equal']['net_benefit_U']>1e-7,
        actual_economic_priority_exposure=mechanism[ARMS[2]]['mechanism_exposed_events']>0,complete_audit_cost=True)
    return dict(status='COMPLETE',decision='DEVELOPMENT_CANDIDATE' if all(checks.values()) else 'STOP_FIXED_RECIPE',
        checks=checks,comparisons=comparisons,per_case=per_case,mechanism=mechanism,efficiency_gate=False,
        aggregation='paired seeds within instance; equal instances per geometry; equal R/RC')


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
    supervisor=Path(recovered)/'root/supervisor_failure.json'
    if failure is None and plan.get('resume') and supervisor.exists():failure=read(supervisor)
    state=read(outputs/'campaign_state.json') if (outputs/'campaign_state.json').exists() else None
    saved=completion or failure or state or {}
    inherited={}
    if plan.get('resume'):
        from resume_contract import checked_history,combined_accounting
        history=Path(recovered)/'source'/'history'/'outputs'
        old,ids,_,_=checked_history(plan,history,check_terminals=False)
        inherited={rid:history for rid in ids}
        if saved.get('quota') and (completion or saved.get('historical_cost_initialized')):
            accounting=combined_accounting(outputs,saved['quota'],plan,old)
        else:
            accounting=dict(status='UNKNOWN',issues=['missing current cumulative terminal counters'],
                            records=[dict(r,attempt='attempt01',phase=r['kind']) for r in old['records']],
                            historical=old['known_receipt_totals'],new=None,cumulative=None)
    else:
        accounting=reconstruct(outputs,saved.get('quota'),plan)
    rows=[];records=[];cell_details=[]
    for c in plan['cells']:
        row={k:c[k] for k in ('id','order','case','geometry','search_seed','arm','display_arm')};row['status']='NOT_STARTED'
        file=inherited.get(c['id'],outputs)/'cells'/c['id']/'terminal.json.gz';a=outputs/'audit'/(c['id']+'_receipt.json')
        if plan.get('resume'):
            row.update(search_attempt='attempt01' if c['id'] in inherited else 'attempt02',audit_attempt='attempt02')
        if (file.parent/'receipt.json').exists():row['status']='NOT_COMPLETE'
        if file.exists():
            control=file.parent/'controller_status.json'
            t=read(file);ok=a.exists() and read(a)['status']=='COMPLETE' and control.exists() and read(control)['status']=='COMPLETE' and not t['failure'] and t['selected_incumbent_in_budget']
            if ok and plan.get('resume'):
                audit=read(a)
                ok=(audit['slot_id']==c['id'] and audit['source_attempt']==row['search_attempt']
                    and audit['audited_U']==t['final']['net_benefit_U'])
            if plan.get('resume') and not ok:
                row['status']='WAIT_INHERITED_AUDIT' if c['id'] in inherited and not a.exists() else 'NOT_COMPLETE'
                rows.append(row)
                continue
            row.update(status='COMPLETE' if ok else 'NOT_COMPLETE',
                       U=audit['audited_U'] if plan.get('resume') else t['final']['net_benefit_U'])
            for point in ('1','10','30','60'):
                h=t['anytime'][point]['incumbent'];row['U_'+point+'s']=h['score']['net_benefit_U'] if h else None
            producer=read(file.parent/'receipt.json') if (file.parent/'receipt.json').exists() else {}
            detail=dict(row,quality_loss_U=t['final']['quality_loss_value_U'],distance_cost_U=t['final']['distance_km'],
                total_distance_km=t['final']['distance_km'],roundtrip_depot_km=t['distance_decomposition']['roundtrip_depot_km'],
                customer_internal_km=t['distance_decomposition']['customer_internal_km'],refrigeration_U=t['final']['refrigeration_cost_U'],
                vehicles=t['final']['used_vehicles'],iterations=t['iterations'],history_states=len(t['history']),
                search_finished_s=t['timing']['search_finished_s'],outer_s=read(control)['elapsed_s'] if control.exists() else 'UNKNOWN')
            for group in ('cost','counts'):
                if isinstance(producer.get(group),dict):detail.update(producer[group])
            cell_details.append(detail)
            records.append(dict(id=c['id'],status=row['status'],U=row['U'],audit_complete=ok,credited_seconds=t['timing']['budget_s'],
                accepted_after_deadline=sum(h['elapsed_s']>60 for h in t['history'])))
        rows.append(row)
    expected={('load','f0_r0')}|{(k,c['id']) for c in plan['cells'] for k in ('search','post')}
    actual={(r['kind'],r['id']) for r in accounting['records']}
    if plan.get('resume'):
        expected={('load','f0_r0')} | {('search',i) for i in plan['resume']['pending']} | {('post',c['id']) for c in plan['cells']}
        actual={(r['kind'],r['id']) for r in accounting['records'] if r['attempt']=='attempt02'}
    closed=completion is not None and not failure and numerical_exit==0 and identity_passed and accounting['status']=='PASS' and actual==expected
    decision=development_decision(plan['cells'],records,accounting_closed=closed,out=outputs,inherited=inherited)
    result=dict(status=decision['status'],decision=decision['decision'],valid_cells=sum(r['status']=='COMPLETE' for r in rows),
        development=decision,accounting=accounting,completion=completion,failure=failure,numerical_exit=numerical_exit,
        identity_passed=identity_passed,missing_receipts=sorted(expected-actual))
    by_arm={a:dict(cost={k:0 for k in KEYS},counts={},phase_seconds={}) for a in ARMS}
    identities={c['id']:c['arm'] for c in plan['cells']}
    for rec in accounting['records']:
        if rec['kind']!='search' or rec['status']!='COMPLETE':continue
        group=by_arm[identities[rec['id']]]
        for field in ('cost','counts','phase_seconds'):
            if rec.get(field) is None:group[field]=None
            elif group[field] is not None:
                for k,v in rec[field].items():group[field][k]=group[field].get(k,0)+v
    result['by_arm_usage']=by_arm
    columns=list(dict.fromkeys(k for row in rows for k in row))
    csv_write(out/'matrix_status_304.csv',[{k:r.get(k) for k in columns} for r in rows])
    detail_columns=list(dict.fromkeys(k for r in cell_details for k in r))
    csv_write(out/'cell_metrics_and_costs.csv',[{k:r.get(k,'UNKNOWN') for k in detail_columns} for r in cell_details])
    csv_write(out/'paired_by_case.csv',decision.get('per_case',[]));write(out/'summary.json',result,new=True)
    write(out/'accounting_reconstruction.json',accounting,new=True)
    lines=['# 经济优先、距离回退的路线块重排与经济Split', '', '**'+result['status']+' / '+result['decision']+'**','',f"有效槽位 {result['valid_cells']}/304。"]
    for label,_,_ in PAIRS:
        if decision['status']!='COMPLETE':break
        lines.extend(['','## '+label,'','|几何|净效益U|品质损失U|距离费U|总里程km|往返仓km|客户间km|制冷费U|车辆数|','|---|---:|---:|---:|---:|---:|---:|---:|---:|'])
        for g in ('RC','R'):
            v=decision['comparisons'][label]['by_geometry'][g];lines.append('|'+g+'|'+'|'.join(f'{v[m]:.6f}' for m in METRICS)+'|')
    if decision['status']=='COMPLETE':
        lines+=['','## 机制与实际开销','','|指标|D_block|G_block|','|---|---:|---:|']
        for label,key in [('完整候选池','complete_pools'),('候选总数','pool_size'),('完整经济评分','scored_candidates'),
            ('经济正分候选','positive_candidates'),('距离回退候选','fallback_candidates'),('完成评分比例','g_candidate_completion_rate'),
            ('pair完成比例','pair_completion_rate'),('距离回退比例','distance_fallback_fraction'),('实际经济优先次序变化事件','mechanism_exposed_events'),
            ('完成完整Split','full_candidates_completed'),('完整改善接受','accepted'),('经济优先完成','completed_economic_priority'),
            ('经济优先采用','accepted_economic_priority'),('距离回退完成','completed_distance_fallback'),('距离回退采用','accepted_distance_fallback'),
            ('最终完整解来自增量模块','final_complete_solution_from_increment'),('正常局部截断','truncated'),
            ('候选池生成秒','generation_s'),('经济评分秒','scoring_s'),('严格段评价秒','route_evaluation_s'),('DAG秒','dag_s'),
            ('完整Split秒','full_split_s'),('完整解评价秒','full_evaluation_s'),('接受审计秒','audit_s'),('日志秒','log_s'),
            ('模块实际总秒','elapsed_s'),('overrun秒','overrun_s'),('重建数','reconstructions')]:
            lines.append('|'+label+'|'+'|'.join(str(decision['mechanism'][a][key]) for a in ARMS[1:3])+'|')
        lines+=['','评分、完整Split、段评价和DAG存在包含关系，不能将全部时间列相加。中间接受数与60秒最终收益分别报告。']
    lines+=['','## 费用及原件','','逐单元费用与端点见cell_metrics_and_costs.csv；逐生产记录重建见accounting_reconstruction.json。',
        '费用重建状态：'+accounting['status']+'；退出码：'+str(numerical_exit)+'；原件身份核验：'+str(identity_passed)+'。',
        '包含本地最终关账的累计墙钟以批次activity_close.json和准备包execution_activity_once.json为准。',
        '','效率不设通过门槛；轨迹分叉，运行级费用差不解释为同状态提速比。',
        'g仅用于候选排序，不是完整收益、下界或接受条件。经济优先实际遍历次序没有变化时，不授予开发候选资格。']
    (out/'RESULTS.md').write_text('\n'.join(lines)+'\n',encoding='utf-8',newline='\n');return result


def exit_code(numerical_exit,result):return (numerical_exit if numerical_exit>0 else 1) if numerical_exit else (0 if result['status']=='COMPLETE' else 1)
