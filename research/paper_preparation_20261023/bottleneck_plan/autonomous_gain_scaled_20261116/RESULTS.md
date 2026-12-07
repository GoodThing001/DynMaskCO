# 五小时自主机制迭代结果

状态 **COMPLETE**；判定 **STOP_SCREEN**。
登记至关账7813.586/18000秒；未用10186.413秒。

## A机制筛查

COMPLETE；STOP_SCREEN；完成36/36；计账PASS。

阶段墙钟：2241.7099014999985秒。

| 比较 | 几何等权均差U | 改善几何 | 最差U | 描述95%区间U |
|---|---:|---:|---:|---|
| GAIN_REHEAT−STANDARD | +41.987623 | 4/6 | -153.835471 | [-51.223917, +125.551350] |
| REHEAT−STANDARD | +41.592722 | 4/6 | -205.171305 | [-70.082933, +129.855663] |
| GAIN_REHEAT−REHEAT | +0.394900 | 3/6 | -60.123848 | [-32.412268, +32.451485] |

逐种子宏均差：
- 21900：GAIN_REHEAT +9.275231 U；REHEAT -8.242308 U；GAIN_MINUS_REHEAT +17.517538 U
- 21901：GAIN_REHEAT +74.700014 U；REHEAT +91.427753 U；GAIN_MINUS_REHEAT -16.727738 U

门槛：
```json
{
  "GAIN_REHEAT": {
    "mean_ge5": true,
    "improved_ge4": true,
    "each_seed_positive": true,
    "worst_ge_minus25": false,
    "positive_geometries_ge3": true
  },
  "VS_ORIGINAL_REHEAT": {
    "mean_nonnegative": true,
    "improved_ge3": true,
    "each_seed_nonnegative": false,
    "worst_ge_minus25": false
  }
}
```

组件顺序贡献（不等同消融效应）：

| 臂 | 组件 | 记录数 | 零请求 | 平均请求 | 平均直接收益U |
|---|---|---:|---:|---:|---:|
| GAIN_REHEAT | long | 24 | 1 | 4231.4 | 16.959626 |
| GAIN_REHEAT | native | 24 | 8 | 227.2 | 118.053508 |
| GAIN_REHEAT | rr | 24 | 18 | 799.3 | 2.608635 |
| GAIN_REHEAT | swap | 24 | 20 | 514.0 | 1.027821 |
| REHEAT | long | 24 | 1 | 4475.8 | 14.501640 |
| REHEAT | native | 24 | 11 | 213.4 | 83.265274 |
| REHEAT | rr | 24 | 18 | 588.0 | 0.000000 |
| REHEAT | swap | 24 | 21 | 453.2 | 3.234619 |
| STANDARD | long | 24 | 0 | 4197.9 | 16.741549 |
| STANDARD | native | 24 | 11 | 289.3 | 112.850072 |
| STANDARD | rr | 24 | 18 | 201.2 | 0.000000 |
| STANDARD | swap | 24 | 22 | 205.7 | 0.347056 |

## B新种子开发

NOT_RUN

## C独立几何确认

NOT_RUN

## 费用与适用范围

已完整计账阶段请求合计45290600次（含缓存访问）；全作业计账完整性COMPLETE。
```json
{
  "prep_strict": 600,
  "core_strict": 45201584,
  "post_closing_strict": 28192,
  "independent": 60224,
  "forward_attempts": 0
}
```

本报告费用表仅列第二周期；总目标费用另加首周期，见GOAL_RESULTS.md。0训练、0权重加载、0前向。A无同期ALNS；B/C未运行时相对同期ALNS为NOT_RUN。先几何内平均种子再几何等权。候选只按预定门槛选择，不按单一几何调参。
重热对照不分离纯ALNS重热效应与经济回写交互；本轮只能评价完整增强策略。保留几何确认独立于开发选版，正式outer-test关闭。METHOD_FINAL与论文就绪均为false。
所有数值与准备计入统一18000秒，绝对截止不重置；全部原始失败和历史STOP保留。
