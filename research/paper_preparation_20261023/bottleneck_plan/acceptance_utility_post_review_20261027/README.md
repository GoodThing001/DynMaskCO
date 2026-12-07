# 接受收益目标变体：STOP后机制复盘

状态：**COMPLETE_READ_ONLY_REVIEW**。`STOP_ACCEPTANCE_UTILITY_TARGET_VARIANT_RULE`归档保持；原`STOP_FIXED_FOUR_FEATURE_RIDGE_RULE`及其他STOP不解除。

总体上，相对L，A的接受机会提高**1.348009U**，但未接受部分带符号贡献下降**3.929888U**，因此完整ΔU下降2.581879U、同源遗憾增加2.581879U。两项指标评价不同的候选后果，并不矛盾。

rc201是总体原完整ΔU变差的最大负贡献：A−L为−22.788208U，四实例等权贡献为−5.697052U；其余三例合计贡献+3.115174U。该实例的接受机会本身也下降0.675333U，不能用全局平均改善覆盖。

|材料|内容|
|---|---|
|[机制复盘.md](机制复盘.md)|逐实例、费用、逐组见证和证据/假设区分|
|[case_arm.csv](case_arm.csv)|A/L/S_A绝对指标、正接受机会组数、未接受部分|
|[group_differences.csv](group_differences.csv)|146源组×A−L/A−S_A，保留原行号和选中证据ID|
|[case_differences.csv](case_differences.csv)|逐实例完整分解和组数|
|[macro_differences.csv](macro_differences.csv)|四实例等权分解|
|[rc201_accept_opportunity_changes.csv](rc201_accept_opportunity_changes.csv)|rc201全部5个接受机会差值非零的A/L源组|
|[rc201_witnesses.csv](rc201_witnesses.csv)|rc201按A−L原ΔU差最小3组及最大3组，保留两种对照|
|[evidence_index.csv](evidence_index.csv)|判断与原件/派生表行号|
|[后续方向_DRAFT.md](后续方向_DRAFT.md)|唯一待审批方向：跨实例同特征经济排序一致性的只读诊断|
|[archive_status.json](archive_status.json)|STOP归档引用和本轮零实验调用|

只读取原A/L/S_A逐组CSV，未读取候选池、权重或新标签。源组146个、独立实例仍为四个；先源组等权、再实例等权。表中的数值是已访问候选的回顾性期望，不能当作实际在线损失或收益。

本轮拟合、标签采集、神经前向、路线评价、独立复算、求解、repair、搜索和远端连接均为0。METHOD_FINAL、12终点、16/5/4/4及全部旧STOP保持；正式测试关闭、监控PAUSED。不提交或推送，交付后停止。
