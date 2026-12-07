"""Close the completed experiment and its local presentation delivery."""
import csv,datetime as dt,json,statistics,time
from pathlib import Path
HERE=Path(__file__).resolve().parent
ROOT=HERE.parents[3]
BRIEF=HERE.parent/'paper_briefing_20261111'
def read(path):return json.loads(path.read_text(encoding='utf-8'))
def save(path,value):path.write_text(json.dumps(value,ensure_ascii=False,indent=2)+'\n',encoding='utf-8')
s=read(HERE/'summary.json');a=read(HERE/'activity_start.json');prior=read(HERE/'activity_close.json');rec=read(HERE/'RECOVERY.json');recovery=read(HERE/'recovery_stage_start.json');plan=read(HERE/'plan.json')
assert s['status']=='COMPLETE' and s['valid_cells']==250 and rec['worker_exited'] and rec['worker_exit']==0 and rec['status']=='PASS'
assert not (HERE/'delivery_close.json').exists()
final=BRIEF/'output/TAIL_LABELLED_研究汇报_10页.pptx'
validation=read(BRIEF/'.build/final.validation.json')
assert final.is_file() and final.stat().st_size==validation['byteCount'] and validation['firstPartyImport']['passed'] and validation['nativeChartValidation']['passed']
with (HERE/'matrix_status.csv').open(encoding='utf-8-sig',newline='') as f:cells=list(csv.DictReader(f))
timings=[]
for arm in ('OFS_C','TAIL_PAIR','TAIL_TRIPLE','TAIL_LABELLED','ALNS'):
    group=[x for x in cells if x['arm']==arm]
    timings.append(dict(arm=arm,cells=len(group),mean_search_finished_s=statistics.fmean(float(x['online_finished_s']) for x in group),max_search_finished_s=max(float(x['online_finished_s']) for x in group),mean_outer_s=statistics.fmean(float(x['outer_s']) for x in group),max_outer_s=max(float(x['outer_s']) for x in group),mean_rebuilds=statistics.fmean(float(x['rebuilds']) for x in group)))
save(HERE/'timing_by_arm.json',timings)
cost_lines=['','## 调用及时间账','', '|池|实际请求／尝试|锁定上限|','|---|---:|---:|']
for key in ('prep_strict','core_strict','post_closing_strict','independent','forward_attempts'):
    cost_lines.append(f"|{key}|{s['counts'][key]:,}|{plan['limits'][key]:,}|")
