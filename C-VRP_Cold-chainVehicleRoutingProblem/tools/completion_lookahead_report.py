"""Reconcile and report the locked campaign using saved results only."""
import csv
import datetime as dt
import json
import math
from pathlib import Path
import time

ROOT=Path(__file__).resolve().parents[2];E=ROOT/'C-VRP_Cold-chainVehicleRoutingProblem'
OUT=E/'results/static_delivery/completion_lookahead_campaign_20261027'
SOURCE=OUT/'attempt02';RAW=SOURCE/'remote/outputs'
CASES=('r101','r201','rc101','rc201');MONEY=('net_benefit_U','quality_loss_value_U','distance_km','refrigeration_cost_U','used_vehicles')
def read(p):return json.loads(p.read_text(encoding='utf-8-sig'))
def save(p,x):p.write_text(json.dumps(x,ensure_ascii=False,indent=2,allow_nan=False),encoding='utf-8')
def write_csv(p,records):
    if not records:return
    keys=list(dict.fromkeys(k for row in records for k in row))
    with p.open('w',encoding='utf-8-sig',newline='') as f:
        w=csv.DictWriter(f,fieldnames=keys);w.writeheader();w.writerows(records)

def path_metrics(path,history):
    counts={k:0 for k in ('base_paths','customer_paths','position_paths','late_complete_paths','unfinished_paths','duplicate_ordered_paths','duplicate_route_set_paths',
        'selected_customer_paths','selected_position_paths','accepted_customer_paths','accepted_position_paths')}
    selections={};last_mask=None;seen=set();sets=set()
    if path.exists():
        with path.open(encoding='utf-8') as f:
            for line in f:
                row=json.loads(line);mask=row['mask'];kind=row['kind']
                if mask!=last_mask:seen=set();sets=set();last_mask=mask
                if kind in ('base','customer','position'):
                    counts[kind+'_paths']+=1
                    if not row['before_deadline']:counts['late_complete_paths']+=1
                    route=tuple(tuple(r) for r in row['routes']);route_set=tuple(sorted(route))
                    counts['duplicate_ordered_paths']+=int(route in seen);counts['duplicate_route_set_paths']+=int(route_set in sets)
                    seen.add(route);sets.add(route_set)
                elif kind=='unfinished':counts['unfinished_paths']+=1
                elif kind=='selected_complete':
                    selections[mask]=row['selected_kind']
                    if row['selected_kind'] in ('customer','position'):counts['selected_'+row['selected_kind']+'_paths']+=1
    for event in history:
        kind=selections.get(event['iteration'],'base')
        if kind in ('customer','position'):counts['accepted_'+kind+'_paths']+=1
    return counts

