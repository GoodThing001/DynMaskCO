"""Reconcile saved economic SWAP* cells, action counts and request pools."""
import csv
import datetime as dt
import json
import math
from pathlib import Path
import time

from completion_lookahead_report import write_csv

ROOT=Path(__file__).resolve().parents[2];E=ROOT/'C-VRP_Cold-chainVehicleRoutingProblem'
OUT=E/'results/static_delivery/economic_swap_star_campaign_20261027/attempt01';RAW=OUT/'remote/outputs'
CASES=('r101','r201','rc101','rc201');ARMS=('B','G','D','Q','ALNS')
METRICS=('net_benefit_U','quality_loss_value_U','distance_km','refrigeration_cost_U','used_vehicles')
read=lambda p:json.loads(p.read_text(encoding='utf-8-sig'))
def save(p,v):p.write_text(json.dumps(v,ensure_ascii=False,indent=2,allow_nan=False),encoding='utf-8')
def avg(rows):return math.fsum(rows)/len(rows)


def main():
    begin=time.perf_counter();plan=read(OUT/'execution.json');completion=read(RAW/'completion.json')
    download=read(OUT/'download_verification.json');identity=read(OUT/'remote/postrun_identity.json')
    if download['status']!='PASS' or identity['status']!='PASS':raise ValueError('source or download identity failed')
    selected=completion.get('selected')
    if selected is None and (RAW/'locked_selection.json').exists():selected=read(RAW/'locked_selection.json')['selected']
    progress=[json.loads(line) for line in (RAW/'progress.jsonl').read_text().splitlines()]
    started={r['id'] for r in progress if r['phase']=='cell_begin'}
    panels=['V1_development','V2_development']+([selected+'_final'] if selected else ['final_unselected'])
    units=[];failed_units=[];matrix=[];endpoints=[];per_case=[];pairs=[];reports={};coverage={};seen=set()
    for panel in panels:
        final=panel.endswith('_final') or panel=='final_unselected';version=selected if final else panel[:2];folder=RAW/panel
        targets=plan['locked_matrices'].get('final_'+str(selected),[]) if final else plan['locked_matrices'][version]
        if not targets:targets=[dict(id=None,case=c,seed=s,arm=a,version=None) for c in CASES for s in (4800,4801,4802) for a in ARMS]
        valid=[]
        for cell in targets:
            cid=cell['id'];path=folder/'cells'/(str(cid)+'.json');result=read(path) if path.exists() else None
            good=bool(result and not result.get('failure') and result.get('selected_incumbent_in_budget'))
            state='VALID_60S_ONLINE_AUDIT' if good else ('FAILED_NO_VALID_SCORE' if cid in started else 'NOT_STARTED')
            matrix.append(dict(panel=panel,**cell,status=state,net_benefit_U=result['final']['net_benefit_U'] if good else None))
            if not good:
                if cid in started:
                    failed_units.append(dict(panel=panel,**cell,error=result.get('failure') if result else None,
                        source=str(path.relative_to(OUT)) if result else None,
                        history_states=len(result['history']) if result and 'history' in result else None,
                        elapsed_s=result.get('elapsed_s') if result else None,
                        counts=json.dumps(result['counts']) if result and 'counts' in result else None,
                        quota=json.dumps(result['quota']) if result and 'quota' in result else None,
                        valid_score=False))
                continue
            if cid in seen:raise ValueError('duplicate logical slot')
            seen.add(cid)
            if result['timing']['budget_s']!=60 or any(h['elapsed_s']>60 for h in result['history']):raise ValueError('late incumbent credited')
            valid.append(result);counts=result.get('counts',{});seconds=result.get('phase_seconds',{})
            total_strict=counts.get('route_requests',0)+counts.get('direct_model_requests',0)
            if cell['arm']=='ALNS':core=result['child_usage']['core_strict'];post=result['child_usage']['post_closing_strict']
            else:core=result['quota']['logical_cells'][cid];post=total_strict-core
            if post<0:raise ValueError('negative closing strict requests')
            operations={};history=result['history']
            for old,new in zip(history,history[1:]):
                operator=new.get('operator','ALNS' if cell['arm']=='ALNS' else None)
                if operator is not None:operations[operator]=operations.get(operator,0)+new['score']['net_benefit_U']-old['score']['net_benefit_U']
            effective_B=None if cell['arm']=='ALNS' else counts.get('B_in_budget_rebuilds',0)
            row=dict(panel=panel,id=cid,case=cell['case'],seed=cell['seed'],arm=cell['arm'],version=cell['version'],
                pair_limit=cell['pair_limit'],**result['final'],**counts,strict_core=core,strict_closing=post,
                independent=counts.get('online_independent_routes',0),actual_strict_computation_attempts=counts.get('cache_miss',0)+counts.get('direct_model_requests',0),
                actual_iterations=result['iterations'],configured_iteration_limit=cell['iterations'],B_effective_iterations=effective_B,
                B_throughput_per_s=None if effective_B is None else effective_B/60,accepted_improvements=len(history)-1,
                accepted_B_gain_U=operations.get('B') if cell['arm']!='ALNS' else None,
                accepted_SWAP_gain_U=operations.get('SWAP_STAR',0) if cell['arm']!='ALNS' else None,
                solve_wall_s=result['elapsed_s'],initialization_s=result['timing']['initialization_s'],
                closing_s=result['timing']['closing_audit_s'],overrun_s=result['timing']['search_overrun_s'],
                swap_seconds=seconds.get('swap_all_inclusive_s',0) if cell['arm']!='ALNS' else None,
                phase_seconds=json.dumps(seconds),unaccepted_B_at_end=result.get('unaccepted_B_at_end'),
                queue_remaining_at_end=result.get('queue_remaining_at_end'))
            units.append(row)
            for t,e in result['anytime'].items():
                h=e['incumbent'];endpoints.append(dict(panel=panel,id=cid,case=cell['case'],seed=cell['seed'],arm=cell['arm'],
                    endpoint_s=int(t),status=e['status'],**{k:h['score'][k] if h else None for k in METRICS}))
        coverage[panel]=dict(expected=60,valid=len(valid),failed=sum(r['panel']==panel and r['status'].startswith('FAILED') for r in matrix))
        coverage[panel]['not_started']=60-coverage[panel]['valid']-coverage[panel]['failed']
        summary_path=folder/'summary.json'
        if not summary_path.exists():continue
        report=read(summary_path)
        if len(valid)!=60 or report['audit']['status']!='PASS_REQUIRED_STATES':raise ValueError('panel audit incomplete')
        for case in CASES:
            for arm in ARMS:
                block=[r for r in valid if r['case']==case and r['arm']==arm]
                if len(block)!=3:raise ValueError('missing search repeat')
                means={k:avg([r['final'][k] for r in block]) for k in METRICS}
                if any(abs(means[k]-report['per_case'][case][arm][k])>1e-7 for k in METRICS):raise ValueError('case mean differs')
                per_case.append(dict(panel=panel,case=case,arm=arm,**means))
            for seed in sorted({r['seed'] for r in valid}):
                block={r['arm']:r for r in valid if r['case']==case and r['seed']==seed}
                g,b=block['G']['final'],block['B']['final']
                row=dict(panel=panel,case=case,seed=seed,G_B=g['net_benefit_U']-b['net_benefit_U'],
                    G_D=g['net_benefit_U']-block['D']['final']['net_benefit_U'],G_Q=g['net_benefit_U']-block['Q']['final']['net_benefit_U'],
                    G_ALNS=g['net_benefit_U']-block['ALNS']['final']['net_benefit_U'],
                    D_B=block['D']['final']['net_benefit_U']-b['net_benefit_U'],Q_B=block['Q']['final']['net_benefit_U']-b['net_benefit_U'],
                    quality_gain=b['quality_loss_value_U']-g['quality_loss_value_U'],distance_gain=b['distance_km']-g['distance_km'],
                    refrigeration_gain=b['refrigeration_cost_U']-g['refrigeration_cost_U'],vehicles_G_minus_B=g['used_vehicles']-b['used_vehicles'])
                if abs(row['G_B']-row['quality_gain']-row['distance_gain']-row['refrigeration_gain'])>1e-7:raise ValueError('amount decomposition differs')
                for arm in ('G','D','Q'):
                    base_n=block['B']['counts']['B_in_budget_rebuilds'];n=block[arm]['counts']['B_in_budget_rebuilds']
                    row[arm+'_B_rebuild_count_difference']=n-base_n
                    row[arm+'_B_throughput_loss_fraction']=(base_n-n)/base_n if base_n else None
                pairs.append(row)
        for metric,value in report['means'].items():
            if abs(avg([r[metric] for r in pairs if r['panel']==panel])-value)>1e-7:raise ValueError('equal-case macro differs')
        reports[panel]=report
    if selected and selected+'_final' not in reports:
        panel=selected+'_final';saved=[r for r in units if r['panel']==panel]
        for case in CASES:
            for arm in ARMS:
                group=[r for r in saved if r['case']==case and r['arm']==arm]
                if len(group)==3:per_case.append(dict(panel=panel,case=case,arm=arm,
                    **{k:avg([r[k] for r in group]) for k in METRICS}))
            for seed in (4800,4801,4802):
                block={r['arm']:r for r in saved if r['case']==case and r['seed']==seed}
                if set(block)!=set(ARMS):continue
                g,b=block['G'],block['B']
                row=dict(panel=panel,case=case,seed=seed,
                    G_B=g['net_benefit_U']-b['net_benefit_U'],G_D=g['net_benefit_U']-block['D']['net_benefit_U'],
                    G_Q=g['net_benefit_U']-block['Q']['net_benefit_U'],G_ALNS=g['net_benefit_U']-block['ALNS']['net_benefit_U'],
                    D_B=block['D']['net_benefit_U']-b['net_benefit_U'],Q_B=block['Q']['net_benefit_U']-b['net_benefit_U'],
                    quality_gain=b['quality_loss_value_U']-g['quality_loss_value_U'],distance_gain=b['distance_km']-g['distance_km'],
                    refrigeration_gain=b['refrigeration_cost_U']-g['refrigeration_cost_U'],vehicles_G_minus_B=g['used_vehicles']-b['used_vehicles'])
                if abs(row['G_B']-row['quality_gain']-row['distance_gain']-row['refrigeration_gain'])>1e-7:raise ValueError('partial amount decomposition differs')
                for arm in ('G','D','Q'):
                    base_n=b['B_in_budget_rebuilds'];n=block[arm]['B_in_budget_rebuilds']
                    row[arm+'_B_rebuild_count_difference']=n-base_n
                    row[arm+'_B_throughput_loss_fraction']=(base_n-n)/base_n if base_n else None
                pairs.append(row)
    if selected and len(reports)>=2:
        expected='V2' if reports['V2_development']['means']['G_B']>reports['V1_development']['means']['G_B']+1e-7 else 'V1'
        if selected!=expected:raise ValueError('selection rule differs')
    quota=completion['quota'];ledger=completion['ledger'];pool_proof=None
    cost_receipts=[read(p) for p in RAW.glob('*/cells/*.json')]
    if len(cost_receipts)==ledger['search_units_started']:
        setup=read(RAW/'integration_equivalence.json')['contexts'][-1]['quota'];audit_n=sum(r['audit']['routes'] for r in reports.values())
        costs=[]
        for r in cost_receipts:
            counts=r['counts'];cid=r['id']
            core=r['child_usage']['core_strict'] if r['arm']=='ALNS' else r['quota']['logical_cells'][cid]
            post=(r['child_usage']['post_closing_strict'] if r['arm']=='ALNS' else
                  counts['route_requests']+counts['direct_model_requests']-core)
            costs.append(dict(id=cid,status='FAILED' if r['failure'] else 'COMPLETE',core_strict=core,
                post_closing_strict=post,independent=counts['online_independent_routes'],
                forward_attempts=counts.get('forward_attempts',0),cache_miss=counts['cache_miss'],
                cache_hit=counts['cache_hit'],direct_model_requests=counts['direct_model_requests']))
        rebuilt={k:setup[k]+sum(r[k] for r in costs)+(audit_n if k!='core_strict' else 0)
                 for k in ('core_strict','post_closing_strict','independent')}
        rebuilt['forward_attempts']=setup['forward_attempts']+sum(r['forward_attempts'] for r in costs)
        if any(rebuilt[k]!=quota[k] for k in rebuilt):raise ValueError('global pool reconciliation differs')
        pool_proof=dict(status='PASS_EXACT_ALL_POOLS' if completion['status']=='COMPLETE' else 'PASS_EXACT_ALL_STARTED_COSTS',
            receipts=len(costs),failed_receipts=sum(r['status']=='FAILED' for r in costs),
            setup={k:setup[k] for k in rebuilt},post_audit_routes=audit_n,reconstructed=rebuilt)
        write_csv(OUT/'all_started_costs.csv',costs)
    unknown=[read(p) for p in RAW.rglob('*_unknown_usage.json')]
    source_prior=read(E/'results/static_delivery/completion_lookahead_campaign_20261027/attempt03/payload_manifest.json')
    source_this=read(OUT/'payload_manifest.json');common=[p for p in source_prior if p.startswith(('C-VRP_','MASKCO_code/'))]
    changed=[p for p in common if source_prior[p]!=source_this.get(p)]
    if changed:raise ValueError('inherited infrastructure source binding changed')
    caps=[json.loads(x) for x in (RAW/'capacity.jsonl').read_text().splitlines()]
    resources=[json.loads(x) for x in (RAW/'shared_resources.jsonl').read_text().splitlines()]
    admission=[json.loads(x) for x in (RAW/'admission.jsonl').read_text().splitlines()]
    start=dt.datetime.fromisoformat(plan['budget_start_utc']);now=dt.datetime.now(dt.timezone.utc);elapsed=(now-start).total_seconds()
    status=completion['status'];decision=completion.get('decision','NOT_COMPLETE')
    final=reports.get(str(selected)+'_final')
    if status=='COMPLETE':
        expected=('STOP_ECONOMIC_SWAP_STAR_TWO_VERSION_RULE' if not final['business_pass'] else
                  'STOP_MASKCO_SWAP_STAR_GUIDANCE_RULE' if not final['guidance_pass'] else 'PASS_ECONOMIC_MASKCO_SWAP_STAR_RULE')
        if decision!=expected:raise ValueError('final decision differs')
    summary=dict(status=status,decision=decision,selected=selected,coverage=coverage,panels=reports,completion=completion,
        pool_reconciliation=pool_proof,unknown_child_usage=unknown,download=download,source_identity=identity,
        strict_computation_attempts=dict(cache_miss=quota['operations']['cache_miss'],
            direct_model_requests=quota['operations']['strict_actual_computation_attempts'],
            total=quota['operations']['cache_miss']+quota['operations']['strict_actual_computation_attempts'],
            cache_hit=quota['operations']['cache_hit']),
        inherited_source_bindings=dict(files=len(common),changed=changed),request_pools=quota,
        elapsed_through_report_s=elapsed,report_s=time.perf_counter()-begin,
        resources=dict(sampled_tree_peak_RSS_MiB=max(x['rss_bytes'] for x in caps)/2**20,
            startup_free_GPU_MiB=admission[-1]['gpu_free_mib'],shared_free_GPU_MiB_min=min(x['gpu_free_mib'] for x in resources),
            shared_free_GPU_MiB_max=max(x['gpu_free_mib'] for x in resources),output_bytes=sum(p.stat().st_size for p in RAW.rglob('*') if p.is_file())),
        base_budget=[16,5,4,4],new_search_configurations=6,training=0,fits=0,new_labels=0,validation_added=0,monitor='PAUSED',formal=False)
    arm_means=[];time_rows=[];counter_rows=[]
    for panel,report in reports.items():
        for arm in ARMS:
            arm_means.append(dict(panel=panel,arm=arm,**{k:avg([report['per_case'][c][arm][k] for c in CASES]) for k in METRICS}))
            time_rows.append(dict(panel=panel,arm=arm,**report['phase_seconds'][arm]))
            counter_rows.append(dict(panel=panel,arm=arm,**report['counts'][arm]))
    save(OUT/'summary.json',summary);write_csv(OUT/'all_units.csv',units);write_csv(OUT/'matrix_status_180.csv',matrix)
    write_csv(OUT/'per_case.csv',per_case);write_csv(OUT/'paired_results.csv',pairs);write_csv(OUT/'anytime_1_10_60.csv',endpoints)
    write_csv(OUT/'arm_means.csv',arm_means);write_csv(OUT/'action_time_summary.csv',time_rows);write_csv(OUT/'counter_summary.csv',counter_rows)
    if failed_units:write_csv(OUT/'failed_units.csv',failed_units)
    save(OUT/'missing_matrix.json',dict(valid=len(units),target=180,missing=[r for r in matrix if r['status']!='VALID_60S_ONLINE_AUDIT']))
    lines=['# 冻结MASKCO的经济SWAP*联合动作','',f'**{status} / {decision}**。选定版本：{selected or "未选定"}。','',
        '|阶段|有效槽位|失败|未启动|G−B/U|G−D/U|G−Q/U|G−ALNS/U|D−B/U|Q−B/U|',
        '|---|---:|---:|---:|---:|---:|---:|---:|---:|---:|']
    for panel in panels:
        c=coverage[panel];report=reports.get(panel)
        values='|'.join(f'{report["means"][k]:.6f}' for k in ('G_B','G_D','G_Q','G_ALNS','D_B','Q_B')) if report else '|'.join(['缺失']*6)
        lines.append(f'|{panel}|{c["valid"]}/60|{c["failed"]}|{c["not_started"]}|{values}|')
    if status!='COMPLETE':lines+=['',f'停止阶段：{completion.get("phase")}。原因：{completion.get("error")}。未完整的开发矩阵不用于选版；最终矩阵不完整时不作方法效果判定。失败前incumbent不计有效单元。']
    lines+=['','## 同时间五臂均值','',
        '|阶段/臂|净效益/U|品质损失/U|距离费用/U|制冷费用/U|车辆数|',
        '|---|---:|---:|---:|---:|---:|']
    for row in arm_means:
        lines.append('|'+row['panel']+'/'+row['arm']+'|'+'|'.join(f'{row[k]:.6f}' for k in METRICS)+'|')
    lines+=['','冻结距离费率为1U/km，距离费用与distance_km数值相同。完整单元及1/10/60秒已审计端点另见CSV。',
        '', '## 实例、费用与判定','',
        '每实例先平均三个搜索种子，再四实例等权。费用收益以B费用减G费用定义，品质、距离和制冷收益之和为G−B。',
        '', '|阶段|实例|配对种子|G−B/U|品质收益/U|距离收益/U|制冷收益/U|车辆G−B|G−D/U|G−Q/U|G−ALNS/U|',
        '|---|---|---:|---:|---:|---:|---:|---:|---:|---:|---:|']
    for panel in panels:
        for case in CASES:
            block=[r for r in pairs if r['panel']==panel and r['case']==case]
            if len(block)==3:lines.append('|'+panel+'|'+case+'|3/3|'+'|'.join(f'{avg([r[k] for r in block]):.6f}' for k in
                ('G_B','quality_gain','distance_gain','refrigeration_gain','vehicles_G_minus_B','G_D','G_Q','G_ALNS'))+'|')
            elif block:lines.append('|'+panel+'|'+case+f'|{len(block)}/3|'+'|'.join(['缺失']*8)+'|')
    if status!='COMPLETE':lines+=['','最终已完成区组的逐种子配对保存在paired_results.csv。完整三种子的实例均值仅作已完成部分记录；rc201缺第三种子，不计算最终四实例等权均值或门槛，未进行最终整版后处理审计。']
    if selected:lines+=['',f'开发G−B：V1={reports["V1_development"]["means"]["G_B"]:.6f}U，V2={reports["V2_development"]["means"]["G_B"]:.6f}U；按固定规则锁定{selected}。']
    if final:
        differences=final['differences']['G_B'];lines+=['',f'最终业务门槛：均值{final["means"]["G_B"]:.6f}U（≥25U），严格改善{sum(v>1e-7 for v in differences.values())}/4（≥3/4），最差{min(differences.values()):.6f}U（≥−25U）。',
            f'热图贡献门槛：G−D={final["means"]["G_D"]:.6f}U、G−Q={final["means"]["G_Q"]:.6f}U，各需≥5U。业务门槛和热图门槛分别判定，未改推D/Q。']
    lines+=['','## 联合动作、吞吐与时间','',
        '|阶段/臂|预算内B|未接受B|触发|排队客户对|容量排除|访问|不可行|完成|位置精评|完整解评价|联合接受|自由回插/接受|联合耗时/s|',
        '|---|---:|---:|---:|---:|---:|---:|---:|---:|---:|---:|---:|---|---:|']
    for panel in panels:
        for arm in ('B','G','D','Q'):
            block=[u for u in units if u['panel']==panel and u['arm']==arm]
            if not block:continue
            total=lambda k:sum(u.get(k,0) or 0 for u in block)
            cols=[total(k) for k in ('B_in_budget_rebuilds','B_unaccepted_in_budget','swap_triggers','support_pairs',
                'capacity_excluded_pairs','swap_visited_pairs','swap_infeasible_pairs','swap_complete_pairs','swap_position_requests','swap_full_solution_evaluations','swap_accepted')]
            lines.append('|'+panel+'/'+arm+'|'+'|'.join(str(x) for x in cols)+f'|{total("swap_free_reinsertion_pairs")}/{total("swap_free_reinsertion_accepted")}|{total("swap_seconds"):.6f}|')
    lines+=['','|阶段/臂|原B重建/s|联合动作/s|建支持集/s|排序/s|客户对精评/s|前向同步/s|完整评价/s|独立审计/s|在线输出/s|',
        '|---|---:|---:|---:|---:|---:|---:|---:|---:|---:|']
    for row in time_rows:
        lines.append('|'+row['panel']+'/'+row['arm']+'|'+'|'.join(f'{row[k]:.6f}' if k in row else '未单列' for k in
            ('B_reconstruction_inclusive_s','swap_all_inclusive_s','swap_queue_support_s','swap_queue_sort_s',
             'swap_exact_pair_s','forward_sync_logprob_s','evaluation_s','online_independent_audit_s','online_output_s'))+'|')
    lines+=['','阶段/臂汇总见action_time_summary.csv、counter_summary.csv及arm_means.csv。计时为所列操作包络，原B、联合动作、路线与完整评价存在嵌套。',
        '', '原B和SWAP*的接受收益按history中的operator逐事件分解，保存在all_units.csv；自由回插候选及接受另计，不把全部改善归给自由回插。吞吐损失按同实例/种子G/D/Q与B的预算内完整B次数计算，保存在paired_results.csv。',
        '', '队列仅保存客户对及游标；源解用实际路线tuple比较，变化后失效。G使用首次触发时原B已有H，D按距离排序，Q独立seed+10000排列；支持集仅按跨路线与原需求容量筛选。每个选中客户对枚举删除后两方向全部位置，沿严格可行最大路线U及较小位置平分，再完整评价。',
        '', 'phase_seconds保存建队列、排序、原B、联合动作、前向、评价、审计与输出的实测包络。包含嵌套计时，不能直接相加为墙钟；所有在线成本均在60秒内。预算外完成及未完成候选不提高端点。ALNS实际迭代从原求解返回值记录，1000000另列配置上限。']
    lines+=['','## 独立审计与分池账本','']
    for panel,report in reports.items():
        proof=report['audit'];lines.append(f'- {panel}：{proof["status"]}，{proof["states"]}个不同状态、{proof["routes"]}条路线，最大绝对差{proof["max_absolute_error"]:.3g}。')
    lines+=['','已完成开发矩阵的有效incumbent和终点按原要求进行整版独立复算；最终55个有效单元保留在线与收尾审计，但未进行整版后处理。其余完整客户对保留严格评价层级，不称全部独立审计通过。',
        '', '```json',json.dumps(dict(ledger=ledger,quota={k:quota[k] for k in ('core_strict','post_closing_strict','independent','total','forward_attempts','operations','first_failure')},
            pool_reconciliation=pool_proof,strict_computation_attempts=summary['strict_computation_attempts'],unknown_child_usage=unknown),ensure_ascii=False,indent=2),'```','',
        '缓存miss与绕过缓存的直接模型调用分别记录；两者合计为严格路线实际计算尝试。原operations.strict_actual_computation_attempts字段只记录直接模型调用，未把cache_miss包含在该原字段内。all_started_costs.csv覆盖所有已启动单元，含失败消耗；失败原history与错误见failed_units.csv及原件。',
        '单元上限只约束在线核心严格请求，收尾和独立复算分别走全局池。子进程接收父剩余池，成功和失败消耗合并一次；未知部分不填0。专项新账独立，未退款或重置任何历史成本。',
        '', '## 资源与交付','',
        f'单CPU{plan["runtime"]["cpu"]}、数值线程1、共享5090 GPU{plan["runtime"]["gpu_index"]}；ALNS禁用GPU。端到端截至报告{elapsed:.3f}秒，主工作器{ledger["worker_wall_seconds"]:.3f}秒。资源原记录见admission.jsonl、capacity.jsonl及shared_resources.jsonl。',
        '```json',json.dumps(summary['resources'],ensure_ascii=False,indent=2),'```','',
        f'{download["files"]}件输出下载SHA通过、{identity["files"]}件载荷首尾身份一致；{len(common)}件继承源码绑定未变。原件在remote/，实际源码载荷payload.zip、配置execution.json、命令job.sh及推理入口economic_swap_star_worker.py均保留。',
        '', '12项新增无真实数据测试仅覆盖本动作；scope、分池、子进程剩余额度、失败落盘、单次合并及运输接口继承。四上下文8次真实B接入逐路线、金额与RNG核对，实际消耗单列。无额外机会诊断、回放或性能探测。',
        '', '## 研究与冻结边界','',
        '本批仅四个反复使用的fold0/train窗口实例、两个历史可见几何；搜索种子不是独立实例，不作正式显著性或泛化主张。超过B和超过ALNS分别按本批记录报告。SWAP*保持车辆数，原B仍可改变车辆数。',
        '', 'METHOD_FINAL、12份1440步终点、基础16/5/4/4及全部历史失败、旧STOP保持。新增搜索配方六个沿父谱系登记；训练、拟合、标签和validation新增0。正式101—110、outer-test、CPU资格及108项统一比较关闭，监控PAUSED，无提交推送。停止只针对本配方，整体MASKCO改进目标保持。']
    (OUT/'RESULTS.md').write_text('\n'.join(lines)+'\n',encoding='utf-8')
    save(OUT/'campaign_state.json',dict(status=status,decision=decision,selected=selected,coverage=coverage,
        search_started=ledger['search_units_started'],search_complete=ledger['search_units_complete'],numerical_retries=0,
        extra_engineering_repairs=0,base_budget=[16,5,4,4],monitor='PAUSED',reported_once=False))
    print(json.dumps(dict(status=status,decision=decision,selected=selected,coverage=coverage,pool_proof=pool_proof,
                         elapsed_s=elapsed,report_s=time.perf_counter()-begin)))


if __name__=='__main__':main()
