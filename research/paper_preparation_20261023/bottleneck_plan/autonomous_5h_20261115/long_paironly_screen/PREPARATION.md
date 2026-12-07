# 最终组合的双路线组消融

PREPARED_NOT_SUBMITTED；人工验收PASS；未连接服务器或评价真实候选。用于最终组合三路线组增量的收口诊断，不调整配方、不开放确认、不读取新几何。旧33单元alns_paironly_screen与22单元alns58_paironly_screen保持NOT_RUN，文件未修改。

22个起点严格复用已完成 long_tail_screen/probe（14200/14201）的原ALNS58状态，与其history[0]路线和分数逐条一致。每条仍共享2秒：native LABELLED仅枚举双路线组→原长路线2-opt*最多1秒→原RR→原SWAP。只有native_tail.arm_run的组枚举关闭triples，并增加2/3组调用、前缀、截断计数；保留LABELLED原生算子与全部经济评价。原生C++、四段管线、长尾、RR、SWAP及worker均与完整组合字节相同。

主诊断 comparisons.archived_full_minus_paironly 为原完整双/三路线＋长尾组合终点减本次双路线＋长尾组合终点，正值表示完整组合更好。先按每几何2种子平均，再对11开发几何等权。long_paironly_components.csv并列两版native/long/RR/SWAP各阶段直接增益、当前2/3组调用/前缀/截断，以及旧完整组合的原有总计数。旧日志没有2/3组调用细分，仍为UNKNOWN_NOT_RECORDED。

这是同起点、同2秒、跨回放消融。去掉三路线组会改变前192组的构成与时间分配，因此测量的是三路线组可用性在整个最终组合中的增量，不是相同候选池逐动作因果比较。不设selected或推进门槛；decision=LONG_PAIRONLY_ABLATION_COMPLETE，promotion_gate=NOT_APPLICABLE_FINAL_DIAGNOSTIC_ONLY。新的同批端到端结果为NOT_RUN。

统一700秒阶段：worker450、shell510、资格80、post100（worker内）、回收100；22单元共44秒名义回放。native后long/RR/SWAP共用600000 bridge严格请求额度；每单元core1005000、closing100、independent1700，post strict1700/independent1700/state17。总路线池22246400；native前缀11000000，人工资格前缀另列20000。

probe资格编译regroup.so并运行人工native实例；起点重审耗时单列在2秒回放外，但请求记入单元。所有新接受状态的独立审计在共享截止内完成，迟到拒绝；严格与独立账本沿原桥接完整归并。0GPU/权重/训练/前向，统一截止2026-11-15T13:03:50Z并保留200秒最终关账，单次提交、失败零自动重试。

```powershell
python -B -X utf8 research/paper_preparation_20261023/bottleneck_plan/autonomous_5h_20261115/long_paironly_screen/dispatch.py
```
