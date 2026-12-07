# 固定B修复下的移除候选排序：最小离线验证准备

状态：**PREPARED_NOT_AUTHORIZED**。完成数据规格、单一低容量模型方案、四个按实例留出分割及无数据接口；本轮拟合、真实特征提取、排序评估和新增实验均为0。

唯一研究问题：冻结f0_r0/seed2000/final1440与原B热图生成、remove10/top8/regret2/singleton及严格改善规则，能否仅用执行前的源路线与removed，预测**已访问候选集合内部**的完整重建净效益排序？

“固定热图”在本方案中指固定原B的热图生成器。原B为每个(s,removed)生成H_B(s,removed)，不意味着同源的不同removed共享同一数值矩阵。现有归档不支持“固定同一数值H、只改removed”的命题；若审批要求的是后一命题，应判该申请NOT_READY，本包不提供补标签方案。

## 可审阅材料

|文件|内容|
|---|---|
|[data_spec.md](data_spec.md)|可用记录、输入/标签隔离、去重、同源与防泄漏映射|
|[validation_protocol.md](validation_protocol.md)|四参数排序器、固定损失、对照、指标与一次性门槛|
|[selection_bias.md](selection_bias.md)|停止式采样、重复、候选数不等及允许推断|
|[differences_and_gaps.md](differences_and_gaps.md)|与ER、旧插入校准等处理的区别及实际缺口|
|[resource_request_DRAFT.md](resource_request_DRAFT.md)|8次拟合/4个留出、数量与时间上限，尚未授权|
|[pending_execution_DRAFT.txt](pending_execution_DRAFT.txt)|审批后的执行范围与预定命令；当前没有数值工作器|
|[plan_DRAFT.json](plan_DRAFT.json)|未启用机器可读规格，enabled/registered均false|
|[case_splits_DRAFT.csv](case_splits_DRAFT.csv)|四个实例留出，不是项目原四折划分|
|[removal_features.py](removal_features.py)|仅接收source_routes/removed的四维拓扑接口与整组排重接口|
|[interface_tests.json](interface_tests.json)|6项纯token接口检查PASS；没有真实数据或模型调用|

## 已有支持与尚未确认的准入

继承[同源补证](../post_route_pool_research_20261026/archive_identifiability_review_DRAFT/README.md)：993个严格源组、606组有多removed和不同完整结果，7组跨臂仍同源。它们包含U/SR/ER，本方案只以U臂为主数据。不得把606直接写成未来U-only有效组数；至少4个不同removed、跨实例重复清除后的规模、标签恒等式及评估覆盖，本轮均未计算。

审批后先做一次纯归档准入。每个留出实例须至少20个有效源组，每组至少4个不同removed；每个留出对应的三个训练实例在排重后也各须至少20组。任何一项不足，输出NOT_READY并结束，不拟合、不降低门槛、不补标签。这个最低支持量是工程筛查条件，不是统计功效保证。

## 保持边界

这是历史可见的四个fold0/train实例上的离线诊断申请；预训练B已经见过这些实例。留出仅隔离新的线性排序器，不构成MASKCO未见实例或未见几何测试。没有挑选网络终点，也没有全数据重拟合或部署排序器。

METHOD_FINAL、12终点、16/5/4/4、既有STOP及冻结对比方法保持。新增validation额度、预算登记/预留/启用均0；正式测试关闭、监控PAUSED，无远端操作、安装、提交或推送。准备交付后停止。
