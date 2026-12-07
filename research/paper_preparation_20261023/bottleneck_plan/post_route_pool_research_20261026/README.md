# 路线池r02停止后的MASKCO研究判断

2026-10-26｜只读复盘与针对性文献调研｜**INSUFFICIENT_EVIDENCE_TO_SELECT_NEW_MECHANISM**

**当前证据不足以选定一个值得投入实现、训练和在线验证的新改进机制。本次不推荐启动新数值路线。** 已有记录确认了表示能力限制、固定配方下的候选重复，以及质量提升与搜索机会成本之间的取舍；尚未确认哪个因素主导与ALNS的净效益差距。三条文献路线都提供了不同的机制，但没有一条同时具备本任务上的直接机会证据、可隔离的单项改动和可支付的计算成本。

这不是MASKCO改进研究整体收口，也不是认定现有方法局部最优。后续首先需要能区分机制的证据；“尚未排除”不构成数值启动依据。

## 交付导航

|文件|用途|
|---|---|
|[证据地图.md](D:/PyCharm_/MASKCO-Main/research/paper_preparation_20261023/bottleneck_plan/post_route_pool_research_20261026/证据地图.md)|按已证实、支持但未证实、未知分层，引用源码、完整报告和必要原始记录|
|[证据与旧实验差异表.md](D:/PyCharm_/MASKCO-Main/research/paper_preparation_20261023/bottleneck_plan/post_route_pool_research_20261026/证据与旧实验差异表.md)|保留全部旧STOP、工程失败和未启动身份，逐项比较三条新路线|
|[针对性文献调研.md](D:/PyCharm_/MASKCO-Main/research/paper_preparation_20261023/bottleneck_plan/post_route_pool_research_20261026/针对性文献调研.md)|仅比较NLNS、NeuOpt、NDS三条实质不同的路线；核对动作、训练、约束、计时和消融|
|[证据不足结论.md](D:/PyCharm_/MASKCO-Main/research/paper_preparation_20261023/bottleneck_plan/post_route_pool_research_20261026/证据不足结论.md)|研究负责人的选择、经济解释、可推翻观察及投入判断|
|[最小验证草案.md](D:/PyCharm_/MASKCO-Main/research/paper_preparation_20261023/bottleneck_plan/post_route_pool_research_20261026/最小验证草案.md)|证据不足情况下的只读机制补证合同，以及未来数值验证必须满足的计时与对照要求|
|[下一阶段执行端指令草案.md](D:/PyCharm_/MASKCO-Main/research/paper_preparation_20261023/bottleneck_plan/post_route_pool_research_20261026/下一阶段执行端指令草案.md)|可直接发送；仅允许只读归档补证，阶段结束即停止|
|[来源与阅读范围.md](D:/PyCharm_/MASKCO-Main/research/paper_preparation_20261023/bottleneck_plan/post_route_pool_research_20261026/来源与阅读范围.md)|权威顺序、具体阅读范围、公开检索入口、作者版本及全文访问层级|
|[作者实现核对摘记.md](D:/PyCharm_/MASKCO-Main/research/paper_preparation_20261023/bottleneck_plan/post_route_pool_research_20261026/作者实现核对摘记.md)|固定作者commit的源码定位和摘记，便于后续核查，未执行作者代码|

## 当前最有用的事实

- repeat03完成12模型、705单元；几何宏平均MASKCO−ALNS为−119.0165 U。MASKCO品质损失较少，但距离与制冷费用较高。主模型保持“静态冷链任务适配”，独立改进方法尚未成立。
- E短名单、五维校准、冻结Q/K头、repair复用、ER、固定骨架诊断与路线池各回答不同问题。固定状态遗憾、固定重建次数、严格60秒终点和存在性判据不能互相替代。
- p07完整8/8且全部端点持平，**存在性仍为UNKNOWN**。r02完整8/8，R30−归档B60为−16.077351 U，维持固定30秒路线池STOP。
- r02的rc101/1006组合比B30高6.397512 U，归档成员判定为p07骨架域外；它仍低于B60 22.990658 U。单个域外见证没有证明一种可推广的新动作机制。

原件见[repeat03](D:/PyCharm_/MASKCO-Main/C-VRP_Cold-chainVehicleRoutingProblem/results/static_delivery/fixed_adapt_repeat03_20261022/RESULTS.md)、[p07](D:/PyCharm_/MASKCO-Main/C-VRP_Cold-chainVehicleRoutingProblem/results/static_delivery/fixed_skeleton_gap_20261026/p07_5090/RESULTS.md)、[r02](D:/PyCharm_/MASKCO-Main/C-VRP_Cold-chainVehicleRoutingProblem/results/static_delivery/route_pool_recombination_20261026/r02/RESULTS.md)及其CSV/JSON；详细定位见证据地图。

## 模型与执行边界

目标保持所有车辆总净效益最大化：
U＝品质折算交付价值−距离费−制冷费。原100客户、20吨、K≤100及覆盖、时窗、品质、连续等待、规范出库、回仓硬约束不变。

[METHOD_FINAL](D:/PyCharm_/MASKCO-Main/research/paper_preparation_20261023/main_model_locked_handoff_20261024/METHOD_FINAL.json)、12份1440步终点、基础16/5/4/4、冻结六方法及全部旧STOP保持。正式测试、CPU资格、108项、周期监控仍关闭或PAUSED；不提交推送。

本次只读取文档、文本源码及既有CSV/JSON，并检索公开论文和作者实现；只在本目录写入研究文档。新增训练、权重加载、前向、路线评价、求解、搜索、性能测试、标签采集、远端部署均为0；没有登记、预留或启用新增数值预算。源码阅读不是重新运行审计；原审计通过状态引用原记录。

## 阅读顺序

先读证据不足结论，再读证据地图和三路线比较。需要后续执行时，只转发本目录的指令草案；本目录不包含可启动数值任务的脚本、矩阵或配置。

