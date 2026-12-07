# 受影响路线经济分车下界的文献定位

| 相关方法 | 已有结果与本文的对应关系 |
| --- | --- |
| 全序列 Split | Vidal 对 CVRP 的固定访问顺序求最优分车。Gibbons 等也给出带时窗和同时取送的线性 Split。线性结论依赖各自的路线代价与约束结构。 [Vidal](https://arxiv.org/abs/1508.02759)、[Gibbons 等](https://arxiv.org/abs/2601.17572) |
| 路线级增量评价 | Vidal 等拼接预处理子序列来重算路线时序。SWAP* 用原位置和预存的前三插入位置精确求跨路线交换。Toffolo 等对受影响路线用 Concorde 精确重排客户。三者分别复用路线时序或求解指定路线邻域。 [时序拼接 §7.3](https://w1.cirrelt.ca/~vidalt/papers/Timing-Problems-Final.pdf#page=23)、[SWAP* 定理 1](https://w1.cirrelt.ca/~vidalt/papers/HGS-CVRP-2020.pdf#page=6)、[Toffolo 等](https://arxiv.org/abs/1803.06062) |
| 界与候选选择 | Vidal 在弧路径成本最小化中用路线成本下界筛掉无法改善的动作。Learning to Delegate 学习选择交给子求解器的局部问题，LENS 学习选择 VRPTW 破坏邻域。 [弧路径式 (3)](https://w1.cirrelt.ca/~vidalt/papers/NEARP-Vidal-Revision-WP.pdf#page=7)、[Learning to Delegate](https://arxiv.org/abs/2107.04139)、[LENS](https://arxiv.org/abs/2403.08839) |
| 冷链经济评价 | Amorim 与 Almada-Lobo 分别优化配送成本和交付新鲜度。Hülagü 等在时窗和品质约束下最小化运输与制冷成本，并给出列生成精确算法。 [Amorim 与 Almada-Lobo](https://sigarra.up.pt/spup/en/pub_geral.pub_view?pi_pub_base_id=67910&pi_pub_r1_id=)、[Hülagü 等](https://research.vu.nl/en/publications/an-exact-algorithm-for-the-vehicle-routing-problem-with-time-wind/) |

可检验的差异是固定编辑后访问顺序，在受影响路线内重新分车，保留其余路线。对等温、路线净效益可加且车辆上限 K≤N 的模型，该受限最优值是完整经济 Split 的可行下界。下界超过未编辑顺序的完整 Split 值时，保证编辑本身带来改善。低分候选仍可能依靠全局重分车改善，低分仅用于排序。当前单个局部顺序的最坏复杂度为 O(r³)，其中 r 为局部顺序长度。此处优先主张下界的构造、用途和实测价值，现有文献对照不足以支持首创声明。

要论证重新分车的贡献，应在同一候选和父解上对照保持原路线边界的严格增量评价，报告下界与完整 Split 的差距、改善证书覆盖率、前 k 名遗憾及计入评分时间的终点净效益。距离、学习排序和同预算 ALNS 分别提供候选排序与整求解器对照。
