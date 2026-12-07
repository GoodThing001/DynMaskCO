"""Assemble the stage-three delivery from completed recorded results."""
import json
import statistics
from pathlib import Path

BASE = Path(__file__).resolve().parent
DATA = json.loads((BASE / 'stage3_summary.json').read_text(encoding='utf-8'))
LINES = ['# 第三阶段最终结果', '', '四个原CPU分支均完成50轮（cursor11400），下一次随机更新恢复一致性及六条件验收通过。每方法各一次四例开发验证完成，16/16例严格可行，最终均采用模型解，共同初解回退0例。RouteFinder独立修复两轮通过，CaDA独立修复两轮未通过；两修复分支均仅train。', '', '正式测试关闭。Ours、数据、物理参数和统计家族保持原身份；全部历史结果、失败和Excel v1/v2/v3保留。', '']


def table(headers, rows):
    LINES.extend(['| ' + ' | '.join(headers) + ' |', '| ' + ' | '.join(['---'] * len(headers)) + ' |'])
    for row in rows:
        LINES.append('| ' + ' | '.join(str(x).replace('|', '\\|').replace('\n', ' ') for x in row) + ' |')
    LINES.append('')


def link(p, label=None):
    p = Path(p).resolve()
    return f'[{label or p.name}](<{p.as_posix()}>)'


def mean(rows, key):
    return statistics.mean(x[key] for x in rows)


LINES.extend(['## 检查点、恢复与资源', '', '四分支保持原配方，从实际保存cursor恢复，未落盘尾部24/4/9/1步保留为旧分支证据。探测更新已丢弃，正式续训前恢复模型、优化器与随机流；四方法没有重训已完成阶段。新阶段每方法限28800秒，最多4个物理核，独立GPU分支本阶段新增训练0秒。', ''])
table(['方法', '父保存cursor', '旧日志cursor', '本阶段更新', '最终cursor/轮', '新增阶段秒', '累计CPU秒', '末轮非零梯度'], [[m['method'], m['identity']['parent_cursor'], m['historical_last_logged_cursor'], m['accounting']['new_updates'], '11400 / 50', f"{m['accounting']['new_stage_elapsed_s']:.3f}", f"{m['cumulative_CPU_elapsed_s']:.3f}", '228/228'] for m in DATA['methods']])
for m in DATA['methods']:
    LINES.extend([f"### {m['method']}", '', f"最终检查点：{link(m['checkpoint']['path'])}", '', f"最终SHA：`{m['checkpoint']['sha256']}`。父SHA：`{m['identity']['parent_checkpoint_sha256']}`。", '', f"作者版本：`{json.dumps(m['identity']['author_pin'], ensure_ascii=False)}`。", '', f"依赖：Python `{m['identity']['python']}`；`{json.dumps(m['identity']['dependencies'], ensure_ascii=False)}`。", '', f"配方：`{json.dumps(m['identity']['recipe'], ensure_ascii=False)}`。", ''])
LINES.extend(['原20份数值源码在独立只读快照中运行，活动树没有回滚；72项冻结内容核验通过。实际环境、源码清单、控制器及访问保护版本见 ' + link(BASE / 'stage3_summary.json') + '。', '', '实际训练启动命令：', ''])
plan = json.loads((BASE / 'launch_plan.json').read_text(encoding='utf-8'))
for c in plan['commands']:
    LINES.extend([f"{c['method']}，CPU {c['cpu']}，外层限时{c['outer_limit_s']}秒：", '', '```text', ' '.join(c['command']), '```', ''])
LINES.extend(['## 六条件验收', '', '每轮38个原100客户train实例×3动力学×80%/85%=228任务；名义货值、20吨、K≤100及严格净效益评价器保持固定。下表为末轮各条件的非零策略梯度批次数/任务数。', ''])
rows = []
for m in DATA['methods']:
    for c in m['condition_review']['condition_wise']:
        rows.append([m['method'], c['condition']['profile'], c['condition']['minimum_quality'], f"{c['nonzero_policy_gradient_batches']}/{c['tasks']}", c['zero_advantage_fraction'], json.dumps(c['native_group_nonzero_batches'], ensure_ascii=False)])
