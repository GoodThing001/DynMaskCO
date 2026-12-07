"""Report attempt03 from saved records, with historical unknowns kept separate."""
import csv
import datetime as dt
import json
import math
from pathlib import Path
import time

from completion_lookahead_report import path_metrics, write_csv

ROOT=Path(__file__).resolve().parents[2]
E=ROOT/'C-VRP_Cold-chainVehicleRoutingProblem'
HISTORY=E/'results/static_delivery/completion_lookahead_campaign_20261027'
OUT=HISTORY/'attempt03'
RAW=OUT/'remote/outputs'
CASES=('r101','r201','rc101','rc201')
METRICS=('net_benefit_U','quality_loss_value_U','distance_km','refrigeration_cost_U','used_vehicles')
read=lambda p:json.loads(p.read_text(encoding='utf-8-sig'))
def save(p,v):p.write_text(json.dumps(v,ensure_ascii=False,indent=2,allow_nan=False),encoding='utf-8')
def avg(values):return math.fsum(values)/len(values)


def main():
    begin=time.perf_counter();plan=read(OUT/'execution.json');authorization=read(OUT/'authorization.json')
    completion=read(RAW/'completion.json')
    downloaded=read(OUT/'download_verification.json');identity=read(OUT/'remote/postrun_identity.json')
    if downloaded['status']!='PASS' or identity['status']!='PASS':raise ValueError('delivery identity failed')
    selected=completion.get('selected')
    if selected is None and (RAW/'locked_selection.json').exists():selected=read(RAW/'locked_selection.json')['selected']
    panels=['R1_development','R2_development']+([selected+'_final'] if selected else ['final_unselected'])
    units=[];endpoints=[];pairs=[];case_rows=[];matrix=[];summaries={};coverage={};new_usage={k:0 for k in ('core_strict','post_closing_strict','independent')}
    inherited=set(plan['inherit_successful_cells']);seen=set()
    progress=[json.loads(line) for line in (RAW/'progress.jsonl').read_text(encoding='utf-8').splitlines()]
    started_ids={row['id'] for row in progress if row['phase']=='cell_begin'}
    for panel in panels:
        folder=RAW/panel;final=panel.endswith('_final') or panel=='final_unselected'
        version=selected if final else panel[:2]
        target=(plan['locked_matrices']['final_'+selected] if selected else []) if final else plan['locked_matrices'][version]
        if not target:
            target=[dict(id=None,case=c,seed=s,arm=a,version=None) for c in CASES for s in (4400,4401,4402) for a in ('B','R','ALNS')]
        rows=[]
        for cell in target:
            cid=cell['id'];p=folder/'cells'/(str(cid)+'.json')
            result=read(p) if p.exists() else None
            valid=bool(result and result.get('selected_incumbent_in_budget') and not result.get('failure'))
            state='VALID_60S_UNIT_ONLINE_AUDIT' if valid else 'NOT_STARTED'
            failed_state=folder/'diagnostics'/(str(cid)+'_child_state.json')
            exception_state=folder/'diagnostics'/(str(cid)+'_exception.json')
            if not valid and (cid in started_ids or failed_state.exists() or exception_state.exists()):state='FAILED_NO_VALID_60S_RESULT'
            matrix.append(dict(panel=panel,**cell,status=state,net_benefit_U=result['final']['net_benefit_U'] if valid else None,
                               inherited_from='attempt01' if cid in inherited else None))
            if not valid:continue
            if cid in seen:raise ValueError('duplicate valid slot')
            seen.add(cid)
            if result['timing']['budget_s']!=60 or any(e['elapsed_s']>60 for e in result['history']):raise ValueError('invalid admission clock')
            if cid in inherited:
                original=HISTORY/'remote/outputs/R1_development'
                for category in ('cells','candidates','paths','diagnostics'):
                    for old in (original/category).glob(cid+'*'):
                        if old.is_file() and old.read_bytes()!=(folder/category/old.name).read_bytes():raise ValueError('inherited original changed')
            rows.append(result);counts=result.get('counts',{});phases=result.get('phase_seconds',{})
            pm=path_metrics(folder/'paths'/(cid+'.jsonl'),result['history']) if cell['arm'] in ('R','Q') else {}
            if cell['arm']=='B':pm={'base_paths':counts.get('base_complete',0)}
            total_strict=counts.get('route_requests',0)+counts.get('direct_model_requests',0)
            if cid in inherited:
                core=plan['inherited_accounting']['logical_cells'][cid];post=total_strict-core
            elif cell['arm']=='ALNS':
                usage=result['child_usage'];core=usage['core_strict'];post=usage['post_closing_strict']
            else:
                core=result['quota']['logical_cells'][cid];post=total_strict-core
            if post<0:raise ValueError('negative closing usage')
            effective_iterations=None if cell['arm']=='ALNS' else sum(
                bool(a.get('within_budget')) and a.get('completed_s') is not None and a['completed_s']<=60
                for a in result.get('attempts',[]))
            row=dict(panel=panel,id=cid,case=cell['case'],seed=cell['seed'],arm=cell['arm'],version=cell['version'],
                inherited=cid in inherited,**result['final'],**pm,**counts,
                strict_core=core,strict_closing=post,independent=counts.get('online_independent_routes',0),
                strict_actual_computation_attempts=counts.get('cache_miss',0)+counts.get('direct_model_requests',0),
                iterations=effective_iterations,iterations_per_online_second=effective_iterations/60 if effective_iterations is not None else None,
                configured_iteration_limit=cell['iterations'],
                accepted_improvements=len(result['history'])-1,solve_wall_s=result['elapsed_s'],
                timing=json.dumps(result['timing']),phase_seconds=json.dumps(phases),
                complete_masks_per_online_second=counts.get('mask_returns_in_budget',0)/60 if cell['arm']!='ALNS' else None)
            units.append(row)
            for endpoint,record in result['anytime'].items():
                event=record['incumbent']
                endpoints.append(dict(panel=panel,id=cid,case=cell['case'],seed=cell['seed'],arm=cell['arm'],endpoint_s=int(endpoint),
                    status=record['status'],**{k:event['score'][k] if event else None for k in METRICS}))
        coverage[panel]=dict(expected=36 if final else 48,valid=len(rows),failed=sum(m['panel']==panel and m['status'].startswith('FAILED') for m in matrix))
        coverage[panel]['not_started']=coverage[panel]['expected']-coverage[panel]['valid']-coverage[panel]['failed']
        report_path=folder/'summary.json'
        if not report_path.exists():continue
        report=read(report_path)
        if len(rows)!=coverage[panel]['expected'] or report['audit']['status']!='PASS_REQUIRED_STATES':raise ValueError('incomplete panel qualification')
        for case in CASES:
            arms={r['arm'] for r in rows}
            for arm in arms:
                block=[r for r in rows if r['case']==case and r['arm']==arm]
                if len(block)!=3:raise ValueError('three search repeats required')
                values={k:avg([r['final'][k] for r in block]) for k in METRICS}
                if any(abs(values[k]-report['per_case'][case][arm][k])>1e-7 for k in METRICS):raise ValueError('saved case mean differs')
                case_rows.append(dict(panel=panel,case=case,arm=arm,**values))
            for seed in sorted({r['seed'] for r in rows}):
                one={r['arm']:r['final'] for r in rows if r['case']==case and r['seed']==seed}
                r,b,a=one['R'],one['B'],one['ALNS']
                pair=dict(panel=panel,case=case,seed=seed,R_B=r['net_benefit_U']-b['net_benefit_U'],
                    R_ALNS=r['net_benefit_U']-a['net_benefit_U'],R_Q=r['net_benefit_U']-one['Q']['net_benefit_U'] if 'Q' in one else None,
                    quality_gain=b['quality_loss_value_U']-r['quality_loss_value_U'],distance_gain=b['distance_km']-r['distance_km'],
                    refrigeration_gain=b['refrigeration_cost_U']-r['refrigeration_cost_U'],vehicles_R_minus_B=r['used_vehicles']-b['used_vehicles'])
                if abs(pair['R_B']-pair['quality_gain']-pair['distance_gain']-pair['refrigeration_gain'])>1e-7:raise ValueError('cost decomposition differs')
                pairs.append(pair)
        macro=avg([r['R_B'] for r in pairs if r['panel']==panel])
        if abs(macro-report['mean_R_B'])>1e-7:raise ValueError('four-case macro differs')
        summaries[panel]=report
    if len(summaries)>=2 and selected:
        expected='R2' if summaries['R2_development']['mean_R_B']>summaries['R1_development']['mean_R_B']+1e-7 else 'R1'
        if selected!=expected:raise ValueError('selection rule differs')
    q=completion['quota'];historical=plan['inherited_accounting']['quota']
    for k in new_usage:new_usage[k]=q[k]-historical[k]
    if any(v<0 for v in new_usage.values()):raise ValueError('historical reservation refunded')
    new_usage['total']=sum(new_usage.values())
    pool_reconciliation=None
    if completion['status']=='COMPLETE':
        first_request=read(RAW/'R1_development/R1_dev_r101_4300_ALNS_request.json')
        initial_parent={k:plan['cumulative_request_limits'][k]-first_request['allocation']['limits'][k] for k in historical if k!='forward_attempts'}
        setup={k:initial_parent[k]-historical[k] for k in initial_parent}
        audit_routes=sum(s['audit']['routes'] for s in summaries.values())
        fresh=[u for u in units if not u['inherited']]
        rebuilt=dict(core_strict=setup['core_strict']+sum(u['strict_core'] for u in fresh),
            post_closing_strict=setup['post_closing_strict']+sum(u['strict_closing'] for u in fresh)+audit_routes,
            independent=setup['independent']+sum(u['independent'] for u in fresh)+audit_routes)
        if any(rebuilt[k]!=new_usage[k] for k in rebuilt):raise ValueError('new pool reconciliation differs from unit, warmup and audit records')
        pool_reconciliation=dict(status='PASS_EXACT_NEW_POOLS',setup_requests=setup,
            post_audit_routes=audit_routes,reconstructed=rebuilt)
    for receipt in RAW.rglob('*_merged.json'):
        token=read(receipt)['token']
        if list(RAW.rglob(token+'_merged.json')).__len__()!=1:raise ValueError('duplicate child merge receipt')
    start=dt.datetime.fromisoformat(authorization['start_utc']);now=dt.datetime.now(dt.timezone.utc)
    continuation_s=(now-start).total_seconds();ledger=completion['ledger']
    caps=[json.loads(line) for line in (RAW/'capacity.jsonl').read_text().splitlines()]
    shared=[json.loads(line) for line in (RAW/'shared_resources.jsonl').read_text().splitlines()]
    resources=dict(sampled_tree_peak_RSS_MiB=max(x['rss_bytes'] for x in caps)/2**20,
        shared_free_GPU_MiB_min=min(x['gpu_free_mib'] for x in shared),
        shared_free_GPU_MiB_max=max(x['gpu_free_mib'] for x in shared),
        output_bytes=sum(p.stat().st_size for p in RAW.rglob('*') if p.is_file()))
    local_phase=read(OUT/'local_phase_accounting.json');recovery=read(OUT/'recovery_costs.json')
    post_upper=ledger['post_seconds']+local_phase['new_reporting_preparation_upper_bound_s']+recovery['seconds']+(time.perf_counter()-begin)
    phase_costs=dict(implementation_cumulative_upper_s=1994.7+local_phase['new_implementation_upper_bound_s'],
        post_cumulative_upper_s=post_upper,report_preparation_upper_s=local_phase['new_reporting_preparation_upper_bound_s'],
        new_numeric_post_s=ledger['post_seconds']-1994.7,recovery_s=recovery['seconds'],
        new_report_s=time.perf_counter()-begin,load_cumulative_s=ledger['load_seconds'],
        wait_cumulative_s=ledger['resource_wait_seconds'],GPU_cumulative_s=ledger.get('GPU_allocated_seconds'))
    if post_upper>3600 or phase_costs['implementation_cumulative_upper_s']>7200:raise ValueError('cumulative phase limit reached')
    if continuation_s>14400 or continuation_s+1994.7>28800:raise ValueError('active end-to-end limit reached')
    status=completion['status'];decision=completion.get('decision','NOT_COMPLETE')
    summary=dict(status=status,decision=decision,selected=selected,coverage=coverage,panels=summaries,
        completion=completion,new_usage_exact=new_usage,known_actual_total_including_history=19952279+new_usage['total'],
        conservative_admission_total_including_history=27952279+new_usage['total'],historical=authorization,
        cumulative_pool_occupancy={k:q[k] for k in (*new_usage.keys(),) if k in q},
        old_failed_child_split=dict(core_strict=None,independent=None,known_total=8000000),
        old_pool_verification='NOT_COMPLETE_HISTORICAL_CHILD_SPLIT_UNKNOWN',
        new_pool_reconciliation=pool_reconciliation,
        continuation_pool_verification='PASS_SAVED_EXACT_NEW_USAGE_WITH_CONSERVATIVE_HISTORY',
        total_search_starts=ledger['launch_attempts_total'],new_search_starts=ledger['new_search_starts'],
        continuation_e2e_s=continuation_s,cumulative_active_e2e_s=1994.7+continuation_s,
        phase_costs=phase_costs,resources=resources,
        prior_approval_pause_excluded=True,download=downloaded,source_identity=identity,
        base_budget=[16,5,4,4],monitor='PAUSED',validation_added=0,formal=False,commit=False,push=False)
    unknown=list(RAW.rglob('*_unknown_usage.json'))
    if unknown:
        summary['continuation_pool_verification']='NOT_COMPLETE_NEW_CHILD_USAGE_UNKNOWN'
        summary['known_actual_total_including_history_lower_bound']=summary.pop('known_actual_total_including_history')
        summary['new_unknown_allocations']=[read(p) for p in unknown]
    save(OUT/'summary.json',summary)
    write_csv(OUT/'all_units.csv',units);write_csv(OUT/'anytime_1_10_60.csv',endpoints)
    write_csv(OUT/'per_case.csv',case_rows);write_csv(OUT/'paired_results.csv',pairs);write_csv(OUT/'matrix_status_132.csv',matrix)
    save(OUT/'missing_matrix.json',dict(valid=len(units),target=132,missing=[r for r in matrix if r['status']!='VALID_60S_UNIT_ONLINE_AUDIT']))
    lines=['# 完成收益前瞻修复：预算修订续接结果','',f'**{status} / {decision}**。选定版本：{selected or "未选定"}。','',
        '|阶段|有效单元|失败|未启动|R−B/U|R−Q/U|R−ALNS/U|','|---|---:|---:|---:|---:|---:|---:|']
    for name in panels:
        c=coverage[name];s=summaries.get(name)
        rq=('未设置' if s['mean_R_Q'] is None else f'{s["mean_R_Q"]:.6f}') if s else '缺失'
        lines.append(f'|{name}|{c["valid"]}/{c["expected"]}|{c["failed"]}|{c["not_started"]}|'+
            (f'{s["mean_R_B"]:.6f}|{rq}|{s["mean_R_ALNS"]:.6f}|' if s else '缺失|缺失|缺失|'))
    if status!='COMPLETE':
        lines+=['',f'停止阶段：{completion.get("phase")}。原因：{completion.get("error")}。开发或最终矩阵不完整时，不以部分结果判断方法效果。失败历史不计作有效60秒单元。']
    lines+=['','## 同时间结果与费用','',
        '每实例先平均三个搜索种子，再对四实例等权。品质、距离与制冷收益均定义为B费用减R费用，三者之和为R−B；车辆数另列。',
        '', '|阶段|实例|R−B/U|品质收益/U|距离收益/U|制冷收益/U|车辆R−B|R−ALNS/U|',
        '|---|---|---:|---:|---:|---:|---:|---:|']
    for name in panels:
        for case in CASES:
            block=[r for r in pairs if r['panel']==name and r['case']==case]
            if not block:continue
            lines.append('|'+name+'|'+case+'|'+'|'.join(f'{avg([r[k] for r in block]):.6f}' for k in
                ('R_B','quality_gain','distance_gain','refrigeration_gain','vehicles_R_minus_B','R_ALNS'))+'|')
    if not pairs:lines+=['','完整配对均值尚未形成；单元原金额与1/10/60秒端点见all_units.csv和anytime_1_10_60.csv。']
    if selected:
        lines+=['',f'开发选版：R1={summaries["R1_development"]["mean_R_B"]:.6f}U，R2={summaries["R2_development"]["mean_R_B"]:.6f}U；按原规则锁定{selected}。']
        final_summary=summaries.get(selected+'_final')
        if final_summary:
            positive=sum(x>0 for x in final_summary['R_B'].values());worst=min(final_summary['R_B'].values())
            lines+=['',f'最终门槛实测：R−B={final_summary["mean_R_B"]:.6f}U（门槛≥25U），改善实例{positive}/4（门槛≥3/4），最差实例{worst:.6f}U（门槛≥−25U）。']
    lines+=['','## 分支、吞吐与审计','',
        'all_units.csv逐单元保存完整基本/客户/位置路径、未完成与重复路径、分支选中和预算内接受、有效迭代与吞吐、前向、缓存命中/miss及独立复算。神经臂有效迭代按原attempts中的预算内完整候选计数；严格实际计算尝试为缓存miss加缓存外直接模型调用。phase_seconds保留修复、分支、前向、评价和输出的原计时。',
        '', '|阶段/臂|完整基本路径|完整客户分支|完整位置分支|分支找到源解改善|分支选中|分支接受|有效迭代|',
        '|---|---:|---:|---:|---:|---:|---:|---:|']
    for name in panels:
        for arm in ('B','Q','R','ALNS'):
            block=[r for r in units if r['panel']==name and r['arm']==arm]
            if not block:continue
            total=lambda k:sum(r.get(k,0) or 0 for r in block)
            values=[total(k) for k in ('base_paths','customer_paths','position_paths','branch_beats_source')]
            values += [total('selected_customer_paths')+total('selected_position_paths'),total('accepted_customer_paths')+total('accepted_position_paths'),total('iterations')]
            lines.append('|'+name+'/'+arm+'|'+'|'.join(str(v) if arm!='ALNS' else '未记录' for i,v in enumerate(values))+'|')
    for name,s in summaries.items():
        proof=s['audit'];lines+=['',f'{name}：{proof["status"]}，{proof["states"]}个不同状态、{proof["routes"]}条路线，最大绝对差{proof["max_absolute_error"]:.3g}。']
    lines+=['','## 请求分账与历史原件','',
        '|项目|核心严格|收尾/后处理严格|独立复算|合计|','|---|---:|---:|---:|---:|',
        '|原父进程实测|11945735|125|6419|11952279|',
        '|历史失败ALNS|未知|未知|未知|8000000|',
        '|历史准入保守占用|19945735|125|8006419|27952279|',
        f'|本次新增精确消耗|{new_usage["core_strict"]}|{new_usage["post_closing_strict"]}|{new_usage["independent"]}|{new_usage["total"]}|',
        f'|累计保守占用|{q["core_strict"]}|{q["post_closing_strict"]}|{q["independent"]}|{q["total"]}|',
        '', '历史已知实际合计19,952,279，与准入保守占用27,952,279分别保留。失败800万在核心与独立池各保留800万上界，后续不退款。旧分账仍未知，不能宣布旧独立池或旧全局额度核验通过。',
        '', '本次子进程接收父进程剩余池，成功、异常及父保护退出按落盘账本合并一次。单元在线核心严格请求上限3000万，失败ALNS槽位含历史800万，本次最多2200万；收尾和独立复算使用各自全局池。在线独立审计保留在60秒内。',
        '', 'attempt01的scope失败与attempt02的合计守卫失败原件仍在原路径，原批次继续NOT_COMPLETE；本次只登记attempt03，不修改历史报告或草案。三成功单元的history、候选、金额、计时与消耗原样继承；8次零分支接入结果继承，新增重建0。',
        '', '## 时间、资源与交付','',
        f'本次搜索启动{ledger["new_search_starts"]}/129，累计{ledger["launch_attempts_total"]}/134。历史主工作器184.993605秒、33.015397秒，历史端到端1994.7秒和GPU分配222秒保守扣除。',
        f'续接端到端截至报告{continuation_s:.3f}秒；含历史的累计活动时间{1994.7+continuation_s:.3f}秒。两次人工审批之间无作业运行的暂停不计入；实施、传输、等待、加载/JIT、数值、审计、回收与报告均计入。',
        f'实施累计保守上界{phase_costs["implementation_cumulative_upper_s"]:.3f}秒；回收/后处理/报告累计保守上界{post_upper:.3f}秒，其中本地报告准备按900秒上界计入、原件回收实测{recovery["seconds"]:.3f}秒。加载/JIT累计{ledger["load_seconds"]:.6f}秒、等待累计{ledger["resource_wait_seconds"]:.6f}秒；累计GPU分配{ledger.get("GPU_allocated_seconds",0):.3f}秒。',
        '', '历史阶段分账不足的实施和回收/报告部分，各保守计入1994.7秒。这是有重叠的阶段上界，不能相加当实测总墙钟；加载/JIT历史8.397870秒、等待0.155235秒另保留。',
        '', '```json',json.dumps(ledger,ensure_ascii=False,indent=2),'```','',
        f'CPU{plan["runtime"]["cpu"]}、数值线程1，共享GPU{plan["runtime"]["gpu_index"]}，UUID {plan["runtime"]["gpu_uuid"]}；ALNS禁用GPU。自有树RSS、CPU亲和性、共享负载、显存与输出保护记录位于capacity.jsonl和shared_resources.jsonl。',
        f'自有树采样RSS峰值{resources["sampled_tree_peak_RSS_MiB"]:.3f}MiB，共享空闲显存{resources["shared_free_GPU_MiB_min"]:.0f}—{resources["shared_free_GPU_MiB_max"]:.0f}MiB，数值输出{resources["output_bytes"]}字节。GPU分配时间包含驻留与CPU对照阶段，不是内核时间或能耗。',
        f'回收{downloaded["files"]}件输出SHA通过，{identity["files"]}件载荷首尾身份一致。payload.zip、execution.json及locked_commands.json保存实际实现、配置和运行入口；子进程原日志、history、incumbent与分账位于remote/outputs各阶段的diagnostics目录。',
        '', '## 研究边界','',
        'ALNS实际迭代次数未单独保存在本批原件中，相关字段留空。单元iterations字段的1000000为配置上限，不能用作实际迭代次数；其在线60秒、各请求池消耗、history及费用另有保存记录。',
        '最终继续门槛为R−B四实例等权均值≥25U、至少3/4实例改善、最差实例≥−25U且完整审计通过。R−ALNS单列，超过B不代表超过ALNS。搜索种子不是独立实例；本批仅覆盖两个历史可见几何、四个fold0/train窗口实例。',
        '', 'METHOD_FINAL、12份1440步终点、基础16/5/4/4及全部旧STOP保持。训练、拟合、新监督采集和validation新增均0。正式测试、outer-test、CPU资格、108项统一比较关闭；监控PAUSED，无提交推送。停止仅针对本次配方，MASKCO独立净效益改进研究目标保持。']
    (OUT/'RESULTS.md').write_text('\n'.join(lines)+'\n',encoding='utf-8')
    save(OUT/'campaign_state.json',dict(status=status,decision=decision,selected=selected,coverage=coverage,
        new_search_starts=ledger['new_search_starts'],cumulative_search_starts=ledger['launch_attempts_total'],
        engineering_repairs_used=2,remaining_repairs=0,retry=False,monitor='PAUSED',historical_status='NOT_COMPLETE'))
    print(json.dumps(dict(status=status,decision=decision,selected=selected,coverage=coverage,
                         report_s=time.perf_counter()-begin,new_usage=new_usage)))


if __name__=='__main__':main()
