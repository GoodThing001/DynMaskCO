# MASKCO冷链改进主模型：研究重规划

> **最新T2续接结果：PASS_T2_ONLY。** t2_02完成16次前向、12次拟合，动作遗憾H 4.859986U、C 0.145483U，下降97.0065%；原门槛全部通过。T1未重跑，t2_01失败原件保留。[逐实例结果与参数](../../../C-VRP_Cold-chainVehicleRoutingProblem/results/static_delivery/action_utility_calibration_20261024/t2_02/RESULTS.md)。只完成旧状态准入，64项与4小时全流程仍未授权，未生成全数据最终排序器。

> **T1＋T2本次尝试已停止：** 用户仅批准实现及旧状态准入。T1的21项无数据测试通过；SSH执行通道在上传前超时，T2未启动，权重加载、前向和拟合均0，数值准入NOT_COMPLETE。未重试，未启动64项。见[执行结果](../../../C-VRP_Cold-chainVehicleRoutingProblem/results/static_delivery/action_utility_calibration_20261024/t2_01/RESULTS.md)。下方DRAFT描述原方案；64项及4小时全流程仍未授权。

2026-10-24｜**DRAFT_NOT_AUTHORIZED**｜仅证据分析与方案文档

研究目标仍是建立具有独立证据支持的MASKCO冷链改进方法。基础适配及重复评估已经完成，改进主模型尚未成立。经济短名单E本版停止，不等于整个改进项目结束。

|交付|用途|
|---|---|
|[证据差异表](证据差异表.md)|已有处理的实际改动、证据、停止原因和未回答问题|
|[唯一推荐方案](唯一推荐方案.md)|冻结MASKCO的轻量动作收益校准；接口、监督、可证伪假设、对照及停止规则|
|[任务与预算草案](任务与预算草案.md)|拟议任务、逐阶段数量、资源上限、后续比较与预算申请；未启用|

推荐路线只将**已审计的单客户插入ΔU**用于一个五维线性排序器的监督，检验能否以较低在线开销保留经济信号。它不是恢复E：在线不计算E分数、不传播各插入候选的后缀，也不修改精确评价器或复用增量路线分值。效果尚未验证；本目录没有实现或执行该候选。

固定基础对照仍为[原METHOD_FINAL](../main_model_locked_handoff_20261024/METHOD_FINAL.json)和[全部12份终点](../main_model_locked_handoff_20261024/CHECKPOINTS.json)。[固定适配研究收口草案](../fixed_adaptation_research_closure_20261024/固定适配版研究收口与评估协议处理草案_v1.md)保持 **DRAFT_PENDING_APPROVAL**，本阶段没有收口决议；旧瓶颈文档中“转入收口”的建议不是当前研究目标。

当前预算16/5/4/4不变，新登记及消耗均0；监控PAUSED。阶段B为STOP_PHASE_B_RULE，四标签、刷新、WM、m1等既有STOP及偏好训练NOT_TRAINED保持，GVNS不追加性能迭代。CPU资格、108项比较、正式101—110及outer-test关闭。本轮没有训练、权重加载、前向、搜索、路线复算、性能测试、远端访问或预检，没有生成ACTIVE策略，没有提交或推送。

