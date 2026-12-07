# SWAP迭代深度与剩余时间诊断

状态 PREPARED_NOT_SUBMITTED，真实计算0、服务器连接0。阶段900秒，继承五小时绝对截止2026-11-15 13:03:50 UTC。

已回收dev的33个XTW候选单元中，4个达到SWAP两接受且仍余≥0.5秒，涉及n101与n125，已兑现收益合计635.537 U，对33单元均值贡献19.259 U。n125/13200与13201无截断，分别增益39.064/472.771 U，剩余4.554/4.582秒。n101两单元的第二sweep触及TIME，兼具2秒时限影响。max2是原人工效率与独立300预算限制，未表示邻域收敛。剩余潜在收益UNKNOWN。

66回放使用旧B的33个post-LABELLED已审计状态，每状态CONTROL/ITER两臂、4秒共享绝对截止，块内轮换、独立缓存。两臂均先运行原扩展RR。CONTROL接SWAP最多2接受、最多2秒；ITER接SWAP最多8接受，使用整个4秒剩余时间。

候选域、源/接收榜、访问顺序、经济评价与优先级相同，SWAP所有sweep共享180,000软请求限额。ITER仅在完整扫描找到严格改善、独立审计按时完成且本轮未TIME/请求截断时再扫描。全扫零改善立即停，截断前已完成最佳候选仍可按时审计接受，随后停止。每次接受保留elapsed_s，返回termination_reason区分ACCEPTANCE_LIMIT、TIME、SOFT_REQUEST_LIMIT、NO_ECONOMIC_IMPROVEMENT和LATE_AUDIT。

两项放宽通过记录实际接受数/时间、进入SWAP时刻、原2秒截止与最终停止原因区分可达限制。端点配对的总体收益同时包含放宽接受次数与时间的作用，未设第三臂，无法单独估计二者的因果增量。

每单元core405,000、independent1,200、后审计12状态。RR和SWAP请求软限分别180,000，所有接受重新独立审计。全阶段准备20,000、核心26,730,000、关闭及后审计85,800、独立160,400，合计26,996,200。worker650、shell710、资格90、回收100，阶段900秒。0模型/前向/训练。

门槛ITER−CONTROL几何等权均差≥15 U、至少6/11改善、最差≥−25 U。完整交付后report输出decision=ITER_SCREEN_COMPLETE，selected=ITER或BASE。

人工验收PASS，覆盖2与8次接受、TIME后接受完整候选并停止、全扫零增益停止、跨sweep180k共享额度、两个截止设置、66起点与预算。输出probe/iter_components.csv和probe/summary.json。

```powershell
python -B -X utf8 research/paper_preparation_20261023/bottleneck_plan/autonomous_5h_20261115/iter_swap_screen/dispatch.py
```
