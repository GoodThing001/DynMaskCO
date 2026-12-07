# MASKCO引导的经济Split：联合路线边界优化

2026-10-31。**PREPARED_NOT_AUTHORIZED。** 独立实现、抽象接口测试、380项开发及1410项条件性复核矩阵、完整分池预算申请已准备。全部配置未启用，无真实数值调用、权重加载、实验服务器连接或作业登记。

唯一处理是：冻结B在60秒内接受并保存一个独立审计通过的改善解后，对该完整解做一次经济Split；每次搜索只响应前8个这种B事件。Split不递归触发。S_H为唯一候选，S_C/S_D仅作机制对照；不训练、不换检查点、不改B移除、top8/regret2/singleton及严格接受规则。

Split在保持各原路线内部有向顺序的排列上，联合决定全部仓库边界；合法连续段由原严格路线评价器给出真实净效益，DAG求该排列下的最优切分。原切分保留在可行域，因此完整求解不劣于输入，但不保证全局VRP最优或同时间胜过独立B。

S_H复用刚完成B修复的热图，热图来自**修复前源解与removed集合**，不是对新incumbent重新推理。实际接口确认可直接取得该矩阵，Split不增加主干前向，也不消耗B随机流。30项最终抽象测试通过，包括从冻结源码提取实际B循环、以接口替身核对Split关闭时的调用/RNG/接受顺序。

## 交付入口

|内容|入口|
|---|---|
|数学定义、剪枝证明、复杂度及旧方案差异|[MATHEMATICS_AND_DIFFERENCES.md](D:/PyCharm_/MASKCO-Main/research/paper_preparation_20261023/bottleneck_plan/economic_split_prepared_20261031/MATHEMATICS_AND_DIFFERENCES.md)|
|独立实现与实际接口|[IMPLEMENTATION_AND_TESTS.md](D:/PyCharm_/MASKCO-Main/research/paper_preparation_20261023/bottleneck_plan/economic_split_prepared_20261031/IMPLEMENTATION_AND_TESTS.md)、[implementation](D:/PyCharm_/MASKCO-Main/research/paper_preparation_20261023/bottleneck_plan/economic_split_prepared_20261031/implementation)|
|最终无真实数据测试记录|[unit_tests_30.log](D:/PyCharm_/MASKCO-Main/research/paper_preparation_20261023/bottleneck_plan/economic_split_prepared_20261031/unit_tests_30.log)、[validation_summary.json](D:/PyCharm_/MASKCO-Main/research/paper_preparation_20261023/bottleneck_plan/economic_split_prepared_20261031/validation_summary.json)|
|A开发380行|[development_matrix_DISABLED.csv](D:/PyCharm_/MASKCO-Main/research/paper_preparation_20261023/bottleneck_plan/economic_split_prepared_20261031/development_matrix_DISABLED.csv)|
|B历史复核1410行|[historical_review_matrix_DISABLED.csv](D:/PyCharm_/MASKCO-Main/research/paper_preparation_20261023/bottleneck_plan/economic_split_prepared_20261031/historical_review_matrix_DISABLED.csv)|
|角色、检查点与拟议门槛|[PROTOCOL_SCOPE_AMENDMENT_DRAFT.md](D:/PyCharm_/MASKCO-Main/research/paper_preparation_20261023/bottleneck_plan/economic_split_prepared_20261031/PROTOCOL_SCOPE_AMENDMENT_DRAFT.md)、[matrix_summary.json](D:/PyCharm_/MASKCO-Main/research/paper_preparation_20261023/bottleneck_plan/economic_split_prepared_20261031/matrix_summary.json)|
|预算、历史峰值及未知项|[BUDGET_APPLICATION_DRAFT.md](D:/PyCharm_/MASKCO-Main/research/paper_preparation_20261023/bottleneck_plan/economic_split_prepared_20261031/BUDGET_APPLICATION_DRAFT.md)、[observed_unit_costs.json](D:/PyCharm_/MASKCO-Main/research/paper_preparation_20261023/bottleneck_plan/economic_split_prepared_20261031/observed_unit_costs.json)、[budget_application_DISABLED.json](D:/PyCharm_/MASKCO-Main/research/paper_preparation_20261023/bottleneck_plan/economic_split_prepared_20261031/budget_application_DISABLED.json)|
|一次审批连续执行草案|[CONTINUOUS_EXECUTION_DRAFT.md](D:/PyCharm_/MASKCO-Main/research/paper_preparation_20261023/bottleneck_plan/economic_split_prepared_20261031/CONTINUOUS_EXECUTION_DRAFT.md)、[prepared_recipe_DISABLED.json](D:/PyCharm_/MASKCO-Main/research/paper_preparation_20261023/bottleneck_plan/economic_split_prepared_20261031/prepared_recipe_DISABLED.json)|
|本轮准备实耗与零数值边界|[preparation_costs.json](D:/PyCharm_/MASKCO-Main/research/paper_preparation_20261023/bottleneck_plan/economic_split_prepared_20261031/preparation_costs.json)|

## 矩阵和预算结论

A为fold0的38个合法train实例，R/RC两个几何组，固定f0_r0/seed2000/1440；搜索7200/7201，五臂各76项。B按repeat03的validation映射覆盖47例，搜索7300/7301/7302；S_H/S_D/B各423项，ALNS141项。全部1790行已逐行核对原几何、角色及12终点元数据，无虚构实例或角色替换。

申请累计核心严格21,263,000,000次、准备严格1,000,000次、收尾/后处理严格36,000,000次、独立复算50,100,000次；全流程严格与独立合计21,350,100,000次，主干前向23,600,000次。各池不借用，预算包含最小接入、加载预热、失败、在线及后处理，不重置A到B的账。纯计分107400秒，整体活动保护拟48小时；本轮准备活动也计入48小时申请，当前准备另受2小时上限。

**矩阵与申请上限的算术闭合，完成能力未作实测保证。** 请求保护按已有最高观察量的2倍、明确取整及Split调用上界制定；原观察仅覆盖历史四例R/RC，不能当全38/47的需求预测。新加载/缓存、实际输出和C1/C2调用需求未知，未来准入若不能保守承受这些保护，必须NOT_COMPLETE停止；本轮不以性能试跑补证。

## 需要一次批准的范围

需要批准本新处理、前8次触发和唯一S_H候选、A完整train矩阵及门槛、**仅A通过后自动执行B的明确历史validation范围修订**、B完整门槛，以及分池/时间/资源/接入/回收合同。B不是原outer-test，也不适用旧repeat03的一次性运行授权；本轮没有修改生效协议或创建ACTIVE访问策略。

## 已知限制与冻结

抽象测试不等于真实冷链接入验证。独立实现提供可调用内核、冻结B适配器及记录/判定接口；真实资源、scope、分池保护/子进程、加载和运输回收的实际绑定，只能在未来明确批准后完成非数值预检与最小接入。没有部署或可直接启动的作业入口。

本方案是历史可见几何上的新条件性处理，不解决独立空间泛化。[DATA_ADMISSION_NOT_MET](D:/PyCharm_/MASKCO-Main/research/paper_preparation_20261023/bottleneck_plan/data_teacher_protocol_prepared_20261031/README.md)保持原身份。旧路线池、MILP、前瞻、SWAP*、序列及档案结果保持各自数值/交付身份，不解除任何旧STOP。METHOD_FINAL、12终点、16/5/4/4、六对比方法、正式101—110/outer-test、CPU资格、108项关闭及监控PAUSED保持。无提交推送，不开展论文收口。
