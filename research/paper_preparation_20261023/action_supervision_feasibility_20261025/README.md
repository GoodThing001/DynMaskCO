# 动作收益监督可表达性审查

2026-10-25。状态：**EVIDENCE_REVIEW_COMPLETE / REPRESENTATION_CHANGE_REQUIRES_APPROVAL**。

**当前基础网络与B评分不能完整表达真实插入ΔU的有向排序。** 这是实际对称内积读出与插入公式共同造成的限制，不是从无向标签推测输出对称。归档中找到18对双方均可行、真实收益不同的强制同分位置，覆盖9个上下文、3个实例。

仅改变损失仍可能改善可区分动作的筛选，但既有材料没有证明这种收益，也不能消除上述结构限制。因此本次不形成可启动的训练方案；唯一待审批方向是先审议有向读出的最小表示修订及其与旧D处理的边界。

交付：

- [可表达性结论与代码证据](可表达性结论与代码证据.md)：推导、真实反例、可见输入和评分能力边界。
- [旧方案差异与完整证据](旧方案差异与完整证据.md)：E、T2、完整校准v2，以及四标签、偏好和D/F的区别。
- [唯一待审批方案](唯一待审批方案.md)：表示修订申请；训练与数值执行不准入。
- [全部18对反例](structural_collision_examples.csv)、[归档查表汇总](archived_evidence_summary.json)。金额直接取已有独立审计记录，没有重新评价路线。
- [查表脚本](summarize_archives.py)：仅用标准库读取归档CSV/JSON；不导入网络或业务评价器。

本轮执行的查表命令：

```powershell
python -B research/paper_preparation_20261023/action_supervision_feasibility_20261025/summarize_archives.py
```

新增权重读取、前向、拟合、训练、路线评价、搜索、标签和validation配置均为0。未运行测试、远端预检、部署或实验登记。METHOD_FINAL、12份1440步终点和历史原件保持；五维校准v2为STOP_ACTION_CALIBRATION_T3_RULE，其他STOP保持。基础累计16/5/4/4不变，它不是可自动使用的余量。正式测试、CPU资格、108项比较、监控、提交和推送保持关闭。

MASKCO改进研究继续。本材料不构成整体收口决议。