table(['方法', '动力学', '品质', '非零梯度', '零优势比例', '原生参数组非零批次'], rows)
LINES.extend(['## 固定train面板业务收益', '', '同一r101六条件、同一诊断随机流；诊断前后恢复RNG。下表是六条件均值，单位U，不作为验证成绩。', ''])
table(['方法', 'greedy前', 'greedy后', 'greedy变化', '采样均值前', '采样均值后', '采样变化', '共同初解'], [[m['method'], *[f'{z:,.2f}' for z in [mean(m['fixed_panel_business_progress'], 'greedy_before_U'), mean(m['fixed_panel_business_progress'], 'greedy_after_U'), mean(m['fixed_panel_business_progress'], 'greedy_after_U')-mean(m['fixed_panel_business_progress'], 'greedy_before_U'), mean(m['fixed_panel_business_progress'], 'sampled_before_U'), mean(m['fixed_panel_business_progress'], 'sampled_after_U'), mean(m['fixed_panel_business_progress'], 'sampled_after_U')-mean(m['fixed_panel_business_progress'], 'sampled_before_U'), mean(m['fixed_panel_business_progress'], 'common_initial_U')]]] for m in DATA['methods']])
LINES.extend(['POMO与CaR采样均值上升，AM与DeepACO下降；AM greedy均值不变。梯度门槛通过与业务收益改善分别报告。逐条件前后值见Excel“固定train面板v4”和原始汇总。', '', '## 四例开发验证', '', '封存epoch50后，每方法使用活动项目跨study原子总账预约一次。fold0 C2 c205–c208，每例同一CPU94单核、60秒；输入准备、共同初解、候选排程审计及接受计入在线预算。模型加载与train warmup单列。所有最终采用解均在60秒内完成接受；原始elapsed包含终止与收尾审计开销，逾时候选不接受。', ''])
table(['方法', 'c205 U', 'c206 U', 'c207 U', 'c208 U', '均值 U', '可行', '最终初解回退'], [[m['method'], *[f"{x['selected_U']:,.2f}" for x in DATA['validation'] if x['method']==m['method']], f"{mean([x for x in DATA['validation'] if x['method']==m['method']], 'selected_U'):,.2f}", '4/4', '0/4'] for m in DATA['methods']])
LINES.extend(['1/10/60秒incumbent及模型与共同初解的区别（单位U）：', ''])
table(['方法', '实例', '1秒', '10秒', '60秒/最终模型', '共同初解', '最终来源', '总实测秒'], [[x['method'], x['case'], *[f"{x['anytime'][t]['incumbent']['score']['net_benefit_U']:,.2f}" for t in ['1','10','60']], f"{x['initial_U']:,.2f}", x['origin'], f"{x['elapsed_s']:.3f}"] for x in DATA['validation']])
LINES.extend(['开发验证条件为main_Product1、品质下限80%、名义货值。CaR的四例1秒incumbent为共同初解，10/60秒均已有模型改进；最终16例全部为EPOCH50_POLICY。终止状态均为BUDGET_EXHAUSTED，failure为空，表示预先约定的搜索时间耗尽。CaR c206有4份逾时候选被拒绝；各例search结束超时约0.004–0.336秒，未接受逾时解。每例完整有向路线、独立评分、候选时间戳和模型最好解保存在 ' + link(BASE / 'remote/cpu/validations', '逐实例验证目录') + '。', '', '## 独立修复验收与失败', ''])
repairrows = []
for r in DATA['repairs']:
    records=r['records']; rev=records['repair_acceptance/train_acceptance_review.json']; sel=records['selected_recipe.json']
    repairrows.append([r['method'], sel['selected']['recipe'], rev['complete_train_tasks'], rev['last_epoch_nonzero_gradient_batches'], f"{rev['last_epoch_zero_advantage_fraction']:.6f}", '通过' if rev['passed'] else '未通过', '通过' if rev['next_update_resume']['passed'] else '未通过', f"{sel['diagnosis_elapsed_s']:.3f}", f"{records['repair_acceptance/resource_accounting.json']['elapsed_s']:.3f}"])
table(['方法','独立配方','两轮更新','末轮非零梯度/228','零优势比例','六条件门槛','下一步恢复','诊断秒','两轮验收秒'],repairrows)
LINES.extend(['RouteFinder：encoding_unit_rms在六条件均有原生参数组策略梯度；末轮227/228任务非零，37/38的单个条件仍有1个零优势任务。作者指数reward normalization单因素候选pilot仅2/6条件活跃，未筛中；原生tanh_clipping=0保持。通过两轮仅表示本轮train验收通过，未长训、未验证。', '', 'CaDA：author_coordinate_range候选pilot六条件活跃且存在真正不同的完整路线集，但两完整轮后末轮0/228策略梯度，prompt/encoder/decoder六条件均未通过。零优势比例为0，不能归因为优势全消失；保持“适配训练未通过”，没有验证。另一encoding_unit_rms候选pilot为0/6活跃、无方案差异。', '', '修复检查点SHA：', ''])
for r in DATA['repairs']:
    rev=r['records']['repair_acceptance/train_acceptance_review.json']
    checkpoint=BASE/'remote/repair'/r['method']
    if r['method']=='CaDA': checkpoint=checkpoint/'source_recovered_r3'
    checkpoint=checkpoint/'repair_acceptance/epoch2.pt'
    LINES.append(f"- {r['method']}：{link(checkpoint)}，`{rev['checkpoint_sha256']}`，cursor456，两轮；仅train。")
