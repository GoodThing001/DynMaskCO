"""Summarise this campaign's original outputs without fitting or route evaluation."""
import csv
import datetime as dt
import json
import math
from pathlib import Path
import time

ROOT=Path(__file__).resolve().parents[2];E=ROOT/'C-VRP_Cold-chainVehicleRoutingProblem'
OUT=E/'results/static_delivery/contextual_removal_campaign_20261027';RAW=OUT/'remote/outputs'
CASES=('r101','r201','rc101','rc201')
def read(p):return json.loads(p.read_text(encoding='utf-8-sig'))
def save(p,x):p.write_text(json.dumps(x,ensure_ascii=False,indent=2,allow_nan=False),encoding='utf-8')
def rows(p):return [json.loads(s) for s in p.read_text().splitlines()]
def write_csv(p,records):
    with p.open('w',encoding='utf-8-sig',newline='') as f:
        w=csv.DictWriter(f,fieldnames=list(records[0]));w.writeheader();w.writerows(records)

def report():
    begin=time.perf_counter();completion=read(RAW/'completion.json');state=read(OUT/'campaign_state.json');versions=[];case_rows=[];group_rows=[];fits=[]
    for version in ('V1','V2'):
        folder=RAW/version
        if not folder.exists():continue
        summary=read(folder/'offline_summary.json');records=rows(folder/'offline_groups.jsonl');training=read(folder/'fits.json')
        if len(records)!=146 or len(training)!=24:raise ValueError('version panel or fit count')
        if len({(r['holdout'],r['arm'],r['seed']) for r in training})!=24 or any(r['updates']!=400 for r in training):raise ValueError('fit identity/endpoints')
        for model in training:
            if model['holdout'] not in CASES or any(g.startswith('new_'+model['holdout']) for g in model['training_group_ids']):raise ValueError('heldout new labels leaked')
            fits.append(dict(version=version,holdout=model['holdout'],arm=model['arm'],seed=model['seed'],updates=model['updates'],scale=model['scale'],seconds=model['seconds'],training_groups=len(model['training_group_ids'])))
        for case in CASES:
            local=[g for g in records if g['case']==case]
            for arm in ('C','N','S','R'):
                metric=summary['per_case'][case][arm]
                for key,value in metric.items():
                    actual=math.fsum(g['metrics'][arm][key] for g in local)/len(local)
                    if abs(actual-value)>1e-9:raise ValueError('group/case aggregation discrepancy')
                case_rows.append(dict(version=version,case=case,arm=arm,groups=len(local),**metric))
            for g in local:
                for arm in ('C','N','S','R'):
                    m=g['metrics'][arm]
                    if abs(m['accept_U']-m['quality_gain_U']-m['distance_gain_U']-m['refrigeration_gain_U'])>1e-7:raise ValueError('accepted gain component identity')
                    group_rows.append(dict(version=version,case=case,group=g['id'],arm=arm,candidates=g['candidates'],**m,audit_levels=';'.join(g['audit_levels'])))
        versions.append(summary)
    labels=rows(RAW/'labels.jsonl');new=read(RAW/'new_groups.json');audit=read(RAW/'label_independent_verification.json')
    if len(labels)>512 or len(new)!=64:raise ValueError('new label/source cap')
    complete=[r for r in labels if r['status']=='COMPLETE'];missing=[r for r in labels if r['status']!='COMPLETE']
    if len({r['id'] for r in labels})!=len(labels):raise ValueError('duplicate label attempt')
    unique={(r['case'],tuple(tuple(route) for route in r['endpoint'])) for r in complete}
    if len(unique)!=audit['states'] or audit['status']!='PASS_REQUIRED_STATES':raise ValueError('label audit coverage')
    capacities=rows(RAW/'capacity.jsonl');resources=rows(RAW/'shared_resources.jsonl')
    identity=read(OUT/'remote/postrun_identity.json');download=read(OUT/'download_verification.json')
    if identity['status']!='PASS' or download['status']!='PASS':raise ValueError('transport/source identity')
    resource=dict(cpu=read(OUT/'execution.json')['runtime']['cpu'],gpu=read(OUT/'execution.json')['runtime']['gpu_index'],
        gpu_uuid=resources[0]['gpu_uuid'],gpu_name=resources[0]['gpu_name'],cpu_model=resources[0]['cpu_model'],
        sampled_owned_tree_peak_rss_mib=max(r['rss_bytes'] for r in capacities)/2**20,
        sampled_shared_gpu_free_mib_min=min(r['gpu_free_mib'] for r in resources),
        sampled_shared_gpu_free_mib_max=max(r['gpu_free_mib'] for r in resources),
        sampled_shared_gpu_utilization_min=min(r['shared_gpu_utilization_percent'] for r in resources),
        sampled_shared_gpu_utilization_max=max(r['shared_gpu_utilization_percent'] for r in resources),
        own_gpu_peak_mib=None,resource_samples=len(resources),capacity_samples=len(capacities))
    ledger=completion['ledger'];start=dt.datetime.fromisoformat(state['budget_clock_start_utc'].replace('Z','+00:00'))
    now=dt.datetime.now(dt.timezone.utc);end_to_end=(now-start).total_seconds()
    if sum(r['updates'] for r in fits)!=ledger['gradient_updates'] or len(fits)!=ledger['fits']:raise ValueError('fit/update ledger')
    label_rows=[]
    for c in CASES:
        r=[x for x in labels if x['case']==c]
        label_rows.append(dict(case=c,sources=sum(g['case']==c for g in new),attempts=len(r),complete=sum(x['status']=='COMPLETE' for x in r),
            incomplete=sum(x['status']!='COMPLETE' for x in r),positive=sum(x['status']=='COMPLETE' and x['labels'][0]>1e-7 for x in r),
            zero_or_negative=sum(x['status']=='COMPLETE' and x['labels'][0]<=1e-7 for x in r),
            mean_complete_delta_U=math.fsum(x['labels'][0] for x in r if x['status']=='COMPLETE')/sum(x['status']=='COMPLETE' for x in r),
            repair_envelope_s=math.fsum(x['seconds'] for x in r)))
    result=dict(status=completion['status'],decision=completion['decision'],versions=versions,
        offline_panel=dict(groups=146,candidates=15864,heldout_cases=list(CASES),independent_unit='case',candidate_selection='75% predicted exact-tie uniform max +25% group uniform'),
        new_labels=dict(attempted=len(labels),complete=len(complete),incomplete=len(missing),sources=len(new),unique_endpoints=len(unique),by_case=label_rows,audit=audit),
        ledger=ledger,quota=completion['quota'],resources=resource,engineering_repairs=state['repair_records'],
        download=download,payload_identity=identity,analysis_reconciliation='PASS_GROUP_CASE_COMPONENT_UPDATE_AND_LABEL_AUDIT_COVERAGE',
        online=dict(status='NOT_STARTED_OFFLINE_GATES_FAILED',cells=ledger['search_units'],C_minus_B_U=None,C_minus_Q_U=None,C_minus_ALNS_U=None,
            quality_loss_difference_U=None,distance_cost_difference_U=None,refrigeration_cost_difference_U=None,throughput=None,accepted_improvements=None),
        confirmation=dict(status='NOT_STARTED_NO_LOCKED_VERSION',cells=0),
        costs=dict(conservative_end_to_end_through_report_s=end_to_end,report_started_utc=now.isoformat(),
            pure_report_seconds=None,independent_audit_separate_seconds=None,independent_audit_timing='included in6.1997s label stage; no separate stopwatch',
            worker_wall_s=ledger['worker_wall_seconds'],gpu_allocated_s=ledger['gpu_allocation_seconds'],queue_s=ledger['resource_wait_seconds']),
        baseline_budget=[16,5,4,4],validation_added=0,METHOD_FINAL_replaced=False,formal_test=False,monitor='PAUSED',
        next_stage='STOP_FIXED_CAMPAIGN_NO_ONLINE_BASELINE_APPLICATION',
        inference='Conditional retrospective selection among historical visited candidates on four seen fold0/train cases; not online or unseen-geometry evidence')
    write_csv(OUT/'offline_case_metrics.csv',case_rows);write_csv(OUT/'offline_group_metrics.csv',group_rows);write_csv(OUT/'fit_costs.csv',fits);write_csv(OUT/'label_coverage.csv',label_rows)
    lines=['# 状态条件化经济移除价值模型：最终报告','',
        f"**{result['status']} / {result['decision']}。** V1、V2均未通过原离线筛查；已按两版规则停止，60秒开发比较和锁定确认均未启动。本批没有同时间C−B、C−Q或C−ALNS成绩。",'',
        '## 版本与一次性判定','',
        '|版本|C−随机接受机会/U|正差实例|C−N/U|C−S/U|判定|','|---|---:|---:|---:|---:|---|']
    for v in versions:
        d=v['differences'];lines.append(f"|{v['version']}|{d['C_R']:.6f}|{v['positive_cases']}/4|{d['C_N']:.6f}|{d['C_S']:.6f}|离线未过|")
    lines+=['','原门槛同时要求C−随机>1U、至少3/4实例为正、C−N>0和C−S>0。两版虽均高于屏蔽状态N与打乱标签S，但均未满足前两项，不能用消融均值绕过STOP。',
        '', '## 逐实例接受机会','', '|版本|实例|随机R/U|C/U|C−R/U|C−N/U|C−S/U|','|---|---|---:|---:|---:|---:|---:|']
    for v in versions:
        for c in CASES:
            p=v['per_case'][c];a={k:p[k]['accept_U'] for k in p}
            lines.append(f"|{v['version']}|{c}|{a['R']:.6f}|{a['C']:.6f}|{a['C']-a['R']:.6f}|{a['C']-a['N']:.6f}|{a['C']-a['S']:.6f}|")
    lines+=['','## 收益与费用取舍','',
        '金额表按同一个被选候选及同一个接受指示量计算。下表为C−R的可接受收益分解；正数代表减少该项费用。完整ΔU包含未接受劣化候选，因此另外列出，不能和接受机会混为一项。',
        '', '|版本|实例|接受品质收益/U|接受距离收益/U|接受制冷收益/U|完整ΔU差/U|完整遗憾差/U|','|---|---|---:|---:|---:|---:|---:|']
    for v in versions:
        for c in CASES:
            p=v['per_case'][c];a=p['C'];b=p['R'];diff=[a[k]-b[k] for k in ('quality_gain_U','distance_gain_U','refrigeration_gain_U','delta_U','regret_U')]
            lines.append('|'+v['version']+'|'+c+'|'+'|'.join(f'{d:.6f}' for d in diff)+'|')
    lines+=['','## 实现、训练与数据身份','',
        '独立扩展`contextual_removal_model.py`为1953参数DeepSets：16→16→16，mean/max汇聚后拼接四维拓扑和六维源状态，42→32→1；两个固定种子6100/6101等权。在线入口保留一次选中集合的原MASKCO热图和B精确修复，未修改公共运行器、第三方源码或METHOD_FINAL。',
        '', '客户特征只用源完整路线的规范出库排程、完成品质余量、货龄、等待、剩余时窗、载量及费用、位置与邻边，另加原客户静态属性。客户ID仅关联数组，候选结果及轨迹位置不进入模型。源不变时缓存特征；N仅保留静态客户列0/13/14/15及原四拓扑，S在训练源组内置换完整标签元组。',
        '', 'V1复用原146组/15864候选与原实例留出映射。V2增加64个源、每源8个均匀集合，源由U1006/1007已接受历史按预锁定顺序等距选取；不因首次改善停止该源补标签。四个留出各使用其余实例标签，新增源及端点重叠按原规则整组隔离。V2离线筛查仍使用原146组面板。',
        '', f"两版共{ledger['fits']}次拟合、{ledger['gradient_updates']}次更新，48份400步终点全部保留；没有最佳根或中间点选择。每版24次拟合，C/N/S各四留出×两根。Adam lr1e-3、L2 1e-4、clip1，每更新4源；V2旧/新来源各0.5，其余配方不变。",'',
        '## 补标签及独立审计','',
        f"512次新增重建全部完成，无2秒缺失；64源覆盖四例各16源/128候选。完整正收益、零及负收益均保留。512端点合并为{audit['states']}个不同完整状态后，逐状态覆盖、容量、时窗、连续等待、品质、回仓及金额复算通过，共{audit['routes']}条独立路线，最大绝对差{audit['max_absolute_error']:.3g}。原归档候选的审计层级未提升。",'',
        '|实例|源|完成重建|正收益|零/负收益|完整ΔU均值/U|','|---|---:|---:|---:|---:|---:|']
    for r in label_rows:lines.append(f"|{r['case']}|{r['sources']}|{r['complete']}|{r['positive']}|{r['zero_or_negative']}|{r['mean_complete_delta_U']:.6f}|")
    q=completion['quota'];lines+=['','## 实耗及资源','',
        f"单CPU{resource['cpu']} / 数值线程1，{resource['cpu_model']}；共享{resource['gpu_name']} GPU{resource['gpu']}，UUID `{resource['gpu_uuid']}`。准入显存、RAM及磁盘均通过。自有树采样RSS峰值{resource['sampled_owned_tree_peak_rss_mib']:.1f}MiB；共享GPU空闲显存范围{resource['sampled_shared_gpu_free_mib_min']:.0f}—{resource['sampled_shared_gpu_free_mib_max']:.0f}MiB，利用率{resource['sampled_shared_gpu_utilization_min']:.0f}—{resource['sampled_shared_gpu_utilization_max']:.0f}%。未采集独占GPU内存峰值或本任务能耗。",'',
        '|项目|实际|授权上限|','|---|---:|---:|',
        f"|小模型拟合/更新|{ledger['fits']} / {ledger['gradient_updates']}|48 / 19200|",
        f"|拟合累计|{ledger['fit_seconds']:.3f}s|5400s|",
        f"|加载/JIT/一次预热|{ledger['load_seconds']:.3f}s|1800s|",
        f"|补标签阶段，含端点独立复算|{ledger['label_seconds']:.3f}s|1800s|",
        f"|资源准入/等待|{ledger['resource_wait_seconds']:.3f}s|1800s|",
        f"|远端主工作器墙钟|{ledger['worker_wall_seconds']:.3f}s|总包内|",
        f"|GPU分配累计|{ledger['gpu_allocation_seconds']:.3f}s|14400s|",
        f"|MASKCO前向|{ledger['maskco_forwards']}，含预热1+标签512|200000|",
        '|60秒搜索/确认|0 / 0|最多64开发+24确认|',
        f"|核心严格请求|{q['core_strict']}|180000000|",
        f"|收尾/后处理严格请求|{q['post_closing_strict']}|2000000|",
        f"|独立复算请求，含在线源/候选审计|{q['independent']}|2000000|",
        f"|总路线请求|{q['total']}|184000000|",'',
        f"端到端从保守起点北京时间09:58计至本报告约{end_to_end:.1f}s，包含本地实现、14项无数据检查、部署预检、远端数值及下载整理。纯数值主程序为52.590s。独立审计另设秒表未记录，包含在补标签阶段，不能把账本`post_seconds=0`解释为没有审计成本。",'',
        '## 历史、失败与边界','',
        '本批启动前资源探测有两项工程故障：GBK标准输出无法编码图标，及资源探测器建议导出缺少available_gb；均保留在campaign_state.json，按两个工程修复名额保守计费，未修改共享环境。沙箱第一次网络连接被拒，随后通过受审批准的网络执行通道连接；未发生真实训练或重建重试。主作业退出0，无主单元失败。',
        '', '本结果支持停止这一个锁定的两版配方：状态特征相对N/S有回顾性平均信号，但未满足原随机对照收益及跨实例稳定性门槛。它不证明状态条件化移除整体无效，也没有证明在线优于基础B、随机池Q或ALNS。当前不具备申请该版本统一比较的证据。',
        '', '研究仅涉及四个历史可见fold0/train实例。原归档存在已访问动作和接受截断偏差；512新标签缓解源内首次接受截断，不能消除分布偏移。搜索种子和源组不作为独立实例，金额不支持未见几何泛化或正式检验。',
        '', 'METHOD_FINAL、12份1440步终点、基础16/5/4/4及全部旧STOP保持；本新campaign成本单列，validation新增0。正式测试/outer-test/CPU资格/108项关闭，监控PAUSED，无提交或推送。',
        '', '## 交付与复查','',
        f"全部{download['files']}件远端输出已下载并逐件SHA通过，载荷{identity['files']}件首尾身份一致。48份小模型参数均已下载；冻结MASKCO大权重只读引用原服务器路径，未下载或替换。",'',
        '- `summary.json`：机器可读总汇总；`offline_case_metrics.csv`和`offline_group_metrics.csv`：逐实例/逐源组C/N/S/R金额及车辆；',
        '- `fit_costs.csv`：48个拟合身份及时间；`remote/outputs/V1|V2/models/`：48份固定终点；对应`fits.json`记录尺度、随机流和训练组；',
        '- `remote/outputs/labels.jsonl`、`new_groups.json`及`label_independent_verification_routes.jsonl`：全部补标签、原端点与路线级审计；',
        '- `remote/run.log`、`capacity.jsonl`、`shared_resources.jsonl`、`completion.json`：原始运行与资源；`execution.json`、`payload_manifest.json`和`locked_transport.json`：执行与运输身份。',
        '', '已执行：`python -B C-VRP_Cold-chainVehicleRoutingProblem/tools/contextual_removal_transport.py inventory`、`package`、`deploy`、`start`、`status`、`pull`。报告复查命令为：',
        '', '```powershell','python -B C-VRP_Cold-chainVehicleRoutingProblem/tools/contextual_removal_report.py','```','',
        '该命令只读取本批文本/JSON并重建汇总，不拟合、不前向、不评价路线或启动搜索。']
    result['costs']['pure_report_seconds']=time.perf_counter()-begin
    save(OUT/'summary.json',result);(OUT/'RESULTS.md').write_text('\n'.join(lines)+'\n',encoding='utf-8')
    state.update(status=completion['status'],decision=completion['decision'],fits=ledger['fits'],gradient_updates=ledger['gradient_updates'],
        new_label_rebuilds=ledger['new_label_rebuilds'],search_units=ledger['search_units'],maskco_forwards=ledger['maskco_forwards'],reported_once=False,
        end_to_end_through_report_s=end_to_end,finished_utc=now.isoformat(),remote_exit=0)
    save(OUT/'campaign_state.json',state)
    (OUT/'README.md').write_text('# 状态条件化经济移除价值模型\n\n**COMPLETE / STOP_CONTEXTUAL_REMOVAL_TWO_VERSION_RULE**。两版离线未过；在线开发及确认未启动。\n\n[最终报告](RESULTS.md)；[机器总汇总](summary.json)；原参数、标签与日志在remote/。\n\nMETHOD_FINAL、12终点、基础16/5/4/4及既有STOP保持；validation新增0，正式测试关闭、监控PAUSED，无提交推送。\n',encoding='utf-8')
    print(json.dumps(dict(status=result['status'],decision=result['decision'],fits=ledger['fits'],updates=ledger['gradient_updates'],labels=len(labels),searches=ledger['search_units'],report_seconds=result['costs']['pure_report_seconds'])))

if __name__=='__main__':report()
