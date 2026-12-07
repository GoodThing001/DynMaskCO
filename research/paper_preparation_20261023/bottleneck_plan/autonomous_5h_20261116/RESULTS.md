# 五小时自主机制迭代结果

状态 **COMPLETE**；判定 **STOP_SCREEN**。
登记至关账4962.139/18000秒；未用13037.861秒。

## A机制筛查

COMPLETE；STOP_SCREEN；完成66/66；计账PASS。

阶段墙钟：4063.0930560999986秒。

| 比较 | 几何等权均差U | 改善几何 | 最差U | 描述95%区间U |
|---|---:|---:|---:|---|
| RR_RESERVE−STANDARD | +5.200211 | 7/11 | -97.416821 | [-34.017673, +43.728763] |
| REHEAT−STANDARD | +28.893506 | 6/11 | -58.609215 | [-3.570248, +62.646355] |

逐种子宏均差：
- 21600：RR_RESERVE +12.935737 U；REHEAT +15.942930 U
- 21601：RR_RESERVE -2.535315 U；REHEAT +41.844082 U

门槛：
```json
{
  "RR_RESERVE": {
    "mean_ge5": true,
    "improved_ge6": true,
    "each_seed_positive": false,
    "worst_ge_minus25": false,
    "positive_geometries_ge4": true
  },
  "REHEAT": {
    "mean_ge5": true,
    "improved_ge6": true,
    "each_seed_positive": true,
    "worst_ge_minus25": false,
    "positive_geometries_ge4": true
  }
}
```

组件顺序贡献（不等同消融效应）：

| 臂 | 组件 | 记录数 | 零请求 | 平均请求 | 平均直接收益U |
|---|---|---:|---:|---:|---:|
| REHEAT | long | 44 | 1 | 6578.5 | 9.653668 |
| REHEAT | native | 44 | 17 | 165.8 | 37.017618 |
| REHEAT | rr | 44 | 12 | 3917.8 | 6.875096 |
| REHEAT | swap | 44 | 32 | 1366.5 | 0.242398 |
| RR_RESERVE | long | 44 | 1 | 4182.1 | 6.008290 |
| RR_RESERVE | native | 44 | 17 | 159.2 | 35.971148 |
| RR_RESERVE | rr | 44 | 0 | 6480.9 | 6.260723 |
| RR_RESERVE | swap | 44 | 32 | 1369.8 | 0.676508 |
| STANDARD | long | 44 | 0 | 6629.0 | 10.196580 |
| STANDARD | native | 44 | 18 | 161.0 | 33.775663 |
| STANDARD | rr | 44 | 9 | 3838.1 | 0.033341 |
| STANDARD | swap | 44 | 34 | 1305.6 | 0.676508 |

## B新种子开发

NOT_RUN

## C独立几何确认

NOT_RUN

## 费用与适用范围

已完整计账阶段请求合计148753770次（含缓存访问）；全作业计账完整性COMPLETE。
```json
{
  "prep_strict": 1100,
  "core_strict": 148530579,
  "post_closing_strict": 72080,
  "independent": 150011,
  "forward_attempts": 0
}
```

0训练、0权重加载、0前向。A无同期ALNS；B/C未运行时相对同期ALNS为NOT_RUN。先几何内平均种子再几何等权。候选只按预定门槛选择，不按单一几何调参。
重热对照不分离纯ALNS重热效应与经济回写交互；本轮只能评价完整增强策略。保留几何确认独立于开发选版，正式outer-test关闭。METHOD_FINAL与论文就绪均为false。
到达业务门槛停止或失败后不自动数值重试，不转用未用额度；全部原始失败和历史STOP保留。