LINES.extend(['', '原适配诊断的初始、首次更新后、原epoch2记录包含尺度/编码、合法返仓与非返仓logit、条件熵、去车辆顺序后的路线集、float64/float32奖励。以下为六条件面板摘要，属于原适配机制诊断，不能替代独立修复末轮验收。', ''])
diagrows=[]
for method in ['CaDA','RouteFinder']:
    for name in ['step0_before_first_update','after_first_update','original_epoch2']:
        raw=json.loads((BASE/'remote/repair'/method/(name+'.json')).read_text(encoding='utf-8'))['records']
        dep=[x['depot_probability'] for r in raw for x in r['after_first_customer']]
        ent=[x for r in raw for x in r['multichoice_with_depot_legal_entropy']]
        sat=[r['decoder']['tanh_saturation_fraction'] for r in raw if r['decoder'].get('tanh_saturation_fraction') is not None]
        diagrows.append([method,name,f"{statistics.mean(dep):.6f}",f"{statistics.mean(ent):.6g}",f"{statistics.mean(sat):.6f}" if sat else '原生无tanh clipping',','.join(str(r['distinct_directed_route_sets']) for r in raw),max(r['reward_cast_max_error_U'] for r in raw),sum(r['float32_lost_nonzero_advantages'] for r in raw)])
table(['方法','诊断时点','首客户后平均返仓概率','多选择且可返仓条件熵','tanh饱和比例','六条件方案差异数','最大cast误差U','float32丢失非零优势数'],diagrows)
LINES.extend(['CaDA原始分支首次更新后饱和明显增加，原epoch2完全饱和；有限修复未建立稳定策略梯度。float32对照没有把非零优势整体抹去的证据。现有证据支持保持训练失败状态，未确定单一根因。', '', 'CaDA源预检缺失退出与算法验收失败分开：原accept_cada_v2a.py缺失时没有数值更新，原日志和exit1保留；找回原字节后在source_recovered_r3独立目录执行，诊断保守扣除30秒。实际完整两轮的0梯度结果为本轮算法验收失败。原字节恢复及报告入口映射见 ' + link(BASE/'cada_source_recovery/complete.json') + '。', '', '## 审计、预算与交付', '', f"本阶段新增完整路线独立重放{DATA['new_route_replays']:,}份，全部通过。历史CPU103997＋GPU68848＝172845份方案；review02只重复分层432份。计数均为方案数，不能称为独立原始实例数。206份回传文件已核对，原run01/run02/GPU及v3保留记录见 " + link(BASE/'historical_delivery_preservation_final.json') + '。', ''])
table(['规范方法/折','交付时累计配置','本阶段新增配置'],[[k, f"{DATA['global_budget'][k]['used']}/12", DATA['global_budget'][k]['new_ids']] for k in ['AttentionModel|0','POMO|0','DeepACO|0','CaR|0','CaDA|0','RouteFinder|0','MASKCO-base|0']])
LINES.extend(['训练及验证实际命令、预约先于启动的记录见 ' + link(BASE/'completion_events.jsonl') + '、' + link(BASE/'launch_plan.json') + '；验证逐例route/score/1–10–60秒记录和失败字段均保留。全局账本收据在remote/cpu/validation_inputs各方法目录。', '', 'Excel v4：' + link(BASE/'workbook/outputs/01a15de6/MASKCO_对比方法_数据集与指标总表_v4.xlsx') + '。保留无关历史页签；本轮四方法替换主表开发验证值，CaDA/RF无本轮验证成绩；CPU轮数、旧日志cursor、独立GPU分支、回退与收敛状态分列。实际预览检查见 ' + link(BASE/'visual_review.json') + '。', '', '## 已知限制', '', 'AM采用同策略greedy baseline，并非作者冻结rollout；CaR保留原rm_n_insert、第二动作stopped及自定义128候选profit教师。DeepACO为真实GNN与完整出库/返仓有向边信息素桥接。RF修复为独立encoding_unit_rms版本，不能冒充原检查点精确续训。', '', '四个50轮原CPU方法仅作为本次单折、四例、同一单核60秒预算的开发参照。训练面板不保证单调改善，50轮未证明收敛；不得据此或历史排名判断Ours优劣。CaDA仍未通过训练，RF尚无本轮开发验证。正式测试继续关闭，未提交或推送。', ''])
(BASE/'RESULTS.md').write_text('\n'.join(LINES),encoding='utf-8')
print('RESULTS.md written')
