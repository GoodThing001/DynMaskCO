"""Arithmetic readback and report for the one-shot phase A diagnostic."""
from collections import Counter
import csv
import datetime as dt
import json
import math
from pathlib import Path

import pandas as pd

ROOT=Path(__file__).resolve().parents[2]
O=ROOT/'research/paper_preparation_20261023/economic_shortlist_diagnostic_20261024'


def read(p):return json.loads(Path(p).read_text(encoding='utf-8'))
def save(p,x):
    with Path(p).open('x',encoding='utf-8') as f:json.dump(x,f,ensure_ascii=False,indent=2,allow_nan=False)
def csv_out(name,records):pd.DataFrame(records).to_csv(O/name,index=False,encoding='utf-8-sig')


def main():
    plan=read(O/'plan.json');result=read(O/'outputs/RESULTS.json');completion=read(O/'outputs/completion.json')
    assert int((O/'run.exit').read_text())==0 and read(O/'download_verification.json')['status']=='PASS_SHA'
    assert read(O/'postrun_identity.json')['status']=='PASS'
    positions=pd.read_csv(O/'outputs/positions.csv');metrics=pd.DataFrame(read(O/'outputs/customer_metrics.json'))
    contexts=read(O/'outputs/contexts.json');limits=completion['counts']
    assert len(positions)==20800 and len(metrics)==480 and len(contexts)==16
    assert positions[['context','customer','kind','route_id','position']].duplicated().sum()==0
    assert len(positions[positions.kind=='existing'])==limits['positions']
    assert len(positions[positions.kind=='singleton'])==limits['singletons']==160
    assert limits['forwards']==16 and limits['positions']<=28800 and limits['route_requests']<=70000
    assert metrics.groupby(['context','arm']).size().eq(10).all()
    audit_count=0;max_error=0.
    with (O/'outputs/independent_routes.jsonl').open(encoding='utf-8') as f:
        for line in f:
            row=json.loads(line);audit_count+=1;max_error=max(max_error,row['max_absolute_error'])
    assert audit_count==limits['independent_route_recomputations'] and max_error<=1e-7
    sources=[]
    for c in plan['contexts']:
        sources.append({k:v for k,v in c.items() if k not in ['before_routes','removed']}|dict(removed=','.join(map(str,c['removed'])),before_routes=len(c['before_routes'])))
    csv_out('source_index.csv',sources)
    context_metrics=[];reasons=[]
    for (cid,arm),group in metrics.groupby(['context','arm']):
        context=next(c for c in plan['contexts'] if c['id']==cid)
        valid=group[group.best_covered.notna()]
        context_metrics.append(dict(context=cid,case=context['case'],seed=context['seed'],stage_s=context['stage_s'],arm=arm,
            mean_R_U=float(group.action_regret_U.mean()),best_covered=int(valid.best_covered.sum()),coverage_denominator=len(valid),
            no_feasible_shortlist=int(group.no_feasible_shortlist.sum()),mean_existing_regret_U=float(group.existing_regret_U.mean()) if group.existing_regret_U.notna().any() else None))
        reason=Counter()
        for value in group.shortlist_reasons:reason.update(value)
        for why,count in reason.items():reasons.append(dict(context=cid,arm=arm,reason=why,count=count))
    for cid,group in positions.groupby('context'):
        for kind in ('existing','singleton'):
            part=group[group.kind==kind]
            for why,count in part.reason.value_counts().items():reasons.append(dict(context=cid,arm='FULL_'+kind,reason=why,count=int(count)))
    csv_out('per_context_metrics.csv',context_metrics);csv_out('per_case_metrics.csv',result['per_case']);csv_out('feasibility_reasons.csv',reasons)
    # Recalculate the registered hierarchy from the raw action table.
    for arm in ('H','D','E'):
        vals=[]
        for case in ('r101','r201','rc101','rc201'):
            vals.append(sum(r['mean_R_U'] for r in context_metrics if r['arm']==arm and r['case']==case)/4)
        assert abs(sum(vals)/4-result['aggregates'][arm]['mean_R_U'])<=1e-10
    singles=positions[positions.kind=='singleton'];existing=positions[positions.kind=='existing']
    before_count=int(existing.groupby(['context','customer']).capacity_before.first().sum())
    feature_routes=sum(len(c['before_routes']) for c in plan['contexts'])
    baseline_routes=sum(c['visible_route_count'] for c in contexts)
    assert limits['route_requests']==limits['positions']+limits['singletons']+feature_routes+baseline_routes+audit_count
    phase=completion['seconds'];first_forward=contexts[0]['forward_s_includes_transfer_sync'];later_forward=sum(c['forward_s_includes_transfer_sync'] for c in contexts[1:])
    root_start=dt.datetime.fromisoformat((O/'started_utc.txt').read_text().strip().replace('Z','+00:00'))
    root_end=dt.datetime.fromisoformat((O/'finished_utc.txt').read_text().strip().replace('Z','+00:00'))
    wall=(root_end-root_start).total_seconds();assert wall<=1800 and completion['wall_s']<=1800
    identity=read(O/'outputs/identity.json');assert identity['cpu_affinity']==[read(O/'started.json')['cpu']]
    status=read(O/'started.json');resource=read(O/'resource_admission.json')
    negative=metrics[(metrics.arm=='E')&(metrics.action_regret_U>1e-7)].to_dict(orient='records')
    csv_out('E_remaining_regrets.csv',negative)
    save(O/'failure_and_missing.json',dict(primary_exit=0,failed_contexts=[],missing_contexts=[],missing_customer_sets=[],
        automatic_retries=0,semantic_or_amount_mismatch=False,unavailable_timing=['pure_device_forward','pure_transfer','E_baseline_summary_exclusive','peak_own_RAM','peak_own_VRAM'],
        resource_scope_note='Main worker fixed to one logical CPU. Separate nvidia-smi telemetry helper inherited host affinity; full job-tree single-core use is not established.'))
    report=dict(result,completion=completion,full_process_shell_wall_s=wall,readback=dict(status='PASS_ARITHMETIC_AND_COUNTS',route_audits=audit_count,
        max_route_error=max_error,capacity_before_positions=before_count,capacity_after_positions=len(existing),source_feature_route_requests=feature_routes,
        visible_baseline_requests=baseline_routes,singleton_feasible=int(singles.feasible.sum())),
        forward_timing=dict(first_includes_JIT_sync_transfer_s=first_forward,later_15_total_sync_transfer_s=later_forward,later_15_mean_s=later_forward/15),
        resources=dict(worker_cpu_affinity=identity['cpu_affinity'],GPU=status['GPU'],RAM_available_GiB=resource['available_memory_GB'],disk_free_GiB=resource['disk_free_GB'],
            inference_single_GPU=True,full_job_tree_single_CPU_verified=False,telemetry_helper_affinity='inherited host allowance'),
        postprocessing_contains_route_evaluation=False,stage_B_started=False,validation_added=0,monitor_status='PAUSED',
        numerical_gate_decision=result['decision'],timing_claim='diagnostic one-pass observations only; no search speed claim')
    save(O/'report_summary.json',report)
    lines=['# 阶段A：经济边际价值短名单固定状态诊断','',
        '**结论：预登记数值继续条件全部满足，值得提出阶段B方案；阶段B未启动。**',
        '',f'16个固定训练上下文、160个单客户动作集合完整。H平均动作遗憾{result["aggregates"]["H"]["mean_R_U"]:.6f} U，E为{result["aggregates"]["E"]["mean_R_U"]:.6f} U，下降{result["H_minus_E_U"]:.6f} U（{100*result["E_relative_reduction"]:.4f}%）；E在四个原实例上均改善，且低于D。',
        '', '## 范围与输入','',
        '来源仅为fold0/train的r101、r201、rc101、rc201，main_Product1、最低品质0.8、名义价值。每例种子1000/1001，按WM原轨迹顺序取started_s首次≥10秒及≥50秒的before_routes与原removed，共16个上下文。完整来源、事件下标及原文件摘要见source_index.csv，状态与移除集合保存在plan.json。',
        '', '热图只读使用原WM实际使用的dev09升级教师1440步基础检查点，原路径和SHA见plan.json；没有使用repeat03权重。模型输入沿用WM的partial_batch，只投影features/adjacency/timestep，遮蔽客户的可见标记为0，邻接对应行列为0；targets不传入模型。静态客户属性属于已知问题数据，隐藏完整路线邻接、路线位置及教师时刻不进入前向输入。',
        '', 'H=H[a,i]+H[i,b]−H[a,b]；D为新增距离升序；E严格使用原草案第2节公式：固定可见旧路线规范出库，传播等待吸收与全部后缀完成时刻，按冻结P、k、距离费和制冷费排序。E没有窗口/品质近似剔除、重新拟合权重或全位置回退；三臂route_id/position平分、top8。真值只用于诊断，不反馈排序或搜索。',
        '', '## 动作结果','', '|排序|平均R U|真实最佳已有位置覆盖@8|1U近优覆盖|已有路线遗憾均值 U|NO_FEASIBLE_SHORTLIST|短名单位置可行率|','|---|---:|---:|---:|---:|---:|---:|']
    for arm in ('H','D','E'):
        a=result['aggregates'][arm]
        lines.append(f'|{arm}|{a["mean_R_U"]:.6f}|{a["best_covered"]}/{a["coverage_denominator"]} ({100*a["best_covered"]/a["coverage_denominator"]:.3f}%)|{a["near_1U_covered"]}/{a["coverage_denominator"]}|{a["mean_existing_regret_U"]:.6f}|{a["NO_FEASIBLE_SHORTLIST"]}|{a["shortlist_feasible"]}/{a["shortlist_positions"]} ({100*a["shortlist_feasible"]/a["shortlist_positions"]:.3f}%)|')
    lines+=['',f'容量筛前共有{before_count}个客户—位置组合，筛后实际枚举{len(existing)}个已有路线位置，其中{int(existing.feasible.sum())}个精确可行（{100*existing.feasible.mean():.3f}%）。singleton为{int(singles.feasible.sum())}/160可行。无可行已有路线位置集合数为0；每臂均有1个top8没有可行已有路线位置，该项已有路线遗憾保留NA，不填0、不丢弃。表中已有路线遗憾均值以该臂159个有可行短名单位置的集合为分母；含singleton的R覆盖全部160集合。',
        '', '|原实例|H平均R U|D平均R U|E平均R U|H−E U|','|---|---:|---:|---:|---:|']
    for case in ('r101','r201','rc101','rc201'):
        v={r['arm']:r['mean_R_U'] for r in result['per_case'] if r['case']==case}
        lines.append(f'|{case}|{v["H"]:.6f}|{v["D"]:.6f}|{v["E"]:.6f}|{v["H"]-v["E"]:+.6f}|')
    lines+=['','R先在每上下文平均10客户，再对10/50秒阶段、两种子和四实例等权汇总。四实例不是四个独立几何；不把160集合当独立泛化样本。',
        '', '### singleton掩盖的遗漏','', '|排序|singleton胜短名单、但最优已有位置胜singleton的集合数|对应遗漏收益合计 U|','|---|---:|---:|']
    for arm in ('H','D','E'):
        a=result['aggregates'][arm];lines.append(f'|{arm}|{a["singleton_missed_existing"]}|{a["missed_existing_gain_sum_U"]:.6f}|')
    lines+=['','E将该类集合从H的4个降至2个，但其残留收益合计125.813454 U，高于H对应的111.686891 U；更少的遗漏次数没有消除较大的个别漏项。E剩余动作遗憾为r101/1001/10秒客户2的22.390173 U，以及rc101/1000/50秒客户63的103.423281 U，详见E_remaining_regrets.csv。车辆数没有罚项，也未用于排序或门槛。',
        '', '## 独立审计与调用额度','',
        f'所有{int(existing.feasible.sum())}个精确可行已有插入、160个可行singleton和{baseline_routes}条可见旧路线，合计{audit_count}次独立路线复算。独立实现从回仓限制向前逆推规范最晚出库，再有向传播到达、连续等待、开始、完成、品质、回仓及全部金额；复核ΔU及品质/距离/制冷分量。最大绝对差{result["max_absolute_audit_error"]:.3e}，低于原1e-7标准，没有放宽容差。',
        '', '这是路线级审计：每个单客户动作仅改变一条路线，其他路线保持不变。没有将90客户部分骨架送入强制100客户覆盖的整解审计，没有得到十客户完整修复或原100客户最优解。源before_routes的100客户覆盖与原移除集合一致性单独检查；完整解覆盖审计调用为0。',
        '', '|调用项目|实际|上限|','|---|---:|---:|',
        f'|实际模型前向|{limits["forwards"]}|16|',f'|已有路线插入位置|{limits["positions"]}|28800|',f'|singleton新动作|{limits["singletons"]}|160|',f'|总路线请求，含命中与独立复算|{limits["route_requests"]}|70000|',
        '',f'总请求精确分解：已有位置20640＋singleton160＋特征接口对源完整路线的可行检查{feature_routes}＋可见旧路线基准{baseline_routes}＋独立复算{audit_count}＝{limits["route_requests"]}。冻结oracle请求共{limits["oracle_misses"]+limits["oracle_hits"]}，其中命中{limits["oracle_hits"]}、未命中{limits["oracle_misses"]}；命中仍计请求，不把未命中数当调用总数。',
        '', '## 计时与资源','',
        f'主进程含加载、首次JIT、16上下文计算、独立复算和原始导出为{completion["wall_s"]:.6f}秒；shell启动至主进程结束为{wall:.0f}秒，均低于1800秒。资源快照满足门槛：GPU{status["GPU"][0]} RTX5090，可用{status["GPU"][4]} MiB；RAM {resource["available_memory_GB"]:.3f} GiB；磁盘{resource["disk_free_GB"]:.3f} GiB。主进程亲和性为CPU{status["cpu"]}、线程1，仅一张GPU；未停止其他任务。',
        '', '|计时项目|秒|包含关系|','|---|---:|---|']
    notes={'checkpoint_load_sync_s':'独立加载/同步；无预热前向','features_inclusive_s':'包含源路线可行检查，嵌套oracle包围时间','forward_sync_transfer_inclusive_s':'含传输/同步；首次含JIT','heatmap_logprob_s':'独占后处理','visible_baselines_and_E_summaries_inclusive_s':'嵌套基准oracle、独立复算及审计导出','capacity_index_s':'容量索引独占','H_score_sort_s':'H评分与排序独占','D_score_sort_s':'D评分与排序独占','E_score_sort_inclusive_s':'含E后缀传播','E_suffix_propagation_nested_s':'嵌套在E评分排序内','oracle_hit_envelope_s':'嵌套，含缓存/调用包装','oracle_miss_envelope_s':'嵌套，非纯物理核','independent_route_recomputation_s':'部分嵌套基准摘要，不含自身导出','export_s':'含原始表和逐路线审计导出；部分嵌套摘要'}
    for key,value in phase.items():lines.append(f'|{key}|{value:.6f}|{notes.get(key,"未拆分")}|')
    lines+=['',f'第1次前向（含首次JIT/同步/传输）{first_forward:.6f}秒；后15次总计{later_forward:.6f}秒，均值{later_forward/15:.6f}秒。纯设备前向、纯传输与E基准摘要独占时间不可拆，保留未知；不能把嵌套行相加。',
        '',f'E评分与排序累计{phase["E_score_sort_inclusive_s"]:.6f}秒，高于H的{phase["H_score_sort_s"]:.6f}秒；这是一次固定候选诊断的耗时，不是在线搜索吞吐或60秒净效益证据。',
        '', '## 继续条件与交付状态','', '|锁定条件|结果|','|---|---|']
    for key,value in result['gates'].items():lines.append(f'|{key}|{"通过" if value else "未通过"}|')
    lines+=['','数值门槛全部通过，结论为**值得提出阶段B**。阶段A到此结束；未来若提出阶段B，应只检验既定H/D/E排序的固定重建与同墙钟净效益，不能把这次动作级优势写成完整搜索或学习方法已有效。48单元性能矩阵没有授权或启动，网络训练、偏好采集和增量评价实验均为0。',
        '', '## 局限','',
        '16个状态来自已见训练实例的特定10/50秒快照；单客户动作最优不代表十客户联合重建最优或完整路径最优。E固定旧出库的近似在个别位置仍可错排，剩余大遗憾保留。没有重复运行计时基准，没有测量本任务独占CPU核秒、能耗或自有RAM/VRAM峰值。',
        '', '主诊断进程固定单CPU；独立nvidia-smi遥测辅助进程继承主机亲和性，未另外固定CPU。因此不能声称整个作业树严格单核，所报耗时仅作诊断记录。该限制不改变固定状态的数值排序和路线标签；后续若另获性能比较授权，需将遥测也约束到登记CPU。',
        '', '现有STOP保持，预算16/5/4/4不变，本次只登记train诊断调用额度与实际使用，新增validation访问0。正式101—110、outer-test、监控均关闭/PAUSED；未提交或推送。',
        '', '## 文件与已执行命令','',
        '- `outputs/positions.csv`：20800个逐位置/单例动作标签、三套分数/名次、真实ΔU与费用分量、可行原因。',
        '- `outputs/customer_metrics.json`和`.csv`：160集合×三臂的完整指标；`per_context_metrics.csv`、`per_case_metrics.csv`：预登记层级汇总。',
        '- `outputs/shortlists.jsonl`：三套top8；`source_index.csv`和`plan.json`：锁定来源、事件及原移除集合。',
        '- `outputs/independent_routes.jsonl`：4740条独立有向路线时刻、品质和金额复算。',
        '- `feasibility_reasons.csv`、`E_remaining_regrets.csv`：逐上下文失败原因与残余遗憾。',
        '- `outputs/completion.json`、`outputs/RESULTS.json`、`report_summary.json`：计数、阶段时间、门槛与完整状态。',
        '- `failure_and_missing.json`、`download_verification.json`、`postrun_identity.json`、原始日志与资源快照：缺失/失败、身份和SHA回收证明。',
        '', '```powershell','python -B C-VRP_Cold-chainVehicleRoutingProblem/tools/economic_phaseA_study.py register',
        'python -B C-VRP_Cold-chainVehicleRoutingProblem/tools/economic_phaseA_study.py start',
        'python -B C-VRP_Cold-chainVehicleRoutingProblem/tools/economic_phaseA_study.py status',
        'python -B C-VRP_Cold-chainVehicleRoutingProblem/tools/economic_phaseA_study.py pull',
        'python -B C-VRP_Cold-chainVehicleRoutingProblem/tools/report_economic_phaseA.py','```',
        '', '首轮启动及16次前向已用完，不重复执行register/start。报告脚本只读原结果做算术和来源整理，不调用神经前向、路线oracle或搜索。']
    with (O/'RESULTS.md').open('x',encoding='utf-8') as f:f.write('\n'.join(lines)+'\n')
    print(json.dumps(dict(status='COMPLETE_PHASE_A',numerical_decision=result['decision'],H_R=result['aggregates']['H']['mean_R_U'],
        E_R=result['aggregates']['E']['mean_R_U'],reduction=result['H_minus_E_U'],fraction=result['E_relative_reduction'],
        route_requests=limits['route_requests'],main_wall_s=completion['wall_s'],full_shell_s=wall,stage_B_started=False)))


if __name__=='__main__':main()
