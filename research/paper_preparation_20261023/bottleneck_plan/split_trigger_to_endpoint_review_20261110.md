# 从触发窗口到 60 秒端点的离线复盘

2026-11-10 · RBS、OFS、整车客户分流

OFS 的最终解保留了部分新访问顺序，整车客户分流在最终解上保留了组平均少车、少跑往返仓的效果。RBS 有一次同源触发的排序优势在 60 秒前被反超。三项开发比较中，主候选在 RC 的 60 秒净效益均低于各自的 C。

本文分别看三类证据。**触发窗口获益**是本次输入到审计接受解的改善，或同输入两臂的局部差额。**终点结构**是最终解实际保留的路线、访问顺序或车辆和里程变化。**60 秒净效益**采用各专项原报告的同时间配对，先在实例内平均种子，再在几何组内等权。RBS 使用 8400/8401，OFS 与分流阶段 B 使用 8300/8301。各批的 C 和轨迹均各自独立，表中的分数按批列示。

## RBS · 排序提前能抢到局部改善

RC 的 240 次 G 触发中有 115 次实际改序。按实例、种子、触发序号、输入解、规范序列和候选池对齐 G 与 D_block，239 对同源事件中有 238 对返回相同整解。rc203 / 8400 / 第 7 次触发是唯一例外。G 把距离第 15 的候选提到第 1，取得 +29.08 U。D_block 完成前 13 个候选后截断，只取得 +9.97 U。G 多取得 **19.12 U** 局部改善，30 秒仍领先 **46.09 U**，60 秒落后 **34.41 U**。

