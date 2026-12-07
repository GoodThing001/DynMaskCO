"""Analyze saved RouteFinder training records without loading or running a model."""
import collections
import json
from pathlib import Path
import statistics as stats

ROOT=Path(__file__).resolve().parents[2]
RESULTS=ROOT/'CC_Compare/results/ten_methods_20261021'


def main():
    source=RESULTS/'run06_routefinder_cada/recovery_r2/remote/outputs/RouteFinder'
    output=RESULTS/'run07_cada_acceptance_rf_analysis'
    epochs=collections.defaultdict(list)
    for line in (source/'training.jsonl').open(encoding='utf-8'):
        row=json.loads(line);d=row['diagnostic'];scores=row['scores']
        x=dict(epoch=row['epoch'],update=row['update'],case=row['case']['case'],condition=row['case']['condition'])
        for target,key in [('profit_U','net_benefit_U'),('distance_km','distance_km'),('quality_loss_U','quality_loss_value_U'),('refrigeration_U','refrigeration_cost_U'),('vehicles','used_vehicles')]:
            x[target]=stats.fmean(s[key] for s in scores)
        for target,key in [('entropy_all_active','mean_entropy'),('depot_probability','mean_depot_probability'),('gradient','policy_grad_norm_before_clipping_and_weight_decay'),('advantage_abs','advantage_abs_mean'),('reward_std_U','reward_std')]:
            x[target]=d[key]
        x['gradient_clipped']=d['policy_grad_norm_before_clipping_and_weight_decay']>1
        steps=[s for s in d.get('diagnostic_steps') or [] if s['step']>0 and s['multi_choice']>0]
        if steps:
            x['raw_abs_r101']=stats.fmean(s['decoder']['raw_abs_mean'] for s in steps)
            x['log_probability_span_r101']=stats.fmean(s['log_probability_span'] for s in steps)
            x['step_entropy_r101']=stats.fmean(s['entropy_mean'] for s in steps)
        epochs[row['epoch']].append(x)
    aggregates=[];conditions=[]
    for epoch,rows in sorted(epochs.items()):
        complete=len(rows)==228
        mean=dict(epoch=epoch,tasks=len(rows),complete=complete)
        for key in ['profit_U','distance_km','quality_loss_U','refrigeration_U','vehicles','entropy_all_active','depot_probability','gradient','advantage_abs','reward_std_U','gradient_clipped']:
            mean[key]=stats.fmean(r[key] for r in rows)
        detailed=[r for r in rows if 'raw_abs_r101' in r]
        mean['scale_diagnostic_cases']=['r101'];mean['scale_diagnostic_tasks']=len(detailed)
        for key in ['raw_abs_r101','log_probability_span_r101','step_entropy_r101']:
            mean[key]=stats.fmean(r[key] for r in detailed) if detailed else None
        aggregates.append(mean)
        grouped=collections.defaultdict(list)
        for r in rows:grouped[json.dumps(r['condition'],sort_keys=True)].append(r)
        for condition,rs in sorted(grouped.items()):
            conditions.append(dict(epoch=epoch,condition=json.loads(condition),tasks=len(rs),profit_U=stats.fmean(r['profit_U'] for r in rs),depot_probability=stats.fmean(r['depot_probability'] for r in rs),vehicles=stats.fmean(r['vehicles'] for r in rs)))
    by_epoch={r['epoch']:r for r in aggregates};a=by_epoch[5];b=by_epoch[10]
    delta={k:b[k]-a[k] for k in ['profit_U','distance_km','quality_loss_U','refrigeration_U','vehicles','depot_probability','gradient','raw_abs_r101','log_probability_span_r101']}
    # Distance cost in the frozen publication model is 1 U/km.
    delta['accounted_profit_U']=-(delta['distance_km']+delta['quality_loss_U']+delta['refrigeration_U'])
    paired=[]
    for left,right in [(3,20),(5,10),(5,20)]:
        x={json.dumps(r['condition'],sort_keys=True)+'/'+r['case']:r for r in epochs[left]}
        y={json.dumps(r['condition'],sort_keys=True)+'/'+r['case']:r for r in epochs[right]}
        if x.keys()!=y.keys() or len(x)!=228:raise ValueError('Epoch case-condition sets differ')
        differences=[y[k]['profit_U']-x[k]['profit_U'] for k in x]
        paired.append(dict(before=left,after=right,tasks=228,mean_difference_U=stats.fmean(differences),declining_tasks=sum(v<0 for v in differences),improving_tasks=sum(v>0 for v in differences)))
    panels=[]
    for name in ['before','epoch20']:
        d=json.loads((source/('train_panel_'+name+'.json')).read_text(encoding='utf-8'));rs=d['records']
        panels.append(dict(panel=name,cursor=d['cursor'],greedy_U=stats.fmean(max(s['net_benefit_U'] for s in r['greedy_scores']) for r in rs),sampled_U=stats.fmean(stats.fmean(s['net_benefit_U'] for s in r['sampled_scores']) for r in rs),initial_U=stats.fmean(r['initial_score']['net_benefit_U'] for r in rs),conditional_entropy=stats.fmean(r['conditional_entropy_mean'] for r in rs),gradient=stats.fmean(r['policy_grad_norm_before_clipping_and_weight_decay'] for r in rs)))
    plan=dict(status='PROPOSED_NOT_AUTHORIZED_NOT_RUN',parent_cursor=4685,parent_checkpoint=str(source/'timeout.pt'),recipe='encoding_unit_rms_plus_legal_logit_rms',single_change='For each live state, center legal output logits and divide by their RMS plus 1e-8 before log_softmax; preserve illegal-action mask.',network_changed=False,optimizer='restore same Adam state',learning_rate=3e-4,weight_decay=1e-6,starts=4,forced_first_excluded=True,train_tasks=559,target_cursor=5244,complete_acceptance_epochs=[22,23],maximum_run_seconds=7200,physical_cpus=1,validation_allowed=False,decision='Compare paired fixed r101 six-condition panels before and after, depot preference, valid-action score span, quality/distance/refrigeration decomposition, native gradients, restore consistency; stop if six-condition gate fails. No 50-epoch extension without this result.',implementation_required='A separately versioned RouteFinder output-logit adapter and continuation entry must be implemented and next-step checked after authorization; current RF entry does not support this recipe.')
    summary=dict(source=str(source),analysis_only=True,RF_updates=0,RF_inference=0,validation=0,epochs=aggregates,conditions=conditions,paired=paired,epoch5_to10=delta,fixed_panels=panels,next_plan=plan)
    (output/'rf_analysis.json').write_text(json.dumps(summary,ensure_ascii=False,indent=2),encoding='utf-8')
    (output/'rf_next_plan.json').write_text(json.dumps(plan,ensure_ascii=False,indent=2),encoding='utf-8')
    lines=['# RouteFinder训练收益下降分析','',
        '同一228项原train任务按轮比较。第21轮仅125项，排除出完整轮均值比较。训练中采样收益是更新过程中的在线记录，不是冻结检查点验证。','',
        '|轮次|采样净效益 U|车辆|品质折损 U|距离 km|制冷 U|返仓概率均值|r101动作跨度|裁剪前梯度|','|---|---|---|---|---|---|---|---|---|']
    for e in [3,5,6,7,8,9,10,11,12,19,20]:
        r=by_epoch[e];lines.append('|'+str(e)+'|'+'|'.join(f'{r[k]:.4f}' for k in ['profit_U','vehicles','quality_loss_U','distance_km','refrigeration_U','depot_probability','log_probability_span_r101','gradient'])+'|')
    lines+=['','## 最有支持的机制','',
        f"第5至10轮净效益下降{-delta['profit_U']:.2f} U。品质折损增加{delta['quality_loss_U']:.2f} U，距离与制冷合计节省{-delta['distance_km']-delta['refrigeration_U']:.2f} U，按冻结目标逐项相抵恰为该下降。平均车辆{a['vehicles']:.2f}降至{b['vehicles']:.2f}，合法返仓概率均值{a['depot_probability']:.4f}降至{b['depot_probability']:.4f}。现象是更长路线带来的品质损失超过费用节省。",
        f"下降从第6轮开始；第11轮车辆回升至{by_epoch[11]['vehicles']:.2f}、净效益回升至{by_epoch[11]['profit_U']:.2f} U，第12轮再次回落。训练呈返仓/合并路线策略摆动，不是单调趋向更优解。",
        f"原生RF输出保留tanh_clipping=0。r101六条件的非强制多选择步骤中，动作log-probability跨度由{a['log_probability_span_r101']:.2f}增至{b['log_probability_span_r101']:.2f}，raw绝对均值由{a['raw_abs_r101']:.2f}增至{b['raw_abs_r101']:.2f}。编码出口单位RMS没有约束训练后decoder的动作间尺度，证据更支持未受限输出尺度扩大伴随返仓偏好摆动。raw绝对均值可能含共同偏移，动作跨度是对共同偏移不敏感的补充证据。",
        f"平均裁剪前梯度由{a['gradient']:.2f}升至{b['gradient']:.2f}，优势绝对均值由{a['advantage_abs']:.4f}升至{b['advantage_abs']:.4f}。每轮实际clip_grad_norm_阈值为1；非零大梯度不代表收益改善，也不代表Adam实际参数步长同比增加。不是CaDA的tanh零导数机制。",
        '', '## 固定面板与证据边界','',
        f"冻结epoch2与epoch20的r101六条件采样均值分别{panels[0]['sampled_U']:.2f}、{panels[1]['sampled_U']:.2f} U；共同初解{panels[0]['initial_U']:.2f} U。固定面板合法返仓、多选择条件熵由{panels[0]['conditional_entropy']:.6f}升至{panels[1]['conditional_entropy']:.6f}，不能写成全局熵坍塌。训练日志entropy_all_active混合不同合法动作数和轨迹状态，不能替代此条件熵。",
        '尺度诊断仅r101六条件有逐步细节，不能外推为38例每步相同。228任务在线均值消除了实例集合变化，但每条由不同训练时刻策略产生。缺少epoch5和epoch10冻结检查点，现有证据没有隔离出唯一的上游因果因素；可以确定业务损失路径，不能证明单一尺度修改一定修好。没有新增RF推理、训练或路线审计。',
        '', '## 一个最小修复建议及下一轮计划','',
        '仅在扩展适配层对合法输出logits做中心化RMS归一化后log_softmax，保留encoding_unit_rms、原网络、Adam/学习率、四起点、强制首动作排除、合法返仓和业务目标。不加tanh，以免把大共同偏移转成另一种饱和。该修复会改变动作概率，是新的适配配方，须独立版本登记。',
        '下一轮从timeout.pt cursor4685恢复模型、Adam、RNG和原11400顺序，接续559任务至cursor5244（补完第21轮，再完成第22/23两个完整轮次），单空闲物理核最多7200秒；完成真实下一步恢复检查，固定六条件面板前后比较，保留逐项损失分解和路线变化，不验证、不直接追加至50轮。通过条件为原六条件门槛，并明确报告净效益是否改善；未改善则不长训。',
        '具体登记见rf_next_plan.json。此方案尚未实施或运行；当前RF训练入口没有该输出配方开关，不能将旧入口原样运行视为执行本建议。',
        '', '复现本次只读分析：`python -B C-VRP_Cold-chainVehicleRoutingProblem/tools/analyze_routefinder_run07.py`。','']
    (output/'RF_ANALYSIS.md').write_text('\n'.join(lines),encoding='utf-8')
    print(json.dumps(dict(epoch5_to10=delta,paired=paired),ensure_ascii=False))


if __name__=='__main__':main()
