# ALNS58 双路线组机制消融

PREPARED_NOT_SUBMITTED；人工验收PASS；未连接服务器或评价真实新候选。旧 alns_paironly_screen 的33单元方案保持NOT_RUN，不覆盖其文件。

只读 alns58_screen/probe 已完成的22个LATE58单元（14200/14201），复制各自原ALNS≤58秒起点；起点路线与分数逐条核对其history[0]。以同样2秒共享截止执行native LABELLED→原RR→原经济SWAP*。唯一搜索行为变化是组枚举只允许k=2，仍使用LABELLED原生算子，不改标号剪枝、经济评价、组内划分、每组前缀和时间上限、审计或后续候选。新增k=2/k=3组调用、前缀、截断计数。

主诊断 comparisons.archived_full_minus_paironly 为已归档LATE58完整双/三路线管线终点减本次仅双路线管线终点，正数表示完整配方更高。按每几何2种子平均，再对11几何等权。另报告本次相对ALNS58起点和原ALNS60机会成本校正结果，以及两版各阶段native/RR/SWAP实际增益。

同起点、同2秒但跨回放；去掉三路线组也会改变时间分配与前192组的构成，诊断的是允许三路线组的整个管线增量。旧完整LATE58日志未按k拆分组调用，旧该字段标UNKNOWN_NOT_RECORDED；原总前缀和截断数保留。只解释最终58版本机制，不加推进门槛、不调整配方。decision=ALNS58_PAIRONLY_ABLATION_COMPLETE，promotion_gate=NOT_APPLICABLE_DIAGNOSTIC_ONLY，无selected字段。

阶段700秒，worker450、shell510、资格80、post100（worker内）、回收100。22单元共44秒名义回放。严格请求与独立审计配方沿完整native筛查：每单元core805000/closing100/independent1500，post strict1500/independent1500/state15；总路线池17833200，native前缀11000000，资格人工前缀另列20000。probe资格明确编译regroup.so并运行人工native资格；初始源独立审计在2秒钟外单列且计入请求，所有新接受审计共享2秒截止，迟到排除。0GPU/权重/训练/前向，单次提交，失败零自动重试。统一截止2026-11-15T13:03:50Z并保留200秒全局收口。

```powershell
python -B -X utf8 research/paper_preparation_20261023/bottleneck_plan/autonomous_5h_20261115/alns58_paironly_screen/dispatch.py
```
