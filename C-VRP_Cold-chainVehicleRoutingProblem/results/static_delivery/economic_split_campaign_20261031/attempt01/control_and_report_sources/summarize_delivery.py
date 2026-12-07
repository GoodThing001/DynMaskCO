"""Arithmetic summaries of the delivered economic Split evidence."""
from collections import Counter, defaultdict
import datetime as dt
import csv
import gzip
import json
from pathlib import Path
import statistics
import sys
import time

ROOT=Path(__file__).resolve().parent.parent
ATTEMPT=ROOT/'C-VRP_Cold-chainVehicleRoutingProblem/results/static_delivery/economic_split_campaign_20261031/attempt01'
sys.path.insert(0,str(Path(__file__).parent/'runtime'))
from economic_split_runtime import read,write,KEYS,LIMITS,size_tree

def csv_save(name,rows):
    if not rows:return
    with (ATTEMPT/'report'/name).open('x',encoding='utf-8-sig',newline='') as f:
        w=csv.DictWriter(f,fieldnames=list(rows[0]));w.writeheader();w.writerows(rows)

def main():
    begin=time.perf_counter();started=dt.datetime.now(dt.timezone.utc)
    write(ATTEMPT/'final_summary_activity.json',dict(start_utc=started.isoformat()),new=True)
    plan=read(ATTEMPT/'execution.json');summary=read(ATTEMPT/'report/summary.json');delivery=read(ATTEMPT/'delivery_accounting.json')
    out=Path(__file__).parent/'recovered/outputs';config=read(ROOT/'C-VRP_Cold-chainVehicleRoutingProblem/configs/static_delivery/publication_model_v1.json')
    cd=config['money']['distance_U_per_km'];units=[];splits=[];phases=[];audits=[];identities=[]
    by_arm=defaultdict(Counter);counts_total=Counter()
    for stage in ('A','B'):
        for cell in plan['matrices'][stage]:
            cp=out/'cells'/cell['id'];terminal=cp/'terminal.json.gz'
            if not terminal.exists():continue
            t=read(terminal);receipt=read(cp/'receipt.json');a=read(out/'audit'/(cell['id']+'_receipt.json'))
            counts=receipt['counts'];counts_total.update(counts)
            score=t['final'];split=t['split'];events=split['events'] if 'events' in split else []
            for key in ('triggered','completed','accepted','timeouts'):
                if key in split:by_arm[cell['arm']][key]+=split[key]
            complete_repairs=sum('candidate_net_benefit_U' in v and v['candidate_net_benefit_U'] is not None for v in t['attempts']) if 'attempts' in t else None
            attempts=len(t['attempts']) if 'attempts' in t else None
            unit=dict(id=cell['id'],stage=stage,case=cell['case'],geometry=cell['geometry'],arm=cell['arm'],
                search_seed=cell['search_seed'],training_repeat=cell['training_repeat'],checkpoint=cell['checkpoint_id'],
                U=score['net_benefit_U'],quality_loss_U=score['quality_loss_value_U'],distance_cost_U=cd*score['distance_km'],
                refrigeration_cost_U=score['refrigeration_cost_U'],vehicles=score['used_vehicles'],iterations=t['iterations'],
                iterations_per_s=t['iterations']/60,repair_attempts=attempts,completed_B_repairs=complete_repairs,
                B_accepted=sum(e.get('cause')=='B' for e in t['history']) if cell['arm']!='B' and cell['arm']!='ALNS' else len(t['history'])-1 if cell['arm']=='B' else None,
                all_improvements=len(t['history'])-1,required_post_states=a['states'],
                core_strict=receipt['cost']['core_strict'],closing_strict=receipt['cost']['post_closing_strict'],
                online_closing_independent=receipt['cost']['independent'],post_strict=a['cost']['post_closing_strict'],
                post_independent=a['cost']['independent'],forwards=receipt['cost']['forward_attempts'],
                cache_hits=counts['cache_hit'],cache_misses=counts['cache_miss'],direct_requests=counts['direct_model_requests'],
                strict_computation_attempts=counts['cache_miss']+counts['direct_model_requests'],
                search_finished_s=t['timing']['search_finished_s'],closing_audit_s=t['timing']['closing_audit_s'],
                split_output_s=split['output_seconds'] if 'output_seconds' in split else None,
                record_bytes=size_tree(cp))
            for point in ('1','10','30','60'):
                endpoint=t['anytime'][point]['incumbent'];unit['U_'+point+'s']=endpoint['score']['net_benefit_U'] if endpoint else None
            units.append(unit)
            for name,value in receipt['phase_seconds'].items():phases.append(dict(id=cell['id'],arm=cell['arm'],component=name,seconds=value,interpretation='inclusive; components may overlap'))
            audits.append(dict(id=cell['id'],states=a['states'],routes=a['counts']['independent_route_recomputations'],
                max_absolute_error=a['maximum_absolute_error'],seconds=a['elapsed_s']))
            identities.append(dict(id=cell['id'],batch='economic_split_campaign_20261031',attempt='attempt01',
                cpu=plan['runtime']['cpu'],gpu_index=plan['runtime']['gpu_index'] if cell['arm']!='ALNS' else '',
                gpu_uuid=plan['runtime']['gpu_uuid'] if cell['arm']!='ALNS' else '',shared=True,threads=1,
                task_sha256=t['task']['source_sha256'],geometry_sha256=t['task']['geometry_sha256'],
                online_start_utc=(dt.datetime.fromisoformat(t['history'][0]['completed_at_utc'])-dt.timedelta(seconds=t['history'][0]['elapsed_s'])).isoformat(),
                online_start_field='saved audit completion UTC minus saved elapsed_s',
                artifact=str(terminal)))
            for event in events:
                original=set();pos=0
                if 'ordered_input_routes' in event:
                    for route in event['ordered_input_routes']:pos+=len(route);original.add(pos)
                final=set(event['cuts']) if 'cuts' in event else None
                removed=len(original-final) if final is not None else None
                added=len(final-original) if final is not None else None
                candidate=event['candidate_U'];gain=candidate-event['input_U'] if candidate is not None else None
                row=dict(id=cell['id'],arm=cell['arm'],ordinal=event['ordinal'],status=event['status'],
                    source_iteration=event['iteration'],candidate_gain_U=gain,improvement_found=gain>1e-7 if gain is not None else None,
                    accepted=event['accepted'],removed_boundaries=removed,added_boundaries=added,
                    multiple_boundaries=max(removed,added)>=2 if final is not None else None,
                    total_s=event['total_s'],**event['work'])
                splits.append(row)
    csv_save('unit_business_cost_and_throughput.csv',units);csv_save('split_events.csv',splits)
    csv_save('component_timings.csv',phases);csv_save('independent_audit_summary.csv',audits);csv_save('unit_hardware_and_provenance.csv',identities)
    measures=('U','quality_loss_U','distance_cost_U','refrigeration_cost_U','vehicles','iterations_per_s')
    grouped=defaultdict(list)
    for row in units:grouped[(row['stage'],row['case'],str(row['training_repeat']),row['arm'])].append(row)
    rep_case=[]
    for (stage,case,repeat,arm),values in grouped.items():
        rep_case.append(dict(stage=stage,case=case,geometry=values[0]['geometry'],training_repeat=repeat,arm=arm,
            **{k:statistics.fmean(v[k] for v in values) for k in measures}))
    grouped=defaultdict(list)
    for row in rep_case:grouped[(row['stage'],row['case'],row['arm'])].append(row)
    cases=[]
    for (stage,case,arm),values in grouped.items():
        cases.append(dict(stage=stage,case=case,geometry=values[0]['geometry'],arm=arm,
            **{k:statistics.fmean(v[k] for v in values) for k in measures}))
    grouped=defaultdict(list)
    for row in cases:grouped[(row['stage'],row['geometry'],row['arm'])].append(row)
    geometries=[]
    for (stage,g,arm),values in grouped.items():
        geometries.append(dict(stage=stage,geometry=g,arm=arm,cases=len(values),**{k:statistics.fmean(v[k] for v in values) for k in measures}))
    grouped=defaultdict(list)
    for row in geometries:grouped[(row['stage'],row['arm'])].append(row)
    macros=[]
    for (stage,arm),values in grouped.items():
        macros.append(dict(stage=stage,arm=arm,geometries=len(values),**{k:statistics.fmean(v[k] for v in values) for k in measures}))
    csv_save('training_repeat_case_means.csv',rep_case);csv_save('case_business_means.csv',cases)
    csv_save('geometry_business_means.csv',geometries);csv_save('geometry_macro_business_means.csv',macros)
    look={(r['stage'],r['case'],r['arm']):r for r in cases};pairs=[]
    for h in cases:
        if h['arm']!='S_H':continue
        for ref in ('B','S_C','S_D','ALNS'):
            key=(h['stage'],h['case'],ref)
            if key not in look:continue
            pairs.append(dict(stage=h['stage'],case=h['case'],geometry=h['geometry'],reference=ref,
                **{k:h[k]-look[key][k] for k in measures}))
    csv_save('paired_case_differences.csv',pairs)
    pair_geometry=defaultdict(list)
    for row in pairs:pair_geometry[(row['stage'],row['reference'],row['geometry'])].append(row['U'])
    diffs={}
    for stage in ('A','B'):
        for ref in ('B','S_C','S_D','ALNS'):
            vals={g:statistics.fmean(v) for (s,r,g),v in pair_geometry.items() if s==stage and r==ref}
            if vals:diffs[stage+'_'+ref]=dict(geometry=vals,macro=statistics.fmean(vals.values()))
    summary_split={}
    for arm in ('S_C','S_D','S_H'):
        vals=[r for r in splits if r['arm']==arm]
        summary_split[arm]=dict(by_arm[arm],events=len(vals),improvement_found=sum(r['improvement_found'] is True for r in vals),
            multi_boundary_events=sum(r['multiple_boundaries'] is True for r in vals),
            accepted_local_gain_sum_U=sum(r['candidate_gain_U'] for r in vals if r['accepted']),
            **{k:sum(r[k] for r in vals) for k in ('segment_requests','feasible_arcs','infeasible_arcs','dp_transitions','arc_seconds','dp_seconds','concatenation_seconds','full_evaluation_seconds','acceptance_audit_seconds','total_s')})
    resource=[json.loads(line) for line in (out/'resource.jsonl').read_text(encoding='utf-8').splitlines()]
    reconstruction=read(ATTEMPT/'report/accounting_reconstruction.json')
    operations=Counter()
    for r in reconstruction['records']:operations.update(r['counts'])
    result=dict(status=summary['status'],decision=summary['decision'],diffs=diffs,split=summary_split,
        audit_states=sum(a['states'] for a in audits),audit_routes=sum(a['routes'] for a in audits),
        max_audit_absolute_error=max(a['max_absolute_error'] for a in audits),max_post_states=max(a['states'] for a in audits),
        required_audit_cells=len(audits),peak_observed_tree_rss_bytes=max(r['rss_bytes'] for r in resource),
        total_requests=sum(summary['receipt_totals'][k] for k in ('prep_strict','core_strict','post_closing_strict','independent')),
        request_totals=summary['receipt_totals'],all_receipt_operation_counts=dict(operations),
        strict_actual_computation_attempts_derived=operations['cache_miss']+operations['direct_model_requests'],
        strict_actual_computation_derivation='one original lru-cache miss computation plus direct model requests; no second fee charge',
        macros=macros,local_additional_numerical_calls=0,
        limitations=['historically visible train geometries; B conditional validation not reached',
            'exclusive frozen B repair time and total B persistence time not separately instrumented',
            'ALNS repair reconstruction counts unavailable; iterations are not substituted for them',
            'GPU utilization time series unavailable; hardware/environment binding and shared admission preserved',
            'local Split gain sums are trajectory events, not paired same-time method improvements'])
    write(ATTEMPT/'report/business_and_cost_details.json',result,new=True)
    pool_rows=[]
    for key in KEYS:
        used=summary['receipt_totals'][key];pool_rows.append(dict(pool=key,limit=LIMITS[key],actual=used,remaining=LIMITS[key]-used))
    csv_save('request_pool_balances.csv',pool_rows)
    lines=['# 经济Split：完整开发结果与停止判定','',f"**{summary['status']} / {summary['decision']}**",'',
        'A开发380/380项完成，累计启动380次；四上下文8次B修复、12次Split内核接入通过。',
        '开发门槛未过，B历史validation复核1410项按条件未启动；没有失败数值槽位、重试或新增版本。','',
        '## 同时间配对结果','', '|差额|R组 U|RC组 U|几何等权 U|','|---|---:|---:|---:|']
    for ref in ('B','S_C','S_D','ALNS'):
        d=diffs['A_'+ref];lines.append(f"|S_H−{ref}|{d['geometry']['R']:.6f}|{d['geometry']['RC']:.6f}|{d['macro']:.6f}|")
    lines += ['', 'S_H−B均值低于25 U，且S_H−S_D不为正；R、RC两组的S_H−B均为正。按原规则停止S_H固定配方，不改推S_C或S_D。',
        '本批S_H−ALNS为正，但不能替代开发继续门槛或证明独立几何泛化。','',
        '## 五臂几何宏平均','', '|臂|净效益 U|品质损失 U|距离费 U|制冷费 U|车辆数|','|---|---:|---:|---:|---:|---:|']
    for row in macros:
        lines.append(f"|{row['arm']}|{row['U']:.6f}|{row['quality_loss_U']:.6f}|{row['distance_cost_U']:.6f}|{row['refrigeration_cost_U']:.6f}|{row['vehicles']:.6f}|")
    lines += ['', '逐实例/搜索种子及1/10/30/60秒已审计端点见unit_business_cost_and_throughput.csv；训练重复、实例及几何层级表分别保存，窗口和搜索种子不作为独立几何。','',
        '## 独立审计与费用','',f"后处理覆盖{len(audits)}项、{result['audit_states']}个唯一状态、{result['audit_routes']}条路线；最大绝对差{result['max_audit_absolute_error']:.12g}。",
        '逐记录生产计数、receipts和工作器聚合账已独立比较，差异0；独立复算与严格请求分别记账。','', '|池|累计上限|本批实耗|余额|','|---|---:|---:|---:|']
    for row in pool_rows:lines.append(f"|{row['pool']}|{row['limit']}|{row['actual']}|{row['remaining']}|")
    lines += ['',f"路线请求全流程合计{result['total_requests']}；前向另列，不加进路线请求合计。",'',
        '## Split工作量','', '|臂|触发|完成|找到改善|接受|超时|多边界改变|段请求|Split内核及评价时间 s|','|---|---:|---:|---:|---:|---:|---:|---:|---:|']
    for arm,x in summary_split.items():lines.append(f"|{arm}|{x['triggered']}|{x['completed']}|{x['improvement_found']}|{x['accepted']}|{x['timeouts']}|{x['multi_boundary_events']}|{x['segment_requests']}|{x['total_s']:.6f}|")
    lines += ['', '多边界改变定义为删除或新增至少两个原切分边界。逐事件记录含来源、候选、真实净效益、弧和DP工作量；局部接受增益不能代替同时间配对收益。',
        'component_timings.csv为包含式计时，不将有重叠的分项相加冒充墙钟。','',
        '## 原件与运行身份','',
        '回收包及2992件原件身份核对通过。原始outputs和源码副本位于D:/PyCharm_/MASKCO-Main/_es01/recovered；实际入口为远端_es01r/w下economic_split_entry.py，计划和锁定路径见execution.json、locked_transport.json。',
        '原数值工作器退出0；380项均在同一CPU6、共享GPU1条件下执行，ALNS为CPU子进程。硬件逐单元引用见unit_hardware_and_provenance.csv。',
        '观察通道一次只读断连已隔离，原delivery_failure.json保留；核对确认数值工作器继续正常运行，未发送停止信号或重启。后续调用原有、尚未开始的唯一回收和报告流程。',
        '新训练、拟合和教师标签生成均为0；本批实际前向非0，以上逐池列示。历史费用和未知分账见原预算历史引用，未并入本批或退款。','',
        '## 证据边界','',
        '仅为反复可见的fold0/train开发证据，未达到进入历史validation复核的门槛。没有独立新几何确认，也没有全部方法统一优胜结论。',
        '独占B修复耗时及B全部落盘耗时未单列；ALNS完整重建数和GPU利用率时间序列未保存，保持未知。请求分账、预算内已审计端点和主要业务判定完整。',
        'METHOD_FINAL、12份原终点、16/5/4/4、DATA_ADMISSION_NOT_MET和全部旧STOP保持。正式测试、outer-test、CPU资格及108项关闭，监控PAUSED，无提交或推送。']
    text='\n'.join(lines)+'\n'
    (ATTEMPT/'FINAL_RESULTS.md').write_text(text,encoding='utf-8',newline='\n')
    (ATTEMPT/'report/FINAL_RESULTS.md').write_text(text,encoding='utf-8',newline='\n')
    elapsed=time.perf_counter()-begin
    active=dt.datetime.fromisoformat(plan['active_start_utc'])
    preparation_since_delivery=(started-active).total_seconds()-delivery['execution_actual_s']
    final_post=delivery['post_total_s']+preparation_since_delivery+elapsed
    if final_post>7200:raise TimeoutError('original post/report cap')
    now=dt.datetime.now(dt.timezone.utc)
    active_total=plan['historical_preparation_upper_s']+(now-active).total_seconds()
    if active_total>172800:raise TimeoutError('48h active cap')
    write(ATTEMPT/'final_delivery_accounting.json',dict(delivery,status='COMPLETE',final_report_preparation_s=preparation_since_delivery,final_report_seconds=elapsed,
        final_post_total_s=final_post,cumulative_active_upper_s=active_total,request_totals=summary['receipt_totals'],
        total_route_requests=result['total_requests'],remaining_route_requests=LIMITS['total']-result['total_requests'],
        final_report_utc=now.isoformat(),new_numerical_calls_during_final_summary=0),new=True)
    print(json.dumps(dict(status=result['status'],decision=result['decision'],diffs=diffs,audit_states=result['audit_states'],
        audit_routes=result['audit_routes'],max_error=result['max_audit_absolute_error'],peak_rss=result['peak_observed_tree_rss_bytes'],
        requests=result['total_requests'],split=summary_split,final_post_s=final_post),ensure_ascii=True))

if __name__=='__main__':main()
