# 千客迭代的文献依据

- Li、Yan、Wu（NeurIPS 2021）在大规模车辆路径局部搜索中，以空间邻近性缩小子问题选择空间，再用学习模型选择交给子求解器的子问题。本项目据此把百客 MaskCO 的推断限制在相邻路线覆盖的百客块。外层以严格冷链净效益更新车队，并分别量化距离和模型排序。 [Learning to Delegate for Large-scale Vehicle Routing](https://papers.nips.cc/paper_files/paper/2021/hash/dc9fa5f217a1e57b8a6adeb065560b38-Abstract.html)
- Kool 等（DIMACS 2022）将路线交换和强化局部搜索纳入带时窗 HGS。这里沿用小邻域精修的设计思路，直接以品质折损、里程及制冷成本的逐路线严格计价选择移动。 [Hybrid Genetic Search for the Vehicle Routing Problem with Time Windows](https://wouterkool.github.io/publication/hgs-vrptw/)
- Chen、Li、Yan（ICLR 2026）以部分遮蔽解学习局部结构，推断阶段迭代遮蔽和重构。这里沿用原冻结权重，以一套全经济重插的对照识别模型对关联破坏的增量。 [MaskCO](https://proceedings.iclr.cc/paper_files/paper/2026/hash/d85816bf41e54d9b0847e02249f4fcc6-Abstract-Conference.html)