cost_lines+=['', '前四个请求池合计179,517,343次；前向136,954次独立报告，不与路线请求相加。原生前缀35,919,991次，单独受75,000,000保护。缓存命中、实际严格计算及独立复算是不同统计口径，不能再作为额外请求累加。','',
'加载/JIT实耗38.130545秒；250个单元外层累计14,565.570993秒；后处理阶段199.842395秒；打包下载核对46.939297秒。15,000秒是250×60的名义在线上限，提前穷尽尾段会自然返回。表中的实际时间完整保留，未补睡或裁去越界。','',
'|臂|项数|平均搜索结束 s|最大搜索结束 s|平均外层 s|最大外层 s|平均重建次数|','|---|---:|---:|---:|---:|---:|---:|']
for x in timings:cost_lines.append(f"|{x['arm']}|{x['cells']}|{x['mean_search_finished_s']:.6f}|{x['max_search_finished_s']:.6f}|{x['mean_outer_s']:.6f}|{x['max_outer_s']:.6f}|{x['mean_rebuilds']:.2f}|")
with (HERE/'INTERPRETATION.md').open('a',encoding='utf-8') as f:f.write('\n'.join(cost_lines)+'\n')
(BRIEF/'README.md').write_text('''# 冷链车辆路径优化实验汇报

[10页PowerPoint](output/TAIL_LABELLED_研究汇报_10页.pptx)

内容涵盖静态冷链业务模型与目标函数、MASKCO交叉熵训练损失、基线、数据和统计单位、TAIL_LABELLED联合重组及支配机制、R/RC开发结果、XTW-n101单例边界、最新10个新派生几何的250项结果及后续研究。

表格、图表及流程为可编辑对象，图表包含配套工作簿。各批分数独立呈现，讲者备注标明原始资料与源码。原R/RC开发候选、XTW-n101单例停止和本批迁移停止保留各自判定。

[新批完整结果与机制解释](../tail_labelled_xtw_multigeometry_20261111/INTERPRETATION.md) · [最终累计账](../tail_labelled_xtw_multigeometry_20261111/delivery_close.json)

主要来源为fixed_count_regroup_20261110/PAPER_EVIDENCE.md及round13_native_online、round14_mechanism，xtw_n101_tail_labelled_case_20261111/attempt02，以及冻结publication_model_v1.json和profit_neural.py。新批原件与逐记录对账存放于tail_labelled_xtw_multigeometry_20261111。
''',encoding='utf-8')
save(BRIEF/'LOCAL_REVIEW.json',dict(status='PASS',slides=10,editable_tables=8,editable_charts=3,embedded_workbooks=3,all_slides_visually_reviewed=True,final_changed_slides=[4,9,10],independent_visual_review='PASS',native_powerpoint_application_opened=False,package_integrity='PASS',first_party_import='PASS',final_file=str(final)))
save(BRIEF/'delivery.json',dict(status='COMPLETE',final_file=str(final),slides=10,new_experiment_status=s['status'],new_experiment_decision=s['decision'],experiment_report=str(HERE/'INTERPRETATION.md')))
state=ROOT/'C-VRP_Cold-chainVehicleRoutingProblem/项目当前状态.md'
previous=state.read_bytes();marker='TAIL_LABELLED十个XTW新派生几何'
assert marker.encode('utf-8') not in previous
prefix=f'> **{marker}：COMPLETE / STOP_FIXED_RECIPE_TRANSFER。** 250/250项、独立审计、511条记录费用重建及回收通过。几何内先平均五种子后等权，LABELLED−C60 +478.541 U（8/10几何改善），−PAIR +56.266 U，−TRIPLE +3.254 U；−ALNS −111.035 U且仅4/10改善，ALNS双门槛未过。原配方和各历史判定保留，正式测试关闭、监控PAUSED。[分几何与机制报告](../research/paper_preparation_20261023/bottleneck_plan/tail_labelled_xtw_multigeometry_20261111/INTERPRETATION.md) · [10页PPT](../research/paper_preparation_20261023/bottleneck_plan/paper_briefing_20261111/output/TAIL_LABELLED_研究汇报_10页.pptx)\r\n\r\n'
state.write_bytes(prefix.encode('utf-8')+previous)
(HERE/'README.md').write_text('''# TAIL_LABELLED 多新几何派生迁移

**COMPLETE / STOP_FIXED_RECIPE_TRANSFER**

10个公开XTW源的固定100客户投影 × 5搜索种子 × C60/PAIR/TRIPLE/LABELLED/ALNS，共250项，单次加载与执行完成。独立审计、逐记录费用重建和回收通过；相对ALNS的两个门槛未过，停止本固定迁移配方。

[完整结果与机制解释](INTERPRETATION.md) · [程序总报告](RESULTS.md) · [最终累计账](delivery_close.json) · [逐几何配对](paired_by_geometry.csv) · [250项状态](matrix_status.csv) · [原件](recovered/outputs)

[锁定协议](PROTOCOL.md)、[锁定门槛](protocol_lock.json)、[数据获取记录](source_acquisition.json)及[几何来源检查](geometry_vs_frozen.json)保留。派生映射先于数值启动锁定，不与旧R/RC或XTW-n101分数合并。新增训练0，TAIL_LABELLED与冻结参数不变，正式测试关闭，无周期监控、提交或推送。
''',encoding='utf-8')
now=time.perf_counter();metered=now-a['started_monotonic_s'];debit=metered+a['preclock_upper_bound_s'];recovery_used=now-recovery['started_monotonic_s']
assert debit<a['budget_s'] and recovery_used<1800
closed=dict(status=s['status'],decision=s['decision'],closed_utc=dt.datetime.now(dt.timezone.utc).isoformat(),metered_activity_s=metered,preclock_actual_s='UNKNOWN',preclock_upper_bound_s=600,cumulative_actual_s='UNKNOWN',cumulative_debit_s=debit,total_guard_s=a['budget_s'],remaining_s=a['budget_s']-debit,after_program_close_delivery_s=metered-prior['metered_activity_s'],recovery_download_report_s=recovery_used,recovery_report_guard_s=1800,old_experiment_credit_used_s=0,worker_exited=True,worker_exit=0,valid_cells=250,audit_status='PASS',accounting_status='PASS',recovery_status='PASS',presentation=str(final),calls={k:s['counts'][k] for k in ('prep_strict','core_strict','post_closing_strict','independent','forward_attempts','total')},overlap_rule='one continuous local wall; overlapping remote and presentation work is not added twice')
with (HERE/'delivery_close.json').open('x',encoding='utf-8') as f:json.dump(closed,f,ensure_ascii=False,indent=2);f.write('\n')
with (HERE/'RESULTS.md').open('a',encoding='utf-8') as f:f.write(f'\n## 交付关账\n\n上述累计为程序报告生成时点。包含后续机制分析、PPT及最终交付的累计扣账为 **{debit:.6f}秒**，25,200秒保护剩余 **{a["budget_s"]-debit:.6f}秒**；打包下载报告共用阶段实际{recovery_used:.6f}/1800秒。初读600秒仍为保守上界，完整实耗UNKNOWN。\n\n[分几何与机制解释](INTERPRETATION.md) · [最终账本](delivery_close.json) · [10页PPT](../paper_briefing_20261111/output/TAIL_LABELLED_研究汇报_10页.pptx)\n')
print(json.dumps(closed,ensure_ascii=False))
