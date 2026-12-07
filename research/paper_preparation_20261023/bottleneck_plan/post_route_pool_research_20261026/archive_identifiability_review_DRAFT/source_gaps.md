# 原归档仍缺少什么

结论为ARCHIVAL_MECHANISM_SIGNAL，范围是已访问移除集合的条件结果差异。以下缺口仍阻止宣布因果机制或新策略优势。

|问题|原件已有内容|缺少内容及影响|定位|
|---|---|---|---|
|同源不同removed|606个严格源组有不同完整结果；四例共同初始源有显式独立offer|未访问removed没有结果；不能估计全部子集价值、密度或可学习性|same_source_evidence.csv source_group/removed；cross_arm_initial_witnesses.json|
|同源同removed不同修复|再访记录可接到完整候选；未见不同完整路线集合|b02没有实际十步修复选择日志，也没有只替换某步动作后的完整分支|[candidates](D:/PyCharm_/MASKCO-Main/C-VRP_Cold-chainVehicleRoutingProblem/results/static_delivery/economic_destroy_region_20261025/b02/outputs/candidates)；[economic_destroy_worker.py](D:/PyCharm_/MASKCO-Main/C-VRP_Cold-chainVehicleRoutingProblem/results/static_delivery/economic_destroy_region_20261025/b02/source_snapshot/economic_destroy_worker.py:73)|
|首次动作→终点|旧16上下文×B/R的实际32条轨迹明确对接|替代首次动作的后续九步与完整费用缺失；Q/T/S P2未启动|[records.jsonl](D:/PyCharm_/MASKCO-Main/research/paper_preparation_20261023/bottleneck_plan/repair_reuse_replay_20261025/r03/outputs/records.jsonl)，id=<context>_equivalence_B/R；[RESULTS.md](D:/PyCharm_/MASKCO-Main/C-VRP_Cold-chainVehicleRoutingProblem/results/static_delivery/economic_action_readout_20261025/run03/RESULTS.md)|
|旧16源金额|plan保存before_routes和removed；r03保存实际新完整结果及独立审计|本CSV不从源逐路线记录拼算源U；空白仅指本次未作该加总，不宣称所有源金额归档不存在|[plan.json](D:/PyCharm_/MASKCO-Main/research/paper_preparation_20261023/economic_shortlist_diagnostic_20261024/plan.json) #contexts；[README.md](D:/PyCharm_/MASKCO-Main/research/paper_preparation_20261023/bottleneck_plan/repair_reuse_replay_20261025/r03/README.md)源审计范围|
|wall60未接受候选审计|原candidate严格评价、时间与未接受标志|不能因相同路线在别处通过审计，就把本条升级为独立offer；本次不补审计|[independent_verification.json](D:/PyCharm_/MASKCO-Main/C-VRP_Cold-chainVehicleRoutingProblem/results/static_delivery/economic_destroy_region_20261025/b02/outputs/independent_verification.json) wall_nonaccepted_candidates；CSV audit_level/audit_record|
|迟到与未完成|原attempt、selection和post_ER资格字段|未完成没有完整终点；迟到候选不能视为有效60秒成绩，均不得填0|CSV completion_status/attempt_within_budget/completion_counter_qualified；[机制复盘.md](D:/PyCharm_/MASKCO-Main/research/paper_preparation_20261023/bottleneck_plan/post_ER_review_20261026/机制复盘.md)原口径|
|同源排序|完整有向路线及车辆顺序均保留|仅业务路线集合相同、车辆次序不同的1组不能当完全相同的修复输入；稳定平分可能受顺序影响|association_facts.json route_set_only_multiple_order_groups；[profit_search.py](D:/PyCharm_/MASKCO-Main/C-VRP_Cold-chainVehicleRoutingProblem/scripts/static_profit/profit_search.py:100)|
|每分支计算成本|attempt起止、选择时间原字段及完整数值资源身份|每轮前向与repair独占分时没有保存；起止在移除之后，不能凭差额分摊经济收益到某组件|CSV时间列、selection_record原selection_s；[机制复盘.md](D:/PyCharm_/MASKCO-Main/research/paper_preparation_20261023/bottleneck_plan/post_ER_review_20261026/机制复盘.md)“在线成本”|
|池外见证动作|[66,56]、[91,80]与三条替代路线及费用来源明确|没有生成这次组合的独立在线动作/取得概率/同时间控制；不是新k-opt策略的收益证明|r02 rc101/1006 pool_result/decoded_endpoint；identifiability.md池见证节|
|域最优与强界|p07原返回及r02原返回、金额和成员判定|有效认证界均null；没有找到其他改善不等于局部最优|[RESULTS.md](D:/PyCharm_/MASKCO-Main/C-VRP_Cold-chainVehicleRoutingProblem/results/static_delivery/fixed_skeleton_gap_20261026/p07_5090/RESULTS.md)；[RESULTS.md](D:/PyCharm_/MASKCO-Main/C-VRP_Cold-chainVehicleRoutingProblem/results/static_delivery/route_pool_recombination_20261026/r02/RESULTS.md)|
|跨几何与公平比较|四例、两种子、同f0_r0；R/RC几何身份|不是未见空间泛化；不能把repeat03/run10或本离线池结果拼成新排名|[证据地图.md](D:/PyCharm_/MASKCO-Main/research/paper_preparation_20261023/bottleneck_plan/post_route_pool_research_20261026/证据地图.md)共同推断限制|

## selection与attempt的归档层级差异

本次按selection关联，22条选择记录没有完整candidate；其中另有一条只有selection、没有attempt：`r101_1006_wall60_ER`的iteration2180，原JSON `outputs/cells/r101_1006_wall60_ER.json#selection_records/2179`。对应[E006274](D:/PyCharm_/MASKCO-Main/research/paper_preparation_20261023/bottleneck_plan/post_route_pool_research_20261026/archive_identifiability_review_DRAFT/same_source_evidence.csv:6275)的attempt、完成时间、接受和完整候选字段均留空。它不属于旧post_ER按attempt描述的21轮未完成，也没有获得候选资格。这里新增的是selection→attempt的缺口定位，不改写原21轮统计，不把该条当成一个失败修复结果或额外数值样本。

本次没有给这些空项补标签、补反事实或重算审计。CSV缺失为空，association_facts.json相应字段为null/空列表；它们不是零收益、不可行或方法无效的数值结论。未将观察相关性写成因果效应，没有修改历史材料。