报告未发现 G 或 D_block 的增量模块接受整解原样留到 60 秒，单条路线是否保留未逐条核对。RC 的 G−C 品质损失少 8.72 U，距离和制冷费合计多 14.25 U，净效益差 **−5.53 U**。G−D_block **−0.29 U**，15 例中 2 胜、12 平、1 负。上述同源事件支持经济排序在距离次序来不及访问靠后候选时取得局部收益。[RBS attempt02 原报告](../../../C-VRP_Cold-chainVehicleRoutingProblem/results/static_delivery/route_block_economic_split_20261109/attempt02/report/RESULTS.md#rc-离线复盘)

## OFS · 新顺序保留到终点

J 在线接受了 **1,830 次**完整改善，608 次触发中有 357 次正常截断。最终解保留 **67 条**新排列，分布在 **41/76** 个 J 单元。其中 RC 为 **33 条、18/30** 个单元，R 为 **34 条、23/46** 个单元。完整改善的接受次数与保留下来的有向路线数是两个口径。[OFS 最终报告](../../../C-VRP_Cold-chainVehicleRoutingProblem/results/static_delivery/order_flexible_split_20261108/attempt01/report/FINAL_REPORT.md) · [终点保留的新排列](../../../C-VRP_Cold-chainVehicleRoutingProblem/results/static_delivery/order_flexible_split_20261108/attempt01/report/final_adopted_orders.csv)

RC 的 J−E 从 10 秒 **−35.38 U** 转为 30 秒 **+4.04 U**、60 秒 **+5.56 U**。同在 60 秒，J−C 为 **−8.59 U**，J−P 为 **−11.75 U**。J 相对 C 省了 22.81 U 距离费和 1.48 U 制冷费，品质损失却增加 32.87 U。R 的 J−C 从 30 秒 **+3.28 U** 增至 60 秒 **+10.25 U**。报告给出了保留的有向路线和各臂端点差，未逐条估计保留路线对端点差的贡献。[OFS 最终报告](../../../C-VRP_Cold-chainVehicleRoutingProblem/results/static_delivery/order_flexible_split_20261108/attempt01/report/FINAL_REPORT.md) · [OFS 分时配对](../../../C-VRP_Cold-chainVehicleRoutingProblem/results/static_delivery/order_flexible_split_20261108/attempt01/report/anytime_pairwise.csv)

## 整车客户分流 · 撤车结构保留，净效益未过门槛

阶段 A 的 0.5 秒归档回放在 RC 得到 M 每次触发机会平均 **+153.27 U** 的改善，M−J 为 **+9.31 U**。每次都从归档的实际返回状态独立出发，回放解未写回源轨迹。阶段 B 另记录到 M **389 次**、J **329 次**经审计接受，每次相对当时输入解少 1 辆车。[分流阶段 A 原报告](route_dispersal_economic_split_20261107/FINAL_RESULTS.md) · [分流 attempt02 最终分析](../../../C-VRP_Cold-chainVehicleRoutingProblem/results/static_delivery/route_dispersal_economic_split_20261107/attempt02/FINAL_ANALYSIS.md)

阶段 B 的 RC 终点，M 相对 C 平均少 **0.633 辆车**、少跑 **150.06 km** 往返仓，制冷费少 **11.94 U**，但品质损失增加 **158.15 U**，净效益差 **−12.96 U**。报告确认了端点的平均车辆和里程变化，未逐次追踪哪一次撤车留到最终解。RC 的 M−J 为 **−0.07 U**，阶段 A 的宽束优势未在阶段 B 的同时间比较中得到支持。[分流 attempt02 最终分析](../../../C-VRP_Cold-chainVehicleRoutingProblem/results/static_delivery/route_dispersal_economic_split_20261107/attempt02/FINAL_ANALYSIS.md)

## 各批 60 秒净效益与原判定

金额为 U，均取各专项原配对。历史未完成的执行保留各自身份。

| 专项 | 主候选−C（RC） | 主候选−C（R） | RC 改善实例 | 已交付批次判定 |
|---|---:|---:|---:|---|
| RBS attempt02，G−C | −5.53 | +2.92 | 6/15 | 304/304，COMPLETE / STOP_FIXED_RECIPE |
| OFS attempt01，J−C | −8.59 | +10.25 | 4/15 | 380/380，COMPLETE / STOP_FIXED_RECIPE |
| 分流 attempt02，M−C | −12.96 | −0.54 | 6/15 | 304/304，COMPLETE / STOP_FIXED_RECIPE |

RBS 的局部收益可定位到同一个候选池，OFS 的顺序变化可定位到最终路线，分流的少车与里程变化可在终点按组核对。它们分别回答候选能否在截止前被发现、改动能否在后续搜索中保留，以及最终解有哪些经济取舍。方法判定沿用各批自己的 60 秒配对及门槛。[RBS attempt02 原报告](../../../C-VRP_Cold-chainVehicleRoutingProblem/results/static_delivery/route_block_economic_split_20261109/attempt02/report/RESULTS.md#rc-离线复盘) · [OFS 最终报告](../../../C-VRP_Cold-chainVehicleRoutingProblem/results/static_delivery/order_flexible_split_20261108/attempt01/report/FINAL_REPORT.md) · [分流 attempt02 最终分析](../../../C-VRP_Cold-chainVehicleRoutingProblem/results/static_delivery/route_dispersal_economic_split_20261107/attempt02/FINAL_ANALYSIS.md)

## 15 个 RC 实例的费用方向

按实例名对齐三张 60 秒配对表，保留各批已平均两个种子的差额。距离费按冻结的 1 U/km，OFS 与分流由往返仓和客户间里程相加得到。各批的净效益差等于品质、距离、制冷三项费用差之和的相反数。[RBS 配对表](../../../C-VRP_Cold-chainVehicleRoutingProblem/results/static_delivery/route_block_economic_split_20261109/attempt02/report/paired_by_case.csv) · [OFS 配对表](../../../C-VRP_Cold-chainVehicleRoutingProblem/results/static_delivery/order_flexible_split_20261108/attempt01/report/paired_by_case.csv) · [分流 配对表](../../../C-VRP_Cold-chainVehicleRoutingProblem/results/static_delivery/route_dispersal_economic_split_20261107/attempt02/report/paired_by_case.csv)

每格顺序为 **品质损失 / 距离费 / 制冷费 / 净效益**，↑ 表示增加，↓ 表示减少。粗体表示品质损失上升且总里程下降。前三项是费用，最后一项是收益。

| RC 实例 | RBS · G−C | OFS · J−C | 整车客户分流 · M−C |
|---|---|---|---|
| rc101 | ↓ / ↑ / ↑ / ↑ | **↑ / ↓ / ↓ / ↓** | **↑ / ↓ / ↓ / ↓** |
| rc102 | **↑ / ↓ / ↓ / ↓** | ↓ / ↓ / ↓ / ↑ | ↓ / ↓ / ↓ / ↑ |
| rc103 | **↑ / ↓ / ↓ / ↓** | **↑ / ↓ / ↓ / ↑** | **↑ / ↓ / ↓ / ↓** |
| rc104 | ↓ / ↑ / ↑ / ↓ | ↓ / ↑ / ↑ / ↓ | **↑ / ↓ / ↓ / ↓** |
| rc105 | **↑ / ↓ / ↓ / ↑** | **↑ / ↓ / ↓ / ↓** | **↑ / ↓ / ↓ / ↓** |
| rc106 | ↓ / ↓ / ↓ / ↑ | **↑ / ↓ / ↓ / ↓** | **↑ / ↓ / ↓ / ↓** |
| rc107 | **↑ / ↓ / ↓ / ↓** | ↓ / ↓ / ↓ / ↑ | **↑ / ↓ / ↓ / ↑** |
| rc108 | **↑ / ↓ / ↓ / ↓** | **↑ / ↓ / ↓ / ↓** | ↓ / ↑ / ↑ / ↓ |
| rc201 | ↓ / ↑ / ↑ / ↓ | **↑ / ↓ / ↓ / ↓** | **↑ / ↓ / ↓ / ↓** |
| rc202 | **↑ / ↓ / ↑ / ↓** | ↓ / ↑ / ↑ / ↓ | **↑ / ↓ / ↓ / ↑** |
| rc203 | ↓ / ↑ / ↑ / ↑ | ↓ / ↑ / ↑ / ↓ | **↑ / ↓ / ↓ / ↑** |
| rc204 | ↓ / ↑ / ↑ / ↓ | ↓ / ↑ / ↑ / ↑ | **↑ / ↓ / ↓ / ↓** |
| rc206 | **↑ / ↓ / ↑ / ↓** | ↓ / ↑ / ↑ / ↓ | **↑ / ↓ / ↓ / ↑** |
| rc207 | ↓ / ↓ / ↓ / ↑ | **↑ / ↓ / ↓ / ↓** | ↓ / ↓ / ↓ / ↑ |
| rc208 | ↓ / ↑ / ↑ / ↑ | **↑ / ↓ / ↓ / ↓** | **↑ / ↓ / ↓ / ↓** |

**反复出现的 10 例**

- 三项均出现：rc103、rc105。
- OFS 与分流：rc101、rc106、rc201、rc208。
- RBS 与分流：rc107、rc202、rc206。
- RBS 与 OFS：rc108。

**只在单一配方出现的 5 例**

- 仅 RBS：rc102。
- 仅 OFS：rc207。
- 仅分流：rc104、rc203、rc204。

品质损失上升时，净效益仍可能增加。rc103 在 OFS 的距离费和制冷费节省覆盖了品质损失，rc105 则在 RBS 出现同样的抵消。制冷费的两处例外都在 RBS。rc202、rc206 的距离费下降，但品质损失与制冷费同时上升，净效益下降。分流中这两例也省里程、亏品质，但制冷费下降，距离和制冷节省足以覆盖品质增损，净效益上升。三批分数各自保留。

## 优化方向调研

**优先解释相同客户的送达年龄为什么变长。** Amorim 与 Almada-Lobo 将配送成本与新鲜度分开，发现两者存在取舍，且时窗宽度会影响取舍。该研究按开始服务时刻计新鲜度，本项目按完成交付时刻计品质。它为检查时窗、等待和访问次序提供依据，归因采用本项目冻结的规范出库、连续等待和品质公式。[Amorim 与 Almada-Lobo 原文](https://paginas.fe.up.pt/~balobo/PdChain/Papers/AAL2012.pdf) · [本项目静态净效益口径](../../../C-VRP_Cold-chainVehicleRoutingProblem/scripts/static_profit/README.md)

**制冷按实际占车时间核对。** Hülagü 等的易腐品时窗路径研究同时处理品质、制冷与路线过程，考虑温度、路线时长、停靠和载荷。借鉴之处是将运输过程与里程分开核算。rc202、rc206 应先对照冻结费率下的出库到回仓时间，再看行驶、服务、等待各自能否解释差额。[Hülagü 等，Transportation Science](https://doi.org/10.1287/trsc.2025.0262)

**同一候选域的等价提速列为后续方向。** Vidal 等给出了子序列拼接复用时窗状态的办法，Toffolo 等已研究过客户集合与访问序列联合优化。若归档显示有价值的候选经常因评价或更新开销错过截止，可评估在候选域、枚举顺序和接受契约不变时复用路线时间传播或 DAG 更新。OFS 的 J 中，报告的 DAG 时间约 218.64 秒，排列严格评价约 41.15 秒，减少严格请求数未必能解决主要耗时。需先在同输入下验证规范出库、等待、品质、制冷及可行性一致，再衡量包括构造、缓存与审计在内的实耗。[Vidal 等原文](https://www.cirrelt.ca/documentstravail/cirrelt-2013-43.pdf) · [Toffolo、Vidal 与 Wauters 原文](https://arxiv.org/abs/1803.06062) · [OFS 计时分解](../../../C-VRP_Cold-chainVehicleRoutingProblem/results/static_delivery/order_flexible_split_20261108/attempt01/report/FINAL_REPORT.md)

## 下一步计划 · 归档端点的同覆盖路线组归因

**先查明品质损失发生在哪些客户组和路线变化上，再决定是否提出新算子。** 本节登记计划，尚未开始归因。

1. **固定输入。** 使用现有三批 RC 的 60 秒有效终点，每批 15 例、两个原种子，共 90 对候选与本批 C。先逐对分解，保留批次、实例和种子。重点解读 rc202、rc206 的制冷例外和 rc103、rc105 的净效益翻转，其余实例也纳入对账。
2. **按同一覆盖范围对账。** 对每对终点，把任一解中同车的客户连在一起，取连通分组。每组在两侧覆盖同一客户集合，可从既有路线审计分别相加品质损失、距离费和制冷费。标明客户集合不变但访问顺序变化、跨路线重新分配、组内车次数变化，完全相同的有向路线单列。路线组分解须回加到原单元费用，再核对原两种子配对表。
3. **区分可观察的原因。** 若归档已保存客户级时间，则比较出库到交付完成的年龄，检查访问顺序、行驶、服务和等待的变化。仅有路线总量时，保留路线组归因，客户级来源记为 `UNKNOWN`。制冷例外至少核对同一覆盖组的车辆总在途时长与制冷费。原件缺字段时，不从里程推算等待或送达年龄。
4. **按证据选择后续动作。** 交付三份按批分开的路线组对账表和一份机制摘要。若多个实例的主要增损来自可定位的同类送达年龄变化，再定义一个保持冻结目标的窄动作和同时间对照。若后续搜索的改动分散，但已有同输入日志显示高价值候选因开销错过截止，则优先评估固定候选域的等价提速。证据不足时停在诊断。任何新评价或数值比较另行授权，三项既有 `STOP_FIXED_RECIPE` 保留。
