# 经济SWAP*联合动作连续研发方案

状态：DRAFT_FOR_FORWARDING。仅形成方案和执行命令，未登记或启动新数值工作。

选定路线：冻结原MASKCO，用原热图给跨路线客户对排序，对选中客户对实施双向自由回插，以冻结冷链净效益评价和接受。主改动是增加有界联合动作，不增加监督、训练或前瞻分支。

## 选择依据

- completion_lookahead attempt03完整132槽位：R1开发R−B为0.697882U，R2为−7.671430U；最终R1为2.145600U，2/4实例改善。R1最终完成基本路径18,078条，B为23,578条；17,466条附加客户分支只有4次预算内审计接受。继续扩展该配方缺少依据。
- 旧GVNS复用版相对ALNS为−1,255.305138U，实际下降只访问N1；N2是原位交换，N4是有向尾段交换。本方案不恢复GVNS的顺序全扫描、shake或接受规则，也不把未访问N2—N4当作新方法有效的证据。
- p07只处理固定十客户骨架，结果UNKNOWN；路线池r02只选择已经出现的整条路线。本方案可改变原removed以外的客户归属及回插位置，生成新路线。它与上述域有交集，但不是重复其处理对象。
- 原调研R43收录Vidal的SWAP*。原论文§3及作者LocalSearch.cpp区分原位Swap与自由重插Swap*，并分析了短路线场景。此先例支持机制选择，不能证明冷链收益。

一手来源：[Vidal 2022，论文全文](https://arxiv.org/pdf/2012.10384)、[作者实现](https://github.com/vidalt/HGS-CVRP/blob/main/Program/LocalSearch.cpp)。旧综述入口：research/survey_20261022/；既有三路线审查：research/paper_preparation_20261023/bottleneck_plan/post_route_pool_research_20261026/针对性文献调研.md。

本地证据入口：C-VRP_Cold-chainVehicleRoutingProblem/results/static_delivery/completion_lookahead_campaign_20261027/attempt03/RESULTS.md；results/static_delivery/gvns_reuse_search_20261022/RESULTS.md；scripts/static_profit/gvns_framework.py及profit_core.py。

## 可证伪假设与代价

假设：相对只做原十客户重建，在长时间没有接受改善时，有限访问跨路线自由重插客户对，可在相同60秒内获得稳定业务改善；原热图排序应优于同动作的距离排序和随机排序。

采用每32次原B完整重建未获接受后触发一次、每次最多8或24个客户对的两版。逐客户对精确评价两个删除后路线的全部插入位置；在当前按车独立相加的目标下，两个方向分别取最优即可获得该客户对域内的最优组合。覆盖和全局接受仍走原完整评价及独立审计。

## 限制

尚无本任务SWAP*的直接正收益证据，这是一项有总限额的机制试验。原距离模型的前三插入位置定理及加速界不迁移；不复现完整HGS或NeuOpt。SWAP*本身保持车辆数，原B仍可改变车辆数。四个历史可见train实例不能支持正式泛化；仅有联合动作收益、没有热图消融优势时，不成立MASKCO特有贡献。

完整连续执行范围、180项矩阵、8小时预算和停止门槛见同目录“给执行端Codex的命令.txt”。用户转发后才视为执行授权。
