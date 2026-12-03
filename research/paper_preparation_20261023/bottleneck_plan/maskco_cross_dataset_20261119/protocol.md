# 跨数据集冷链比较与掩码消融

研究对象为上一轮已锁定的 MASKCO-SLOT，固定原 f0_r0 权重、每次遮去 10 个客户、一次前向、8 个备选插位及最短可行绕行保护。目标为独立复算的 60 秒车队净效益 U，所有车辆须满足容量、品质、时窗、回仓与 100 客户完整覆盖。用于排名的版本在读取本批终点前锁定。

| 数据来源 | 样本选择 | 统计单位 |
|---|---|---|
| VRPTWQ-C2 | fold0 的全部允许验证案例 c205–c208；4 个时窗变体 | 1 个空间几何 |
| XTW-p100 | 冻结基准中的 n204、209、214、219、223、228、233、237、242、247，原投影 | 10 个空间几何 |
| Gehring–Homberger-p100 | 公开 200 客户集 C1/C2/R1/R2/RC1/RC2 各取 1、2 号原件。每例取仓库及原客户 1–100，沿用 XTW 的 20 吨/1,440 分钟单位映射 | 12 例、5 组不同的原始坐标 |

每个样本固定搜索种子 1000、1001、1002。先平均同例种子，再平均同几何的时窗变体，然后几何等权。分别报告各来源的名次、与各方法配对差、逐种子差、落后案例及共同初解回退比例。所有方法共用同一经济评价、一个物理核、60 秒墙钟、同一初解，GPU 关闭。加载和训练例暖机单列，实例/特征构造及接受审计计入 60 秒。各臂按固定种子随机轮换，同块用同一 CPU。矩阵为 26 × 3 × 11，共 858 格，计 51,480 单核搜索秒，最多 12 个独立物理核。训练次数为零。

**排名。** 八项主排名含 MASKCO-SLOT、NDS-Econ、CaR、DeepACO、POMO、AttentionModel、ALNS 与 VNS。项目已验收的四种神经方法使用同一套冷链训练资料的各自冻结权重；ALNS 用公开库与冷链算子，VNS 是项目的经典实现。NDS-Econ 使用作者 VRPTW100 权重做自回归破坏，每次选 15 个客户，单核同时抽 5 个掩码，按学习顺序做全位置严格经济贪心重插入，采用退火接受；原论文的原生距离重建及大规模并行搜索另有口径。各方法训练预算、预训练任务和适配程度需在报告中说明。

**判定。** 以下任一条件满足即锁定并停止优化。① 在每一来源上，SLOT 的净效益均值严格高于全部五个神经参比。② 在三个来源的八方法总排名上均不低于第 3 名。每格须完整、审计通过且 60 秒内接受。同分按并列末位保守排名（绝对容差 0.000001 U）。报告分别给出两项判定，只按覆盖的数据与方法解释结果。若初版未过，当前三个面板转为开发证据，后续改动需在新的预定验证样本上确认。

**消融。** MASK 和 SLOT 使用相同的神经热图与输入实现，DIST 和 DIST_SLOT 使用相同的距离热图。分别报告 SLOT−MASK、SLOT−DIST_SLOT、DIST_SLOT−DIST、MASK−DIST 以及交互项 (SLOT−MASK)−(DIST_SLOT−DIST)。消融不进入八法排名。C2 的四个变体共用几何，只提供描述性结果。

数据与方法来源见 [SINTEF 原始实例](https://www.sintef.no/projectweb/top/vrptw/200-customers/)、[NDS](https://github.com/ahottung/NDS)、[CaR](https://github.com/jieyibi/CaR-constraint)、[DeepACO](https://github.com/henry-yeh/DeepACO)、[POMO](https://github.com/yd-kwon/POMO)、[AttentionModel](https://github.com/wouterkool/attention-learn-to-route)、[ALNS](https://github.com/N-Wouda/ALNS)。既有训练来源与上游版本见[项目源码清单](../../../../CC_Compare/configs/SOURCE_PINS.json)。