def main():
    begin=time.perf_counter();completion=read(RAW/'completion.json');plan=read(SOURCE/'execution.json');download=read(SOURCE/'download_verification.json');identity=read(SOURCE/'remote/postrun_identity.json')
    if download['status']!='PASS' or identity['status']!='PASS':raise ValueError('download/source identity')
    all_units=[];case_rows=[];paired=[];endpoint_rows=[];panel_summaries={};metrics_by_panel={}
    selected=completion.get('selected');panels=['R1_development','R2_development']+([selected+'_final'] if selected else [])
    for panel in panels:
        folder=RAW/panel
        if not folder.exists():
            metrics_by_panel[panel]=dict(expected_cells=36 if panel.endswith('_final') else 48,actual_cells=0,complete=False)
            continue
        units=[read(p) for p in sorted((folder/'cells').glob('*.json'))]
        summary=read(folder/'summary.json') if (folder/'summary.json').exists() else None
        expected=36 if panel.endswith('_final') else 48
        if summary and (len(units)!=expected or len({r['id'] for r in units})!=expected):raise ValueError('panel cell identities')
        panel_totals={}
        for unit in units:
            if unit.get('failure') or not unit.get('selected_incumbent_in_budget'):continue
            score=unit['final'];counts=unit.get('counts',{});phases=unit.get('phase_seconds',{})
            pm=path_metrics(folder/'paths'/(unit['id']+'.jsonl'),unit['history']) if unit['arm'] in ('R','Q') else {}
            if unit['arm']=='B':pm={'base_paths':counts.get('base_complete',0)}
            accepted=len(unit['history'])-1
            accepted_gain=math.fsum(b['score']['net_benefit_U']-a['score']['net_benefit_U'] for a,b in zip(unit['history'],unit['history'][1:]))
            row=dict(panel=panel,id=unit['id'],case=unit['case'],search_seed=unit['seed'],arm=unit['arm'],version=unit['version'],
                **score,**pm,mask_returns=counts.get('complete_mask_returns') if unit['arm']!='ALNS' else None,
                mask_returns_in_budget=counts.get('mask_returns_in_budget') if unit['arm']!='ALNS' else None,
                accepted_improvements=accepted,accepted_improvement_U=accepted_gain,
                forwards=counts.get('forward_attempts') if unit['arm']!='ALNS' else 0,
                strict_cache_requests=counts.get('route_requests',0),direct_initialization_requests=counts.get('direct_model_requests',0),
                cache_miss=counts.get('cache_miss',0),cache_hit=counts.get('cache_hit',0),online_independent_routes=counts.get('online_independent_routes',0),
                solve_wall_s=unit['elapsed_s'],initialization_s=unit['timing']['initialization_s'],closing_s=unit['timing']['closing_audit_s'],
                overrun_s=unit['timing']['search_overrun_s'],rejected_late=unit['timing']['rejected_late_candidates'],
                repair_all_paths_s=phases.get('repair_all_paths_inclusive_s'),branch_s=phases.get('branch_seconds'),path_output_s=phases.get('path_output_s'),
                forward_s=phases.get('forward_sync_logprob_s'),task_loading_s=unit.get('task_loading_s'))
            all_units.append(row)
            for t,endpoint in unit['anytime'].items():
                e=endpoint['incumbent'];endpoint_rows.append(dict(panel=panel,id=unit['id'],case=unit['case'],arm=unit['arm'],search_seed=unit['seed'],endpoint_s=int(t),
                    endpoint_status=endpoint['status'],net_benefit_U=e['score']['net_benefit_U'] if e else None,
                    quality_loss_value_U=e['score']['quality_loss_value_U'] if e else None,distance_cost_U=e['score']['distance_km'] if e else None,
                    refrigeration_cost_U=e['score']['refrigeration_cost_U'] if e else None,used_vehicles=e['score']['used_vehicles'] if e else None))
        if summary:
            for case in CASES:
                block=[r for r in units if r['case']==case]
                arms=sorted({r['arm'] for r in block})
                for arm in arms:
                    r=[r for r in block if r['arm']==arm]
                    if len(r)!=3:raise ValueError('three search repeats required')
                    metric={k:math.fsum(u['final'][k] for u in r)/3 for k in MONEY}
                    for k in MONEY:
                        if abs(metric[k]-summary['per_case'][case][arm][k])>1e-7:raise ValueError('case aggregation mismatch')
                    case_rows.append(dict(panel=panel,case=case,arm=arm,repeats=3,**metric))
                for seed in sorted({r['seed'] for r in block}):
                    one={r['arm']:r for r in block if r['seed']==seed};r,b,a=one['R']['final'],one['B']['final'],one['ALNS']['final']
                    row=dict(panel=panel,case=case,search_seed=seed,R_minus_B_U=r['net_benefit_U']-b['net_benefit_U'],
                        quality_gain_U=b['quality_loss_value_U']-r['quality_loss_value_U'],distance_gain_U=b['distance_km']-r['distance_km'],
                        refrigeration_gain_U=b['refrigeration_cost_U']-r['refrigeration_cost_U'],vehicle_difference=r['used_vehicles']-b['used_vehicles'],
                        R_minus_ALNS_U=r['net_benefit_U']-a['net_benefit_U'],R_minus_Q_U=r['net_benefit_U']-one['Q']['final']['net_benefit_U'] if 'Q' in one else None)
                    if abs(row['R_minus_B_U']-row['quality_gain_U']-row['distance_gain_U']-row['refrigeration_gain_U'])>1e-7:raise ValueError('paired amount identity')
                    paired.append(row)
            macro={k:math.fsum(row[k] for row in paired if row['panel']==panel)/12 for k in ('R_minus_B_U','quality_gain_U','distance_gain_U','refrigeration_gain_U','R_minus_ALNS_U')}
            if abs(macro['R_minus_B_U']-summary['mean_R_B'])>1e-7:raise ValueError('four-case macro identity')
            panel_summaries[panel]=dict(summary,paired_macro=macro)
        metrics_by_panel[panel]=dict(expected_cells=expected,actual_cells=len(units),complete=summary is not None)
    write_csv(OUT/'all_units.csv',all_units);write_csv(OUT/'per_case.csv',case_rows);write_csv(OUT/'paired_results.csv',paired);write_csv(OUT/'anytime_1_10_60.csv',endpoint_rows)
    for panel in panels:write_csv(OUT/(panel+'_units.csv'),[r for r in all_units if r['panel']==panel])
    ledger=completion['ledger'];state=read(OUT/'campaign_state.json');start=dt.datetime.fromisoformat(state['start_utc']);now=dt.datetime.now(dt.timezone.utc)
    samples=[json.loads(s) for s in (RAW/'shared_resources.jsonl').read_text().splitlines()];caps=[json.loads(s) for s in (RAW/'capacity.jsonl').read_text().splitlines()]
    resource=dict(cpu=plan['runtime']['cpu'],gpu=plan['runtime']['gpu_index'],cpu_model=samples[0]['cpu_model'],gpu_name=samples[0]['gpu_name'],gpu_uuid=samples[0]['gpu_uuid'],
        sampled_tree_peak_RSS_MiB=max(s['rss_bytes'] for s in caps)/2**20,shared_free_gpu_mib_min=min(s['gpu_free_mib'] for s in samples),
        shared_free_gpu_mib_max=max(s['gpu_free_mib'] for s in samples),shared_util_percent_min=min(s['shared_gpu_utilization_percent'] for s in samples),
        shared_util_percent_max=max(s['shared_gpu_utilization_percent'] for s in samples),own_device_peak_mib=None)
    first=read(OUT/'remote/outputs/completion.json')
    known_parent_requests=completion['quota']['total']
    failure_usage=dict(attempt01=dict(status='NOT_COMPLETE',phase='child_scope_before_instance_IO',worker_seconds=first['worker_elapsed_s'],completed=3,
            child_route_requests=0,child_search_started=False),
        attempt02=dict(status='NOT_COMPLETE',phase='ALNS_request_guard',worker_seconds=completion['worker_elapsed_s'],completed_new=0,
            child_admitted_strict_plus_independent_requests=8000000,child_core_strict=None,child_closing_strict=None,child_independent=None,
            child_history='NOT_SAVED_ON_EXCEPTION',child_valid_60s_result=False),
        known_parent_including_inherited_requests=known_parent_requests,
        combined_admitted_requests=known_parent_requests+8000000,
        global_pool_split_verification='NOT_COMPLETE_CHILD_COUNTERS_MISSING',
        unit_guard_basis='strict interface requests plus independent recomputations, conservatively combined; exact strict-only amount not saved')
    coverage=dict(metrics_by_panel)
    if not selected:coverage['final_unselected']=dict(expected_cells=36,actual_cells=0,complete=False,reason='DEVELOPMENT_NOT_COMPLETE_NO_SELECTION')
    summaries=dict(status=completion['status'],decision=completion.get('decision','NOT_COMPLETE'),selected_version=selected,completion=completion,
        panels=panel_summaries,coverage=coverage,resources=resource,download=download,payload_identity=identity,failure_usage=failure_usage,
        reconciliation='PASS_SAVED_GROUP_REPEAT_MACRO_AND_COST_IDENTITIES',end_to_end_through_report_s=(now-start).total_seconds(),
        report_seconds=time.perf_counter()-begin,missing_comparator_results_are_zero=False,
        limits=plan['limits'],base_budget=[16,5,4,4],validation_added=0,formal=False,monitor='PAUSED',inference='two seen train geometries/four window instances; not unseen-space generalization')
    save(OUT/'summary.json',summaries)
    missing=[]
    present={r['id'] for r in all_units}
    for version in ('R1','R2'):
        for cell in plan['locked_matrices'][version]:
            if cell['id'] not in present:missing.append(dict(id=cell['id'],panel=version+'_development',case=cell['case'],seed=cell['seed'],arm=cell['arm'],
                status='FAILED_REQUEST_GUARD_NO_60S_SCORE' if cell['id']=='R1_dev_r101_4300_ALNS' else 'NOT_STARTED',net_benefit_U=None))
    save(OUT/'missing_matrix.json',dict(development=missing,final=dict(status='NOT_STARTED_NO_VERSION_SELECTED',units=36,net_benefit_U=None),
        complete_units=len(all_units),target_units=132,missing_units=132-len(all_units)))
    lines=['# MASKCO引导的有界完成收益前瞻修复','',f"**{summaries['status']} / {summaries['decision']}**。锁定版本：{selected or '未选定'}。",'',
        '## 开发与最终结果','', '|面板|单元|R−B/U|改善实例|最差实例/U|R−Q/U|R−ALNS/U|','|---|---:|---:|---:|---:|---:|---:|']
    for panel in panels:
        s=panel_summaries.get(panel)
        if s:
            lines.append(f"|{panel}|{metrics_by_panel[panel]['actual_cells']}|{s['mean_R_B']:.6f}|{sum(v>0 for v in s['R_B'].values())}/4|{min(s['R_B'].values()):.6f}|{'未设置' if s['mean_R_Q'] is None else format(s['mean_R_Q'],'.6f')}|{s['mean_R_ALNS']:.6f}|")
        else:lines.append(f"|{panel}|{metrics_by_panel.get(panel,{}).get('actual_cells',0)}|NOT_COMPLETE|||||")
    lines+=['','先实例内平均三个搜索种子，再四实例等权；R1/R2均完整开发后按R−B均值选版，差≤1e-7U取R1。Q仅是随机分支点消融，未参与选版。开发收益正负均不阻止预登记的唯一最终比较。',
        '', '## 逐实例与费用','', '|面板|实例|R−B/U|品质收益/U|距离收益/U|制冷收益/U|R−ALNS/U|','|---|---|---:|---:|---:|---:|---:|']
    for panel in panels:
        for case in CASES:
            r=[r for r in paired if r['panel']==panel and r['case']==case]
            if not r:continue
            values=[math.fsum(s[k] for s in r)/3 for k in ('R_minus_B_U','quality_gain_U','distance_gain_U','refrigeration_gain_U','R_minus_ALNS_U')]
            lines.append('|'+panel+'|'+case+'|'+'|'.join(f'{v:.6f}' for v in values)+'|')
    lines+=['','品质、距离及制冷收益均以B费用减R费用定义，三项之和为R−B；未引入车辆数优先或额外罚金。绝对U、费用、车辆、逐搜索种子及1/10/60秒端点分别见per_case.csv、paired_results.csv、all_units.csv和anytime_1_10_60.csv。',
        '', '## 分支与计算机会成本','', '|面板/臂|完整基本路径|完整客户分支|完整位置分支|未完成分支|分支接受数|完整mask返回|接受改善数|','|---|---:|---:|---:|---:|---:|---:|---:|']
    for panel in panels:
        for arm in ('B','Q','R','ALNS'):
            rr=[r for r in all_units if r['panel']==panel and r['arm']==arm]
            if not rr:continue
            total=lambda k:sum(r.get(k,0) or 0 for r in rr)
            values=[total(k) for k in ('base_paths','customer_paths','position_paths','unfinished_paths')]
            branch_accept=total('accepted_customer_paths')+total('accepted_position_paths')
            returns='未单独记录' if arm=='ALNS' else str(total('mask_returns_in_budget'))
            lines.append(f'|{panel}/{arm}|'+'|'.join(str(x) for x in values)+f'|{branch_accept}|{returns}|{total("accepted_improvements")}|')
    lines+=['','完整路径数包含严格评分完成的诊断路径；迟到路径另列，不作为有效incumbent。分支接受数由选中路径与原审计通过history逐mask关联；找到改善、最终选中和预算内通过审计接受分别保留。ALNS没有单独记录MASKCO式repair返回量，该列保持未知，不用迭代数冒充。重复路径、单位时间mask吞吐、全部调用及分阶段耗时在all_units.csv中保留。',
        '', '## 方法与语义','',
        '冻结f0_r0/seed2000/final1440及原MASKCO输入、highest推理、一次热图、均匀remove10、全局top8、合法singleton、精确regret2、无fallback及严格改善。R1先完成基本B，只有未改善时才在最小客户regret差步骤改一次客户顺序；R2另从基本B前缀增加最小位置ΔU差分支。两个附加分支均沿原B完成，不递归分叉。完整U差≤1e-7时保持基本B、客户分支、位置分支的原优先级。',
        '', 'B不记录新修复的内部轨迹；R/Q的前缀、分支选择、附加完整修复、严格评分、日志及接受前独立审计均计入60秒。Q使用相同分支类型，只在合法步骤中均匀随机选择分支点，独立流为搜索种子+10000/+20000；removed流未受其影响。缓存按单元独立。',
        '', '12项新增无数据检查通过，覆盖分支选点、一次动作、前缀独立性、singleton、B改善时跳过分支、完整U平分、未完成/迟到、随机流隔离、额度、矩阵及真实JSON日志。实际四train上下文原B/零分支各一次，共8次重建及4次热图前向，通过离散路线、金额及平分一致性。没有性能pilot、训练、拟合或新监督标签采集。',
        '', '## 审计与边界','']
    for panel,s in panel_summaries.items():
        p=s['audit'];lines.append(f"- {panel}：{p['status']}，{p['states']}个不同完整状态、{p['routes']}条路线，最大绝对误差{p['max_absolute_error']:.3g}。")
    lines+=['','原严格/独立评价逐状态核对覆盖、容量、连续等待、服务时窗、完成品质、规范出库、回仓及金额；所有有效incumbent与终点纳入复算。未接受分支保留原严格层级，没有升级为独立审计通过。',
        '', '本批仅为两个历史可见几何、四个fold0/train窗口实例上的条件性计算研究。搜索种子不是独立实例；新确认流不产生未见空间证据。不进行事后显著性检验，不拼接repeat03或run10排名。通过基础B门槛不自动表示超过ALNS，更不等于正式优胜。',
        '', '## 资源与成本','',
        f"同逻辑CPU{resource['cpu']}、数值线程1；{resource['cpu_model']}，共享{resource['gpu_name']} GPU{resource['gpu']}，UUID `{resource['gpu_uuid']}`。神经臂串行使用同卡；ALNS在GPU禁用的独立单CPU子进程运行。自有树采样RSS峰值{resource['sampled_tree_peak_RSS_MiB']:.1f}MiB，共享空闲显存{resource['shared_free_gpu_mib_min']:.0f}—{resource['shared_free_gpu_mib_max']:.0f}MiB、利用率{resource['shared_util_percent_min']:.0f}—{resource['shared_util_percent_max']:.0f}%。未采集本任务独占GPU峰值或能耗。",'',
        '```json',json.dumps(dict(ledger=ledger,quota=completion['quota'],end_to_end_s=summaries['end_to_end_through_report_s']),ensure_ascii=False,indent=2),'```','',
        '加载/JIT及4次接入前向与实际8次重建保护、搜索初始化、核心60秒、越界、收尾审计、独立后处理及全部排队均单列。包内各请求池独立，不挪用前一campaign未使用额度。全部工程尝试、失败及修复见campaign_state.json和原始日志；缺失不填0。',
        '', '## 交付与停止','',
        f"已回收{download['files']}件原件并逐件SHA通过，{identity['files']}件载荷首尾身份一致。原大权重留既有服务器路径只读使用；没有下载或替换12份原终点。",'',
        '独立推理接口为扩展内completion_lookahead_repair.py的repair_with_completion_lookahead；实际单次运行入口为completion_lookahead_worker.py。execution.json固定参数、种子、平衡顺序及132项申请；remote/outputs/locked_selection.json记录选版和代码身份；payload.zip保留实际执行源码。',
        '', '复查汇总命令（仅读取本批原件，不拟合、不前向、不评价路线或搜索）：','',
        '```powershell','python -B C-VRP_Cold-chainVehicleRoutingProblem/tools/completion_lookahead_report.py','```','',
        'METHOD_FINAL、12终点、基础16/5/4/4及全部旧STOP保持；本次train-only实耗单列，validation新增0。正式测试、outer-test、CPU资格、108项关闭，监控PAUSED，无提交推送。完成后不启动R3、补种子、延时或其他方向。']
    if completion['status']!='COMPLETE':
        proof=read(RAW/'integration_equivalence.json')
        lines=['# 完成收益前瞻修复：未完成批次报告','',
            '**NOT_COMPLETE。** R1开发完成3/48，R2为0/48，最终比较0/36。未选版，未作R−B、R−Q或R−ALNS的四实例收益判定。本批不触发方法效果STOP规则，工程及额度边界导致流程停止。',
            '', '## 终止原因','',
            'attempt01的首个ALNS子进程未继承ContextVar范围策略，在实例读取前被拒。原件保留；第1次工程修复仅通过STATIC_PROFIT_SCOPE_FILE显式传递原scope.json，真实子进程无数据回归通过。修复前后solve、matrix、aggregate、Quota的AST及整个repair模块字节一致，三个成功同语义单元原样继承，没有重跑。',
            '', 'attempt02的ALNS子进程进入真实搜索，随后触发单元8,000,000请求保护，收尾评分再次被同一单元保护拒绝。该次启动到父进程报错约28.688秒，包含子进程启动及失败收尾，不能称为60秒搜索成绩。按触限停止规则结束，不扩大额度或再启动。',
            '', '该执行器的单元计数将严格接口请求和独立复算合并计入800万，是比合同“800万严格请求”更保守的实现口径。失败子进程没有在异常前落盘独立分账和history，因此严格请求本身是否达到800万、独立复算实际数量和中间端点均无法确认。此处不把执行器触限改写成已证实的严格池耗尽，也不据此判定算法性能。',
            '', '## 矩阵与资格','',
            '|阶段|有效完成|失败|未启动|资格|','|---|---:|---:|---:|---|',
            '|R1开发|3/48|1|44|NOT_COMPLETE|','|R2开发|0/48|0|48|NOT_STARTED|','|最终比较|0/36|0|36|未选版、NOT_STARTED|',
            '', '完整未完成名单见missing_matrix.json。三个有效单元仅覆盖r101/4300的B、Q、R；它们不能代替四实例、三搜索重复的开发结果。R1/R2开发差额、最终门槛、R−ALNS、胜平负及选版均保留空值，不填0。',
            '', '## 已完成单元的描述记录','',
            '|实例/种子|臂|最终U|品质损失U|距离费U|制冷费U|车辆|预算内mask返回|接受改善|','|---|---|---:|---:|---:|---:|---:|---:|---:|']
        for r in all_units:
            lines.append(f"|{r['case']}/{r['search_seed']}|{r['arm']}|{r['net_benefit_U']:.6f}|{r['quality_loss_value_U']:.6f}|{r['distance_km']:.6f}|{r['refrigeration_cost_U']:.6f}|{r['used_vehicles']}|{r['mask_returns_in_budget']}|{r['accepted_improvements']}|")
        lines+=['','此表是未完成面板中的单元原件，未用于选版或继续判定。1/10/60秒端点、原费用、分支/吞吐/调用及时间保留在all_units.csv与anytime_1_10_60.csv。原单位不变，距离费系数为1U/km。',
            '', '## 实现与接入证据','',
            '独立模块completion_lookahead_repair.py实现R1客户顺序分支和R2额外位置分支；所有附加路径从基本B前缀独立出发，沿原top8/regret2/singleton完成，只用原一次热图。B已改善时不计算附加路径。完整U平分依次保留B、客户分支、位置分支；未完成或迟到分支不能更新incumbent。',
            '', '12项新无数据检查通过，范围覆盖选点、一次分叉、不可变前缀、singleton、改善时跳过、金额平分、未完成/迟到、RNG隔离、额度、矩阵及真实JSON输出。第1次修复仅新增1项真实子进程范围回归，通过；未重跑未受影响的12项。',
            '', f"四个合法train上下文共8次真实完整重建，原B与新接口零分支模式的离散路线、平分及金额一致：{proof['status']}。使用4次原MASKCO前向；attempt02只增加1次合法train加载/JIT预热，没有新增接入repair。",'',
            '## 分支描述','', '|臂|完整基本路径|完整客户分支|完整位置分支|未完成分支|分支被接受次数|','|---|---:|---:|---:|---:|---:|']
        for r in all_units:
            lines.append(f"|{r['arm']}|{r.get('base_paths',0)}|{r.get('customer_paths',0)}|{r.get('position_paths',0)}|{r.get('unfinished_paths',0)}|{r.get('accepted_customer_paths',0)+r.get('accepted_position_paths',0)}|")
        lines+=['','分支完成、选中、预算内独立审计接受分别保留；迟到及重复路径另外列在CSV。Q采用同类分支，只随机选合法步骤，使用4300+10000/+20000独立流，不改变removed流。尚未完成的ALNS单元无可用60秒端点，不补造其路径或改善次数。',
            '', '## 审计与已知缺口','',
            '三个成功单元原在线接受及收尾均沿冻结独立审计契约执行，完整源和候选符合原硬约束。全矩阵独立后处理、冻结参数末端比较与最终资格检查尚未执行，不补称通过。未接受的完整分支仅保留严格评分层级。ALNS失败history及计数没有保存，不能由原生日志恢复，更未通过重跑补齐。',
            '', '## 资源与实耗','',
            f"CPU{resource['cpu']}，线程1，{resource['cpu_model']}；共享{resource['gpu_name']} GPU{resource['gpu']}（{resource['gpu_uuid']}）。神经臂串行；ALNS子进程CUDA_VISIBLE_DEVICES为空、JAX_PLATFORMS=cpu。attempt02自有树RSS采样峰值{resource['sampled_tree_peak_RSS_MiB']:.1f}MiB，共享空闲显存{resource['shared_free_gpu_mib_min']:.0f}—{resource['shared_free_gpu_mib_max']:.0f}MiB。整卡利用率不是本任务能耗。",'',
            '|项目|实际|','|---|---:|',
            f"|attempt01主工作器|{first['worker_elapsed_s']:.6f}s|",
            f"|attempt02主工作器|{completion['worker_elapsed_s']:.6f}s|",
            f"|两次主工作器累计|{first['worker_elapsed_s']+completion['worker_elapsed_s']:.6f}s|",
            f"|加载/JIT及接入累计|{ledger['load_seconds']:.6f}s|",
            f"|资源准入/等待累计|{ledger['resource_wait_seconds']:.6f}s|",
            f"|MASKCO前向|{ledger['maskco_forwards']}，含4次接入、1次恢复预热|",
            '|真实接入重建|8/8|','|有效60秒单元|3/132|','|训练/拟合/新监督标签|0/0/0|',
            f"|父进程已保存请求总数，含继承|{known_parent_requests}|",
            '|失败ALNS子进程已放行合计请求|8000000，严格/独立分账未知|',
            f"|两者合计已放行请求|{known_parent_requests+8000000}|",'',
            '父进程记录的核心严格、收尾严格、独立复算分账为11,945,735 / 125 / 6,419；ALNS失败部分不在父分账内。全局分池核对标记NOT_COMPLETE，不能只拿父账本宣称全部预算核验通过。800万合计可由最终异常处n=1的原额度守卫与单调计数确定；被守卫拒绝的接口请求没有执行评价，不补造其次数。',
            '', f"端到端从保守起点北京时间10:47至本报告为{summaries['end_to_end_through_report_s']:.1f}秒，含实现、检查、两次部署、修复、失败和回收。GPU独占峰值与内核运行时间未采集，两次作业分配区间及共享负载原样保留。失败成本不退款，不重置新旧额度。",'',
            '## 文件与结论','',
            'attempt01全部原件位于remote/；attempt02全部原件位于attempt02/remote/。两包各30件输出逐件SHA通过，两份载荷各97件首尾身份一致。原权重仅只读使用，未下载或替换12份终点。semantic_reuse_proof.json明确记录三个成功单元的同语义继承。',
            '', 'summary.json保存机器汇总和未知分账；missing_matrix.json保存全部缺项；all_units.csv、anytime_1_10_60.csv保存仅有的三个有效单元；每个单元完整候选、路径及原始history保留在相应outputs/R1_development目录。',
            '', '当前结论仅为NOT_COMPLETE：零分支接入通过，但完整研发矩阵与审计没有完成，不能判断R1/R2的同时间收益或是否值得进入统一比较。资源触限后停止，不用第二次修复名额绕过或扩大请求额度；不启动R3或其他方向。',
            '', '本研究范围仍是两个历史可见几何、四个fold0/train窗口实例；不作未见空间或正式优胜推断。METHOD_FINAL、12终点、基础16/5/4/4及全部旧STOP保持。训练、拟合、新监督采集、validation新增均0；正式测试、outer-test、CPU资格、108项关闭，监控PAUSED，无提交推送。',
            '', '只读复查汇总命令：','', '```powershell','python -B C-VRP_Cold-chainVehicleRoutingProblem/tools/completion_lookahead_report.py','```','',
            '该命令只读取本批JSON/JSONL，不调用权重、前向、评价器、repair或搜索。']
    (OUT/'RESULTS.md').write_text('\n'.join(lines)+'\n',encoding='utf-8')
    (OUT/'README.md').write_text('# 完成收益前瞻修复\n\n**'+summaries['status']+' / '+summaries['decision']+'**。\n\n[完整报告](RESULTS.md)；[机器总汇总](summary.json)。原件在remote/，全部旧身份及监控PAUSED保持。\n',encoding='utf-8')
    state.update(status=completion['status'],decision=summaries['decision'],selected=selected,search_complete=ledger.get('search_units_complete'),end_to_end_report_s=summaries['end_to_end_through_report_s'],reported_once=False)
    save(OUT/'campaign_state.json',state)
    print(json.dumps(dict(status=summaries['status'],decision=summaries['decision'],selected=selected,cells=ledger.get('search_units_complete'),report_seconds=time.perf_counter()-begin)))

if __name__=='__main__':main()
