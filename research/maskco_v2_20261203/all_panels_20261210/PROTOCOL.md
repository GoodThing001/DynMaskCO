# 全数据集统一外部对照

论文主表覆盖最终 MASKCO V2 与七个外部对照。全部方法在同一组 141 个原始实例情景上登记运行，分为 XLTW 三档、XLTW 独立 500 客、Routific 几何三档、Solomon 六类、Routific 有向道路及原车数三档、雅典典型交通四车。每组所有方法都报严格可行率、共同可行上的配对净效益、实际回传时间和胜平负。Solomon 有不可行证书的九例保留在所有方法的分母。

## 方法与计价

| 方法 | 版本或入口 | 搜索计价 |
|---|---|---|
| MASKCO V2 | 百客 `reuse`，中大 `reuse_spatial18`，道路限车恢复 | 严格冷链净效益 |
| 严格缓存 ALNS | 第165轮缓存重插 | 严格冷链净效益 |
| 经济 OR-Tools | OR-Tools 9.8.3296 | 质量折损、制冷、里程的整数化经济模型 |
| VROOM | pyvroom 1.15.2 | 里程、服务及行驶制冷、进入下一站前的品质折损下界 |
| jsprit | 2.0.0 | 插入使用经济弧成本；完整解使用严格计价与约束的分级惩罚 |
| VRP pragmatic | vrp-cli 1.22.1 | 经济弧成本与制冷时间费用 |
| PyVRP-ILS | PyVRP 0.13.1 | 经济弧成本与整条路线用时，固定预算内延续原生 ILS |
| Timefold | Timefold Solver 1.35.0 | 严格冷链硬约束及完整经济损失 |

新增对照从同一原始输入各自计时。为比较搜索质量，五个新增适配都先运行同一严格可行构造。该构造使用最近邻及限车紧窗插入，包含从当前路线移除单站再插入的可行修复。生成的开局每次重算，构造时间计入 60 秒。支持初始车队的引擎可继续用该开局搜索。终点分为公共开局、引擎直接提交与引擎路线严格拆分后三类，分面报告原生引擎的合法返回和改进次数。

所有候选以统一连续评价器复算覆盖、载重、体积、原车数、硬时窗、品质和回仓。代理引擎的候选允许保序拆分，拆分仍须满足硬约束。VROOM 的原生调用分进程计时，截止前无原生候选时保留本次已计时的严格开局。对照表示各公开算法在共同冷链适配下的性能。五项依赖采用项目目录内的官方包，软件版本与原始程序独立登记。

## 计时和运行复用

固定种子 74701，单核 CPU，60 秒。道路数组读取、构造、构图、模型建成和原生搜索均计入预算。已审计的 363 个几何端点复用上一轮同一 Xeon Platinum 8455C 服务器、同一输入和相同预算记录，沿用原 V2、缓存 ALNS 与经济 OR-Tools。20 个道路情景上的这三法统一在服务器重跑。新增五法覆盖全部 141 个情景。因此主表计划 1,128 个方法–实例端点，本轮需要 765 个新端点收据。旧的固定百客适配与未完成道路适配的方法保留在上一轮工作簿。

## 公开来源

- [VROOM 原实现与 Solomon、Homberger 基准](https://github.com/VROOM-Project/vroom-scripts/blob/master/benchmarks/VRPTW/README.md)
- [jsprit 原实现与有限车队、时间窗和多容量特性](https://jsprit.github.io/)
- [VRP pragmatic 原实现及运行配置](https://github.com/reinterpretcat/vrp/blob/master/docs/src/getting-started/solver.md)
- [PyVRP 0.13 切换至 ILS 的发布记录](https://github.com/PyVRP/PyVRP/releases)
- [Timefold 的车辆路径与时间窗模型](https://timefold.ai/blog/vrp-tw-quickstart)
