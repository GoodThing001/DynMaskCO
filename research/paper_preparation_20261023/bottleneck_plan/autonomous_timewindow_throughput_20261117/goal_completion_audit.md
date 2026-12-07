# 总目标完成核验

目标保持原定义：在既有开发范围内自主研究与迭代，取得相对同批同预算ALNS可重复、跨几何及种子稳定的正收益，形成论文可用机制证据和完整报告。正式测试、训练及METHOD_FINAL不属于本次已开放范围。

结论：目标在其明确授权的开发研究范围内已达到。P相对ALNS和原经济搜索的增量在两个预登记面板及五个新种子面板均差中均为正，D/B/C原门槛全部通过；相关机制证据、完整统计、费用与可复用实现均已交付。

| 目标要求 | 核验的当前证据 | 结论 |
|---|---|---|
| 根据历史结果研究、实现并迭代 | 第一候选执行方案.md、design_review.md、STOP_THROUGHPUT原件；第二候选执行方案.md、TIMEWINDOW_REVIEW.md、src | 两个明确候选按证据推进；保留全部原始停止记录 |
| 代码检查在真实运行前完成 | preflight.json时间10:10:49 UTC早于launcher 10:10:58；D/B/C qualification；filter_acceptance_local.json；已读实际check_online_fullpath.py、check_diagnostic_fullpath.py及stage_report.py的覆盖逻辑 | 覆盖筛除等价、边界、迟到排除、模块恢复、实际工作器/审计/收据、完整性及分支；未把fixture计作真实结果 |
| 同批、同预算公平比较 | B/C计划、147个完整终态、paired_blocks.csv、独立后审计；stage_report实际检查60秒内incumbent、两次固定窗口及反馈状态 | ALNS/REFERENCE/PREFILTER各49次60秒，同源任务身份，原经济规则冻结 |
| 跨几何与新种子稳定正收益 | B/C summary及重新从完整配对表计算的analysis_existing/B.json、C.json | P−ALNS +94.196976/+37.227999 U，10/11与7/9几何改善；P−R +38.383036/+13.242613 U；五个种子面板均差为正；原门槛全部通过 |
| 机制证据与论文用交付 | D两轮相同32,665切点表；方法说明.md；B/C终态成本恒等式；RESULTS.md；paired_BC PNG/PDF/SVG已目视核查 | 4,314可行切点及最优候选不变，新增排除19,579；固定量CPU降低42.3868%；完整时间收益得到复核；文献与原创性边界明确 |
| 限额、失败保留、同作业回收 | authorization、budget、执行事件、campaign_close、D/B/C RECOVERY和final_accounting | 两候选四提交零重试；399,282,514次分类请求对账且不超上限；11,731.267637秒控制器关账；旧候选250,178次未退款；独立回收均退出0 |
| 关闭训练、正式测试及推送等 | 计划scope、实际矩阵/任务身份、load_sessions=0、forward_attempts=0、原件一致回收 | 只使用既有开发几何；无训练、权重加载、前向或Git提交推送；METHOD_FINAL=False |
| 完整报告与停止 | RESULTS.md、B阶段结果.md、C阶段结果.md、方法说明.md、图和归档；控制器最终exit0，自动跟进已删除 | 本批成功停止，无在途工作、无追加候选；报告就绪时间另记report_delivery.json |

当前证据不证明未见几何泛化、不保证每个单块占优，也不等同于论文已发表或独立方法已正式锁定。上述范围与原目标中的“仅使用既有开发数据、正式测试关闭”一致；本次完成结论针对原先开放的研究与证据交付要求。
